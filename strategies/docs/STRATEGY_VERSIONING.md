# 策略版本管理规范

## Magic Number 编号规则

6位数字：`PP` + `NN` + `VV`

| 位段 | 位数 | 含义 |
|------|------|------|
| PP   | 2    | 策略类型（新策略）；存量策略沿用历史含义（`66`=自研，`88`=借鉴） |
| NN   | 2    | 新策略：类型内上线序号，从 01 递增；存量策略保留原序号 |
| VV   | 2    | 版本号，从01开始按修改次数递增 |

### 策略类型 PP 表（2026-08-28 起，仅用于新策略）

| PP | 策略类型 | 说明 |
|----|---------|------|
| 11 | 多因子 | 多因子综合评分 / 合流共识（Score 系统） |
| 22 | 事件驱动 | ICT / 价格行为（FVG、Order Block、Liquidity Sweep 等） |
| 33 | 机器学习 | ML / AI 模型（如 XGBoost） |
| 66 | 趋势追踪 | 顺势、突破、回调入场（EMA/MA 方向、MACD、Stoch 趋势等） |
| 77 | 价值回归 | 基于 RSI/MFI 等振荡指标极端值的均值回归 |
| 88 | 价格回归 | 基于价格相对布林带/均线的偏离（纯价格结构）回归 |
| 99 | 不能定位 | 无法归入上述类型的策略 |

### 文件名与版本号必须同步（E10）

- 文件名格式：`{YYYYMMDD}_{name}_v{版本号}.py`，其中 `{版本号}` **必须等于**模块级 `STRATEGY_VERSION`。
- 改 `STRATEGY_VERSION` 时必须**同步重命名文件**；只改常量不改文件名会被校验器判 **E10（ERROR）**，提交被拒。
- 版本号含小数点时文件名用下划线：`v2.2` → `file_v2_2.py`。原因是 scanner 用
  `importlib.import_module("strategies.<文件名>")` 加载，文件名中的 `.` 会被解析为子模块路径。
- 日期前缀保留文件**首次创建日期**，重命名不改日期。

### docstring 首行版本必须同步（E11，2026-10-29 起强制）

- 策略中心的「说明」直接取模块 docstring **首行**（`strategies/scanner.py::_module_doc_first_line`），
  而版本标签取 `STRATEGY_VERSION`（`_versioned_label`）。两处各写一次版本，升版本时漏改首行
  就会出现「标签 v2.2 / 说明 v2.1」。
- 改 `STRATEGY_VERSION` 时必须同步改 docstring 首行的版本号，否则校验器判 **E11（ERROR）**，提交被拒。
- 首行**不写版本号**是合法的（版本只由标签承载）；首行同时提及多个版本（如
  `v2.2（承接 v2.1 参数）`）也合法，只要包含 `STRATEGY_VERSION` 即可。
- 本地验证：`python tools/validate_strategy_contract.py`；回归闸门：
  `tests/unit/test_strategy_contract_docstring_version.py`。

### 什么时候换 magic（2026-10-29 修订）

- **策略改名（`name` 变化）或新增策略** → **必须分配新 magic**；旧 magic 必须加入
  `STRATEGY_LEGACY_MAGICS`（类属性 `legacy_magics`），用于继续接管该策略的历史持仓
  （`_strategy_magics = {self.magic} | set(self.legacy_magics)`）。
- **仅升版本**（参数调整、逻辑修正、引擎侧保护参数统一等）→ **magic 保持不变**，
  沿用该策略名当前的 magic，只在 `STRATEGY_CHANGELOG` 里记录版本变更。
- 新 magic 取值规则沿用 `PP+NN+VV`，且必须在"全仓已用 magic"里唯一
  （`dashboard/runtime_config.json` 池条目 + `config/settings.py` 兜底池 + 代码常量 + 历史成交都要查）。
- 池条目 `magic` 与模块级 `STRATEGY_MAGIC` 必须同步，否则校验器报错。
- 本规则**取代**早期"参数改动换 magic"的惯例：**改名才换号，改版本不换号**。

> **只增加上下文产出（返回 gates / 补 exit_detail）不算策略逻辑变更**：判定分支、参数、
> 手数与止损几何都没动时，**不升版本号、不换文件名、不换 magic**，只在 `STRATEGY_CHANGELOG`
> 追加一条同版本条目并注明「仅观测增强」。2026-10-30 followave 两策略加 gates 即按此办理。
> （gates 写法见 `STRATEGY_DEVELOPMENT_STANDARDS.md` §十「门禁自报」，契约校验 W9 只告警不阻断。）

### 存量策略 Magic 说明（重要）

- 2026-08-28 之前已上线的策略，magic number **一律保持不变**（`66`/`88` 开头的历史含义「自研/借鉴」仅对存量有效）。
- 新规则只适用于 2026-08-28 之后**新增**的策略。
- 新策略编号：`PP` = 上表类型，`NN` = 该类型内上线序号（从 01 递增），`VV` = 版本号（从 01 递增）。
- 唯一例外：`viprasol_sniper` 于 2026-08-28 由 `661401` 改为 `661400`（原号已由 `m15_followave` 占用，避免撞号）。

