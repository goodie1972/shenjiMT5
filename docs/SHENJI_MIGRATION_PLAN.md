# shenji 策略全生命周期管理 — 优化建议

> 边界：仅涉及 `xauusd`（旧库）与 `shenjiMT5`（升级替代版），与妙算无关。
> 目标：xauusd 的策略、历史数据、说明文档全量迁入 shenji；shenji 成为唯一运行库；
> 每个策略有在线/备份状态、随时可捞回（程序 + 说明 + 历史运行记录）；
> 策略统计中悬停策略标签 2 秒弹出说明窗（基础逻辑 + 进出场规则）。

## 一、现状盘点（实测）

| 项目 | xauusd（旧） | shenjiMT5（新） |
|---|---|---|
| 服务端口 | 1783（当前在跑） | 未运行 |
| 在线策略（pool） | 35 个 | 4 个（ema_regime_m30 / m15_followave / m30_followave / smoke） |
| 策略 .py | 26 个 | 4 个 |
| 双语说明文档 | 137 个（`strategies/docs/strategies/`，带 frontmatter） | 4 个（`strategies/docs/`） |
| backup/ | 79 个 | 尚未创建（有下架接口预留） |
| trades | 4298 笔 | 42 笔 |
| signals | 46494 条 | 704 条 |
| ohlcv | 59707 | 546858（shenji 自己更全） |
| magic 对照表 | `STRATEGY_VERSIONING.md`（77xxx 兼容表） | 无 |
| 策略说明解析 | `strategy_logics.py` v4（590 行，可用） | `/api/strategies/logics` 返回 `{}` 空占位 |

**结论**：xauusd 是数据与策略主体，shenji 当前只是空壳升级版。迁移是必须先做的前置任务。

## 二、根因回顾（为什么策略统计显示 magic number）

1. 成交写入时 `trades.strategy` 列就存成了 `magic_xxx`（写入端没解析）。
2. stats 接口 `_resolve_strategy_name()` 只认 `STRATEGY_POOL` 的 35 个当前策略；
   历史下线的 magic 不在池里，`strategy_versions` 表又是空的 → 反查失败 → 兜底 `magic_{magic}`。
3. 前端把兜底值原样渲染到「策略」列。

一句话：**当前池被当成历史全集用，下线策略只剩文件、没有可查的 magic→名称登记。**

## 三、优化方案（五步，按依赖顺序）

### 步骤 1：xauusd → shenji 全量迁移（地基）

用一次性迁移脚本，幂等可重复跑：

- **策略文件**：xauusd `strategies/*.py`（26 个）→ shenji `strategies/`；
  xauusd `strategies/backup/`（79 个）→ shenji `strategies/backup/`。同版本冲突按文件哈希比对，不覆盖。
- **说明文档**：xauusd `strategies/docs/strategies/*.md`（137 个，含 frontmatter）→ shenji `strategies/docs/strategies/`（保持目录结构便于解析器复用）。
- **历史数据**：`trades`（4298）、`signals`（46494）迁入 shenji 同名表。ohlcv 以 shenji 为准（更全），不迁。
- **magic 对照表**：移植 `STRATEGY_VERSIONING.md`（含 77xxx 旧 magic 兼容）到 shenji `docs/`。
- **在线状态**：把 xauusd `STRATEGY_POOL` 中 enabled 的策略合并进 shenji `runtime_config.json` 的 `strategy_pool`，
  magic 冲突时以 xauusd 对照表为准（shenji 现有 661401/661402 与 xauusd 的 viprasol/m15 编号存在冲突，需人工裁决一张表）。

### 步骤 2：建立策略档案注册表（唯一真相源）

在 shenji 建 `data/strategy_registry.json`，以 magic 为主键，一个策略一条记录：

```
magic, name, version, status(online|backup),
entry_timeframe, first_seen, last_seen,
py_file, docs{zh,en}, legacy_magics[],
enabled, history{n_trades, net_pnl, win_rate}
```

- 由步骤 1 的迁移脚本一次性从策略池 + 对照表 + 扫描 `.py` 头常量 + DB 聚合生成。
- 后续所有「magic→名称」查询、策略列表、捞回，统一读这张表，不再依赖静态池。
- 提供 `/api/registry` 读接口；写入路径（`batch-remove`、捞回、新策略导入）同步维护它。

