# MT5 版功能补完实施路线图

**基于**: [MT4 vs MT5 差异分析报告](./mt4_vs_mt5_gap_analysis.md)  
**生成时间**: 2026-10-14  
**总工作量**: 40-50 天  
**实施周期**: 3 个月（分阶段）

---

## 📋 快速导航

- [立即实施（本周）](#week-1-立即实施)
- [高优先级（2周内）](#week-2-3-高优先级)
- [中优先级（1个月内）](#month-1-中优先级)
- [低优先级（季度内）](#quarter-1-低优先级)

---

## Week 1: 立即实施

### 🚨 Task 1.2: AI 人设管理移植

**为什么现在做**: 防止成本失控（频繁调用外部付费 API）

**工作量**: 2-3 天

**步骤**:
1. 创建 `ai/` 目录
2. 移植 `ai/persona_manager.py` from MT4
3. 创建 `data/persona/soul.md` + `memory.md`（默认"金探"人设）
4. 修改 `dashboard/ai_api.py`:
   ```python
   from ai.persona_manager import PersonaManager
   
   # 在 chat 端点注入工具使用纪律
   system_prompt = persona_mgr.build_system_prompt(lang="zh-CN")
   ```
5. 测试工具调用优先级（本地工具 > 外部 API）
6. 编写 `tests/test_persona_manager.py`

**验收标准**:
- [ ] AI 对话带"金探"人设
- [ ] SOUL 文件可编辑（≤2000 字校验）
- [ ] 工具调用优先 `get_market_price` 等本地工具
- [ ] Alpha Vantage 调用次数显著减少

**交付物**: commit + 测试报告

---

## Week 2-3: 高优先级

### 🔥 Task 1.1: 监督者系统移植

**为什么重要**: 实盘风险管理核心能力

**工作量**: 3-4 天

**步骤**:
1. 创建 `services/` 目录
2. 移植 `services/supervisor.py` from MT4:
   - `TradeSupervisor` 类
   - 告警规则（胜率/连续亏损/闪电单/硬止损）
   - 策略健康度计算
3. 创建 `dashboard/supervisor_api.py`:
   ```python
   @router.get("/supervisor/overview")
   def get_overview():
       return supervisor.get_overview()
   
   @router.get("/supervisor/strategy/{strategy_name}")
   def get_strategy_health(strategy_name: str):
       return supervisor.get_strategy_health(strategy_name)
   
   @router.get("/supervisor/alerts")
   def get_alerts(since: int = None):
       return supervisor.get_alerts(since)
   ```
4. 集成到引擎:
   - `tools/run_engine.py` 初始化 supervisor
   - 开仓时调用 `supervisor.on_trade_open(...)`
   - 平仓时调用 `supervisor.on_trade_close(...)`
5. 前端页面 `web/src/views/SupervisorView.vue`:
   - 策略健康度卡片（胜率、连续亏损、告警数）
   - 告警列表（时间、策略、问题、严重程度）
   - 活跃持仓监控
6. 编写 `tests/test_supervisor.py`（单元测试 + 集成测试）

**验收标准**:
- [ ] 开仓时记录入场快照（策略、方向、价格、entry_factors）
- [ ] 平仓后自动分析交易质量（闪电单、硬止损、利润回撤）
- [ ] 策略健康度实时更新（胜率、avg_loss_vs_win_ratio）
- [ ] 告警系统触发（连续亏损 ≥4、胜率 <40%）
- [ ] 前端实时显示策略健康卡片
- [ ] WS 推送告警到前端

**交付物**: commit + 前端截图 + 测试报告

---

### 🔥 Task 1.3: 回测引擎移植

**为什么重要**: 策略研发闭环完整，符合 AGENTS.md §4.3 晋升口径

**工作量**: 7-10 天

**步骤**:

#### Phase 1: 核心引擎（3-4天）
1. 创建 `engine/backtest.py`:
   - `BacktestEngine` 类
   - 数据加载器（从 `market_data.db` 读取 OHLCV）
   - 虚拟账户（余额、持仓、成交）
   - 逐 bar 模拟（开仓/平仓逻辑）
   - 滑点/手续费模拟
2. 移植 MT4 的 ex-riding 剔除逻辑:
   ```python
   def _filter_ex_riding(trades: list[dict], data_end_ts: int) -> list[dict]:
       """剔除数据末端 4h 内开仓且未平仓的骑单"""
       cutoff = data_end_ts - 4 * 3600
       return [t for t in trades if t["entry_time"] < cutoff or t["exit_time"] is not None]
   ```
3. 报告生成器:
   - 胜率、盈亏比、最大回撤、夏普比率
   - 净利差（剔除 ex-riding 后）
   - 权益曲线绘图（matplotlib → PNG）

#### Phase 2: API 和前端（2-3天）
4. 创建 `dashboard/backtest_api.py`:
   ```python
   @router.post("/backtest/run")
   async def run_backtest(config: BacktestConfig):
       # 异步任务（避免阻塞）
       task_id = await backtest_engine.run_async(config)
       return {"task_id": task_id}
   
   @router.get("/backtest/status/{task_id}")
   def get_backtest_status(task_id: str):
       return backtest_engine.get_status(task_id)
   
   @router.get("/backtest/report/{task_id}")
   def get_backtest_report(task_id: str):
       return backtest_engine.get_report(task_id)
   ```
5. 前端页面 `web/src/views/BacktestView.vue`:
   - 参数配置表单（策略、周期、日期范围、初始资金）
   - 进度条（实时显示回测进度）
   - 报告展示（表格 + 权益曲线图）
   - 四口径对比视图（全样本/可复现窗口 × M30/M15）

#### Phase 3: 晋升自动化（2-3天）
6. 四口径晋升检查:
   ```python
   def check_promotion_criteria(strategy: str) -> dict:
       """四口径同向为正 → 可晋升"""
       results = {
           "M30_full": run_backtest(strategy, "M30", "2024-01-01", "2026-10-14"),
           "M30_reproducible": run_backtest(strategy, "M30", "2025-07-01", "2026-10-14"),
           "M15_full": run_backtest(strategy, "M15", "2024-01-01", "2026-10-14"),
           "M15_reproducible": run_backtest(strategy, "M15", "2025-07-01", "2026-10-14"),
       }
       all_positive = all(r["net_pnl"] > 0 for r in results.values())
       return {"eligible": all_positive, "results": results}
   ```
7. 集成到策略管理:
   - 策略详情页显示"晋升检查"按钮
   - 检查通过 → 自动标记 `enabled=true` 并移到主池
   - 检查失败 → 显示详细报告（哪个口径为负）

**验收标准**:
- [ ] 支持 M15/M30 多周期回测
- [ ] 生成标准回测报告（胜率、盈亏比、最大回撤、夏普比率）
- [ ] ex-riding 剔除逻辑正确（数据末端 4h 骑单不计入净利差）
- [ ] 全样本/可复现窗口双口径对比
- [ ] 四口径同向为正 → 自动标记"可晋升"
- [ ] 前端进度实时更新（WS 推送）
- [ ] 权益曲线图正确渲染

**交付物**: commit + 回测报告样例 + 测试报告（含蒙特卡洛验证）

---

## Month 1: 中优先级

### ⚡ Task 2.1: MCP 管理器移植

**工作量**: 4-5 天

**步骤**:
1. 创建 `ai/mcp_config.py` + `ai/mcp_runtime.py` + `ai/mcp_client.py`
2. 移植 MT4 MCP 配置管理（启用/禁用/参数）
3. MCP 运行时健康检查（连接状态/工具清单）
4. 创建 `dashboard/mcp_api.py`（CRUD 接口）
5. 前端页面 `web/src/views/McpStoreView.vue`（可选）
6. 集成到 `dashboard/ai_api.py`（AI 对话可调用 MCP 工具）
7. 测试 MCP 工具调用链路

**验收标准**:
- [ ] MCP 服务器配置持久化（`data/ai/mcp_config.json`）
- [ ] MCP 运行时启动/停止/健康检查
- [ ] AI 对话可调用 MCP 外部工具（天气、新闻、搜索）
- [ ] 工具调用日志记录（时间、工具名、参数、结果）

---

### ⚡ Task 2.2: Skill 管理器移植

**工作量**: 3-4 天

**步骤**:
1. 创建 `ai/skill_loader.py` + `ai/skill_config.py`
2. Skill 扫描和加载（从 `data/skills/` 目录）
3. Skill 热重载（无需重启）
4. 创建 `dashboard/skill_api.py`（CRUD 接口）
5. 前端页面 `web/src/views/SkillStoreView.vue`（可选）
6. 集成到 `dashboard/ai_api.py`（AI 对话可调用 Skill）
7. 测试 Skill 加载和调用

**验收标准**:
- [ ] Skill 热加载（修改 Skill 文件后自动重载）
- [ ] Skill 配置管理（启用/禁用）
- [ ] AI 对话可调用 Skill
- [ ] Skill 权限管理（只有启用的 Skill 可调用）

---

### ⚡ Task 2.3: 工具注册中心 + 上下文构建器

**工作量**: 4-5 天

**步骤**:
1. 创建 `ai/tool_registry.py`:
   - 工具动态注册/注销
   - 工具权限管理
   - 工具调用统计
2. 创建 `ai/context_builder.py`:
   - 实时行情上下文（`get_market_price` 结果）
   - 持仓上下文（`get_positions` 结果）
   - 账户上下文（`get_account_info` 结果）
   - 策略运行状态上下文
3. 集成到 `dashboard/ai_api.py`:
   ```python
   context = context_builder.build(include=["market", "positions", "account"])
   system_prompt = persona_mgr.build_system_prompt(lang="zh-CN")
   messages = [{"role": "system", "content": system_prompt + "\n\n" + context}, ...]
   ```
4. 测试上下文注入和工具调用

**验收标准**:
- [ ] 工具动态注册/注销
- [ ] AI 对话自动注入实时上下文（用户无感知）
- [ ] 工具调用统计（次数、成功率、平均耗时）
- [ ] 工具权限管理（危险工具需要确认）

---

## Quarter 1: 低优先级

### 🌟 Task 3.1: 纸面交易完整实现

**工作量**: 3-4 天

**步骤**:
1. 创建 `core/paper_bridge.py`:
   - 纸面交易账户（余额、持仓、成交）
   - 纸面交易执行器（开仓/平仓逻辑）
   - CSV 日志导出
2. 修改 `dashboard/ue2_api.py` 的 `/paper-trading/reset`:
   ```python
   from core.paper_bridge import PaperBridge
   
   @router.post("/paper-trading/reset")
   def api_paper_reset():
       bridge = PaperBridge()
       bridge.reset_all()
       return {"ok": True, "balance": 10000, "positions": [], "trades": []}
   ```
3. 集成到 Supervisor（纸面交易也受监督）
4. 前端集成（重置按钮 → 确认对话框 → 成功提示）
5. 测试纸面交易流程

**验收标准**:
- [ ] 纸面交易账户独立管理
- [ ] 重置功能真实生效（清空持仓、历史归零）
- [ ] CSV 日志导出（`data/paper/paper_trades.csv`）
- [ ] Supervisor 集成（纸面交易也生成告警）

---

### 🌟 Task 3.2: 外部数据源集成

**工作量**: 2 天

**步骤**:
1. 创建 `dashboard/external_data_api.py`
2. 外部 API key 配置（加密存储到 `data/ai/external_sources.json`）
3. 数据拉取任务管理（定时/手动）
4. 数据缓存管理（TTL、容量限制）
5. 前端配置页面
6. 测试外部数据拉取

**验收标准**:
- [ ] 外部 API key 加密存储
- [ ] 数据拉取任务管理（Alpha Vantage / NewsAPI / 金十数据）
- [ ] 数据缓存管理（Redis 或文件缓存）
- [ ] 前端配置页面（添加/删除数据源）

---

### 🌟 Task 3.3: 报告系统自动化

**工作量**: 3 天

**步骤**:
1. 创建 `dashboard/reports_api.py`
2. 报告生成器（周报/月报/年报）:
   - 策略健康度汇总（from Supervisor）
   - 交易质量分析（胜率、盈亏比、告警数）
   - 盈亏曲线图
3. Cron 集成（每周一 09:00 自动生成周报）:
   ```python
   # 在 dashboard/app.py lifespan 启动时注册
   schedule.every().monday.at("09:00").do(generate_weekly_report)
   ```
4. 历史报告归档（`docs/reports/`）
5. 前端报告列表页（下载/预览）
6. 测试报告生成

**验收标准**:
- [ ] 周报/月报/年报自动生成（Markdown + HTML）
- [ ] 报告内容完整（策略健康度、交易质量、盈亏分析、告警汇总）
- [ ] 历史报告归档（`docs/reports/shadow_weekly_*.md`）
- [ ] 前端一键下载报告（PDF/HTML）
- [ ] Cron 任务正常运行（每周一 09:00）

---

## 📊 进度追踪

| 阶段 | 任务 | 工作量 | 状态 | 完成时间 |
|------|------|--------|------|----------|
| Week 1 | Task 1.2: AI 人设管理 | 2-3 天 | 🔲 待开始 | - |
| Week 2-3 | Task 1.1: 监督者系统 | 3-4 天 | 🔲 待开始 | - |
| Week 2-3 | Task 1.3: 回测引擎 | 7-10 天 | 🔲 待开始 | - |
| Month 1 | Task 2.1: MCP 管理器 | 4-5 天 | 🔲 待开始 | - |
| Month 1 | Task 2.2: Skill 管理器 | 3-4 天 | 🔲 待开始 | - |
| Month 1 | Task 2.3: 工具注册中心 | 4-5 天 | 🔲 待开始 | - |
| Quarter 1 | Task 3.1: 纸面交易 | 3-4 天 | 🔲 待开始 | - |
| Quarter 1 | Task 3.2: 外部数据源 | 2 天 | 🔲 待开始 | - |
| Quarter 1 | Task 3.3: 报告系统 | 3 天 | 🔲 待开始 | - |

**总进度**: 0% (0/9 tasks completed)

---

## 🎯 里程碑

- **M1 (Week 1 end)**: AI 人设管理完成，成本风险缓解 ✅
- **M2 (Week 3 end)**: 监督者 + 回测引擎完成，核心风控和研发能力就位 ✅
- **M3 (Month 1 end)**: AI 生态完整（MCP + Skill + 工具注册），功能对齐 MT4 ✅
- **M4 (Quarter 1 end)**: 所有功能补完，功能完全对齐 MT4 ✅

---

## 📝 变更记录

| 日期 | 变更内容 | 原因 |
|------|----------|------|
| 2026-10-14 | 创建路线图 | 基于差异分析报告 |

---

**维护者**: 开发团队  
**审阅者**: 产品负责人  
**最后更新**: 2026-10-14