### 完整对照表（2026-08-28 更新）

| 策略名 | 类型 | PP | NN | 最新 Magic | 版本范围 | 引擎状态 |
|--------|------|----|----|-----------|---------|---------|
| M30_rsi_bb | 自研 | 66 | 07 | 660707 | v1~v13 | 启用 |
| gold_auto_research | 借鉴 | 88 | 03 | 880306 | v1~v8 | 启用 |
| h1_breakout | 借鉴 | 88 | 03 | 880301 | v1 | 启用 |
| stoch_trend_h1 | 自研 | 66 | 12 | 661201 | v1~v6 | 禁用 |
| stoch_trend_h1_optimized | 自研 | 66 | 12 | 661202 | v7 | 启用 |
| stoch_trend_h1_upgraded | 自研 | 66 | 12 | 661203 | v12 | 禁用 |
| mfi_bb_m30 | 自研 | 66 | 10 | 661001 | v1~v3 | 禁用 |
| mfi_bb_m30_optimized | 自研 | 66 | 10 | 661002 | v3 | 禁用 |
| mfi_bb_m30_upgraded | 自研 | 66 | 10 | 661003 | v8~v16 | 启用 |
| m30_bb_deepreturn | 自研 | 66 | 11 | 661101 | v1 | 禁用 |
| m30_bb_deepreturn_optimized | 自研 | 66 | 11 | 661102 | v1(661101)~v4(661102) | 启用 |
| sanqing_h1 | 借鉴 | 88 | 01 | 880107 | v6~v10 | 启用 |
| sanqing_h1_original | 借鉴 | 88 | 01 | 880106 | v1 | 禁用 |
| sanqing_h1_upgraded | 借鉴 | 88 | 01 | 880108 | v9~v13 | 启用（v13 新6分制+OR门禁+半仓默认开，H1 09-29 21:43 部署） |
| rsi_grading_m30 | 自研 | 66 | 09 | 660901 | v1 | 禁用 |
| rsi_grading_m30_optimized | 自研 | 66 | 09 | 660902 | v3 | 禁用 |
| rsi_grading_m30_upgraded | 自研 | 66 | 09 | 660904 | v5~v7 | 禁用（v7 已下线，文件在 backup/，用户确认有意下线） |
| viprasol_sniper | 自研 | 66 | 14 | 661400 | v1 | 禁用 |
| m15_followave | 自研 | 66 | 14 | 661408 | v1.1~v2.2 | 启用 |
| m30_followave | 自研 | 66 | 14 | 661409 | v1.1~v2.1 | 启用 |
| fish_eaten | 借鉴 | 88 | 01 | 661304 | v1(880601)~v4.2(661304) | v4.2 启用（2026-09-29 入场重标定：ADX 15/45 + 阈值3 + 形态分硬条件，纸面观察）；v2 已下线 09-27 |
| timeprofit_ea | 借鉴 | 88 | 02 | 880203 | v1_original(880202)~v3.1(880203) | 启用（v3.1 修复零开仓） |
| goodma | 借鉴 | 88 | 04 | 880401 | v1~v3_orig | 启用（v3_orig 还原原版，部署周期 M30） |
| kiss | 借鉴 | 88 | 05 | 880501 | v1~v2 | 启用（v2 修复零开仓） |

> 注：本表为历史登记表（含部分已下线策略），完整策略清单以 `strategies/` 目录实际文件为准；表内 `66`/`88` 为存量历史含义（自研/借鉴），新策略按上方「策略类型 PP 表」编号。

## 策略文件命名规范（强制）

所有策略文件必须使用以下格式：

```
strategies/{YYYYMMDD}_{策略名}_v{版本号}.py
```

示例：
- 20260811_gold_auto_research_v1.py
- 20260811_sanqing_h1_upgraded_v11.py

版本号递增规则：
- 每次修改策略逻辑 -> 版本号 +1
- 修改前将原文件移至 `strategies/backup/`
- 生成新版本号的文件

## 版本迭代换文件的完整流程（强制，2026-09-26 起）

策略逻辑修改后**换新文件名**（`{YYYYMMDD}_{策略名}_v{新版本号}.py`）时，**禁止原地覆盖**，
必须按以下 6 步执行，缺一不可：

