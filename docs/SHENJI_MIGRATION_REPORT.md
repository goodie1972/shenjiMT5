# shenji 迁移实施报告

> 对应规划：`SHENJI_MIGRATION_PLAN.md`。本文记录实际执行结果（2026-11-30）。
> 边界：仅 `xauusd`（旧库）→ `shenjiMT5`（升级替代版），与妙算无关。

## 一、执行结果总览

| 项目 | 迁移前 | 迁移后 | 说明 |
|---|---|---|---|
| 1783 旧服务 | 运行中(PID 16748) | **已停止** | 避免双写 |
| 策略 .py（活跃） | shenji 4 | 27 | 迁入 23（保留新库 base/scanner/init） |
| 双语文档 | shenji 4 | 141 | 迁入 137（带 frontmatter） |
| backup 策略 | 0 | 99 | `strategies/backup/xauusd_legacy/` |
| trades | 42 | **4,222** | 迁入 4,180 |
| signals | 704 | **47,203** | 迁入 46,499（id 偏移 +1,000,000） |
| strategy_versions | 无 | **75** | 新建表并迁入 |
| magic_xxx 兜底名 | 存在 | **0** | 全部还原为真实策略名 |
| 策略档案 registry | 无 | **96 条** | `data/strategy_registry.json` |
| logics 接口 | 空占位 `{}` | **55 个策略** | v4 解析器实时解析 |
| 悬停说明窗 | 无 | 已实现 | 停留 2s 弹出，外部点击/✕ 关闭 |

## 二、magic 冲突处理（新库优先 + 旧策略加 a）

以新库 shenji 现有 magic 为准，老库 xauusd 同号策略加 `a` 后缀标识：

| magic | 新库策略（原号） | 旧库策略（加 a） |
|---|---|---|
| 661401 | `m15_followave`（v1.0，在线，18 笔） | `661401a` = `m15_followave(旧)`（v1.7，备份，187 笔） |
| 661402 | `m30_followave`（v1.0，在线，14 笔） | `661402a` = `m30_followave(旧)`（v1.7，备份，169 笔） |
| 661701 | `ema_regime_m30`（v1.0，在线） | `661701a` = `ema_regime_m30(旧)`（v4，备份，19 笔） |
| 661901 | `smoke`（仅新库，无冲突） | — |

规则固化在 `strategy_registry.json` 的 `conflict_policy` 字段，所有反查走 `dashboard/strategy_registry.py`，禁止各处硬编码。

## 三、数据迁移细节

- **时区**：老库 `open_time/close_time` 是 UTC+8 字符串 → 新库 UTC 秒（减 8h）。
- **脏数据修正**：老库 777xxx 系列有 15 笔 `open_time` 晚于 `close_time`（但 hold_seconds 正确），用 `close_ts - hold_seconds` 重建开仓时间。
- **字段兼容**：新库 trades 表结构不变（契约优先）；老库独有的 `swap/commission/context_json/signal_id/indicator_snapshot` 存入旁路表 `legacy_trades_detail`（4,180 行）。
- **名称还原**：写入端历史遗留的 `magic_xxx`（如 `magic_661003`、`magic_880108`）按 `strategy_versions` 表 + 同 magic 高频名还原为真实策略名，trades/signals 均已归零。
- **ohlcv**：以 shenji 的 546,858 根为准（比老库 60,419 更全），不迁。
- **备份**：迁移前备份 `data/backups/market_data_pre_migration_20261130_204436.db`（83 MB）。

## 四、代码变更

| 文件 | 变更 |
|---|---|
| `dashboard/strategy_registry.py` | 新增：策略档案唯一读入口（magic 反查、在线/备份、展示名） |
| `dashboard/strategy_logics.py` | 迁入 v4 解析器，`_find_repo_root()` 自动探测文档目录 |
| `dashboard/legacy_api.py` | `/api/trades/stats` 接入 registry 反查名称，返回 magic_label/status/versions |
| `dashboard/ue2_api.py` | 实现 `/api/strategies/logics`（原空占位）、新增 `/api/strategies/registry`、`/api/strategies/restore` |
| `web/src/api/client.ts` | 新增 3 个 API 封装 |
| `web/src/views/TradeHistoryView.vue` | 策略列改为 `NPopover` 悬停 2s 说明窗（基础逻辑 + 做多/做空进场 + 出场规则） |
| `web/src/locales/{zh-CN,en-US}.json` | 新增 3 个逻辑面板 i18n key |
| `tests/test_migration.py` | 新增 15 条迁移回归测试 |
| `data/strategy_registry.json` | 新增：96 条策略终身档案 |

## 五、验证

- **迁移回归测试**：`tests/test_migration.py` **15/15 通过**。
- **实测 API**（127.0.0.1:8800）：
  - `/api/trades/stats` HTTP 200，`by_strategy` 无 `magic_xxx`，均带 status。
  - `/api/strategies/logics` HTTP 200，55 个策略逻辑。
  - `/api/strategies/registry` HTTP 200，96 条档案，冲突号 `661401a` 正确标记。
- **前端构建**：`npm run build` 通过。
- **全量测试**：4 个失败均在 `tests/test_copilot_naming.py`，是 **2026-10-15 就存在的未提交改动**（copilot 模块被改坏，`bear > bear` 等明显 bug）导致，**与本次迁移无关**，未擅自 revert。

## 六、待用户确认事项

1. **双写风险**：1783 已停；确认新库稳定后可永久停用旧库。
2. **旧改动**：`copilot/features.py` 等 5 个文件有 10 月的未提交损坏改动，是否恢复由用户决定。
3. **策略池对账**：在线策略 11 个（含老库仍在池的），是否需要收敛到新库 4 个核心策略。
4. **EA 源码 / 模型 / 研究数据**：审计发现老库还有 `FreeMT4Bridge.mq4`、`xaubot` 模型、regime 研究数据等，本次聚焦策略与成交主链路，未迁移；如需可后续补迁。