### 步骤 3：修复策略统计的 magic number（消费档案）

- shenji `dashboard/legacy_api.py:229-294` 的 `api_trades_stats()`：
  分组 key 改为 `registry[magic].name`（无版本后缀），value 带 `magic` 和 `versions[]` 数组。
- 写入端（引擎开仓写 trades 时）：`strategy` 列从 registry 解析后写入，禁止再写 `magic_xxx`。
- 存量 `magic_xxx` 成交：用 registry 批量回填 `strategy` 列（一次性 SQL，可回滚）。
- 结果：策略统计的「策略」列显示真实名称，展开行按版本细分。

### 步骤 4：在线/备份状态 + 随时捞回（策略中心）

shenji 已有基础设施：`/api/strategies/batch-remove`（下架 .py + 双语文档 → `strategies/backup/`，从池中移除）、
`strategy_pool`（在线名单）。补齐三处：

- **状态字段**：registry 的 `status` 明确区分 online / backup；前端策略中心按状态分组展示。
- **捞回接口** `POST /api/strategies/restore`：从 `backup/` 把 .py + 文档移回 `strategies/`，
  重新加入 `strategy_pool`，同步 registry 状态，重启生效。补充对应的前端按钮。
- **历史运行记录**：每策略从 `trades`/`signals` 聚合（笔数、净值、胜率、首末时间）写入 registry 的 `history`，
  策略中心点击策略即可查看「程序 + 说明 + 历史运行」三件套。

### 步骤 5：策略标签悬停说明窗（2 秒）

**数据源**：把 xauusd `dashboard/backend/strategy_logics.py`（v4，从 `docs/strategies/*.md`
解析 frontmatter + 入场表 + 出场表，返回 `StratLogic{desc, long, short, exitNote...}`）
移植到 shenji，实现 `/api/strategies/logics?lang=zh`（现在是空占位 `{}`），前端按需加载。

**交互**（`web/src/views/TradeHistoryView.vue:524-538` 的 `statsColumns` 策略列）：

- 策略标签用 `NTag` 包 `NPopover`（或 `NTooltip` 改为可交互浮层）。
- 悬停（mouseenter）启动 2 秒定时器，到点才显示；鼠标移开前取消定时器。
- 浮层内容：策略名 + 基础逻辑（`desc`）+ 入场规则（`long` 表）+ 出场规则（`short` 表 + `exitNote`）。
- 关闭：点击浮层外部（`document` click 监听，判断 target 是否在浮层内）或右上角 ✕ 按钮。
- 浮层支持滚动（`max-height` + `overflow:auto`），长文档不撑破页面。

## 四、关键风险与对策

| 风险 | 对策 |
|---|---|
| magic 号冲突（shenji 661401/661402 与 xauusd 同号不同名） | 迁移前人工确认一张权威对照表，以 xauusd `STRATEGY_VERSIONING.md` 为准 |
| 迁移中途失败导致半状态 | 迁移脚本幂等 + 事务化写 DB，失败可重跑；迁移前备份 shenji 现有 DB |
| 存量 `magic_xxx` 无法反查（无对应策略文件） | 保留 `magic_xxx` 显示并标注「未登记」，不强行猜名 |
| 悬浮窗解析中英文文档格式不一 | 复用 xauusd v4 解析器（已处理 28 个 en 文档出场空、双边评分表拆分等历史问题） |
| 迁移后 xauusd 仍在跑造成双写 | 迁移完成 + 对账通过后，停 1783，shenji 上线；确认无双写 |

## 五、建议实施顺序

1. 步骤 1 迁移（含 magic 冲突裁决）—— 前置，不做后面都无意义
2. 步骤 3 修复统计显示（依赖档案，直接解决你看到的问题）
3. 步骤 2 + 4 管理与捞回（档案、状态机、历史运行聚合）
4. 步骤 5 悬浮说明窗（依赖文档解析器移植）

一步一验：迁移后对账 DB 行数；修复后调 stats 接口确认无 `magic_xxx`；
捞回后确认文件与池状态同步；悬浮窗在浏览器实测 2s 弹出与外部点击关闭。