| # | 步骤 | 操作方式 | 说明 |
|---|------|---------|------|
| 1 | 原文件进 backup | 将旧 `.py` 移至 `strategies/backup/` | 这是**唯一回滚点**，必须先于一切改动存在 |
| 2 | 原说明文档进 backup | 旧 `_cn.md` / `_en.md` 移至 `strategies/backup/docs/` | 与 `.py` 同名成对 |
| 3 | **系统中删除旧策略** | 策略中心「删除」按钮（`POST /api/strategies/batch-remove`），在线时需 `force` | 自动做三件事：① 从策略池 `runtime_config.json` 移除条目 ② 停止引擎内运行实例 ③ 文件再移一次 backup。**仅删文件不删池条目 = 前端刷新后仍读到残留条目** |
| 4 | 新文件放入 `strategies/` | 写入新 `.py`（含新 `STRATEGY_VERSION` / changelog）+ 新命名的说明文档 | scanner 按文件名排序**先出现者胜**，新旧并存时旧文件会顶掉新策略，故步骤 3 必须先完成 |
| 5 | **系统中引入新策略** | 策略中心「添加」到策略池（`POST /api/config/strategy-pool`，body 为 `{"pool": {...}}`） | 沿用原 magic / timeframe / max_positions / mode |
| 6 | 整进程重启引擎 | 杀进程后 `C:\Python314\python.exe dashboard/backend/main.py` | scanner `_strategy_cache` 是进程级缓存，**热重载接口 `/api/engine/restart` 不刷新文件名变化**，不重启则注册表仍显示旧文件名 |

**验证清单（步骤 6 后必查）：**
- `GET /api/strategies/available` 中该策略的 `file` 字段 = 新文件名、`label` = `name v{新版本}`
- `GET /api/config/strategy-pool` 中该策略条目存在且配置无误
- `strategies/backup/` 下有旧 `.py`，`strategies/backup/docs/` 下有旧 `_cn/_en.md`
- `strategies/` 下**不存在**旧文件名

**回滚方法**：把 `strategies/backup/` 的旧 `.py` 与文档移回原位，系统里删除新策略、重新引入旧策略，整进程重启引擎即可。

**禁止行为**：
- ❌ 在原文件上直接覆盖改参数（不换文件、不进 backup）
- ❌ 只改文件不走系统删除/引入（池条目、scanner 缓存、文档名三者会不一致）
- ❌ 新旧文件名并存（同 `name` 时 scanner 取排序靠前者，行为不可预期）

## 说明文档规范

### 文档位置（强制）
- 策略说明文档放在 `strategies/docs/strategies/{YYYYMMDD}_{策略名}_v{版本号}_cn.md`（中文版）和 `{同一文件名}_en.md`（英文版）
- 每个策略必须同时提供两个文件，中文版只含中文，英文版只含英文，**不得混用**
- 和策略 `.py` 文件命名一致（日期+名字+版本号）
- 文档内容包含：入场因子表、出场逻辑表、参数说明

### 文档格式
```
---
name: 策略名
magic: 6位Magic
version: v1
display: 显示名称
desc: 策略简介（中文）
desc_en: Strategy brief (English)
---
```

### 双语要求（强制）

所有策略说明文档必须同时提供中英文版本，具体如下：

1. **frontmatter 字段**：`desc`（中文简介）+ `desc_en`（英文简介）必须同时填写
2. **表格内容**：入场条件、出场逻辑等表格中的中文文本，必须同步在 `dashboard/frontend/src/utils/strategyTranslations.ts` 的 `detailTranslations` 映射表中添加对应英文翻译
3. **新增或修改策略文档时**，必须同步更新 `strategyTranslations.ts`，否则英文界面下表格会显示中文原文
4. 翻译映射 key 为精确中文字符串，value 为英文翻译，建议使用 `"中文字段": "English translation"` 格式

## 策略删除规则

删除策略不是永久删除，而是移至 backup 目录，可随时恢复：

删除前：
  strategies/{文件名}.py
  strategies/docs/{文件名}.md

删除后：
  strategies/backup/{文件名}.py
  strategies/backup/docs/{文件名}.md

恢复方法：从 `strategies/backup/` 将文件移回 `strategies/` 和 `strategies/docs/`，重启引擎即可。

## 策略导入规则

通过策略中心「导入策略」按钮上传 .py 文件：

1. 文件自动规范命名（不符合 YYYYMMDD_name_v1 格式的自动重命名）
2. 上传到 `strategies/` 目录
3. 页面刷新后出现在策略列表中
4. 重启引擎后生效

## CHANGELOG 规范

每个策略文件顶部必须有 `STRATEGY_CHANGELOG`：

```python
STRATEGY_CHANGELOG = [
    {"version": "v1", "magic": 889900, "date": "2026-08-11",
     "desc": "初始版本"},
    {"version": "v2", "magic": 889900, "date": "2026-08-12",
     "desc": "优化出场逻辑，增加中线穿越检查"},
]
```

- `magic` 必须是当前版本对应的实际6位 magic number
- `date` 格式 `YYYY-MM-DD`
- `desc` 用中文，简洁说明本次改动的核心变化

## backup/ 文件命名规范

```
strategies/backup/{YYYYMMDD}_{策略名}_v{版本号}.py
```

例：`strategies/backup/20260615_sanqing_h1_v6.py`

## 兼容旧版 Magic

历史遗留的 777xxx 系列 magic（旧版 MT4 历史成交记录）仍受支持：

| 旧 Magic | 策略 |
|----------|------|
| 777001 | M30_rsi_bb |
| 777002 | H1_v6_hybrid |
| 777003 | gold_auto_research |

新旧 magic 在 `/api/trades/stats` 的 `by_strategy` 分组中自动合并到同一策略族。