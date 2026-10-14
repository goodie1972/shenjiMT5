# 神机 MT4 vs MT5 功能差异分析报告

**生成时间**: 2026-10-14  
**分析范围**: D:\backup\BaoBao\PythonProgram\xauusd (MT4版) vs D:\backup\BaoBao\PythonProgram\shenjiMT5 (MT5版)  
**分析方法**: 代码审计 + 架构对比 + 模块清单

---

## 一、执行摘要

MT5 版本是 MT4 版本的架构简化重构，采用 Day1 规矩重新建库。经过完整代码对比，发现 **MT5 版缺失 9 个关键模块**，其中 **3 个高优先级、4 个中优先级、2 个低优先级**。

### 核心差异统计

| 维度 | MT4 版 | MT5 版 | 差异 |
|------|--------|--------|------|
| 后端路由文件 | 23 个 | 9 个 | **缺失 14 个** |
| 前端组件 | 49 个 Vue | 50 个 Vue | 基本持平 |
| AI 服务模块 | 16 个 (persona/mcp/skill/tools) | 2 个 (ai_api/copilot) | **缺失 14 个** |
| 监督系统 | 完整 (409 行) | **缺失** | 无 |
| 回测引擎 | 完整 (97KB) | **缺失** | 无 |
| 纸面交易 | 完整 | 占位 (未实现) | 功能空壳 |

---

## 二、缺失功能清单（按优先级）

### 🔴 P0 - 关键缺失（影响核心功能）

#### 1. **监督者系统 (Supervisor)**
- **MT4 路径**: `services/supervisor.py` (409 行) + `dashboard/backend/routes/supervisor.py`
- **MT5 状态**: ❌ 完全缺失
- **功能描述**:
  - 实时追踪每笔开仓信息（策略、方向、价格、入场因子）
  - 平仓后自动分析交易质量，标记异常行为
  - 按策略统计健康度指标，生成告警
  - 运行时活跃持仓监控
- **告警规则**: 胜率阈值、连续亏损、闪电单占比、硬止损占比、DI门禁有效性、利润回撤分析
- **影响**: 无法进行策略行为监督和风险预警，缺少关键的交易质量分析层
- **工作量估计**: 3-4 天（含测试）

#### 2. **回测引擎 (Backtest)**
- **MT4 路径**: `dashboard/backend/routes/backtest.py` (97KB，最大模块)
- **MT5 状态**: ❌ 完全缺失
- **功能描述**:
  - 历史数据回测（M1/M5/M15/M30/H1/H4/D1 多周期）
  - 策略参数优化
  - 回测报告生成（胜率、盈亏比、最大回撤、夏普比率等）
  - 蒙特卡洛模拟
- **影响**: 无法进行策略验证和参数优化，违反 AGENTS.md §4.3 晋升口径要求
- **工作量估计**: 7-10 天（复杂度高）

#### 3. **AI 人设管理 (Persona Manager)**
- **MT4 路径**: `services/agent/persona_manager.py` (17KB)
- **MT5 状态**: ❌ 完全缺失
- **功能描述**:
  - SOUL.md + MEMORY.md 双文件人设模型
  - 工具使用纪律注入（优先本地工具，减少外部 API 调用）
  - 双语人设支持（zh-CN / en-US）
  - 默认人设"金探"（专业 XAUUSD 量化分析师）
- **影响**: AI 助手（dashboard/ai_api.py）无人设约束，可能频繁调用外部付费 API，缺少专业领域人设
- **工作量估计**: 2-3 天

---

### 🟡 P1 - 重要缺失（影响用户体验）

#### 4. **MCP 管理器 (MCP Config/Runtime/Marketplace)**
- **MT4 路径**: 
  - `services/agent/mcp_config.py` (25KB)
  - `services/agent/mcp_runtime.py` (11KB)
  - `services/agent/mcp_marketplace.py` (19KB)
  - `services/agent/mcp_client.py` (28KB)
- **MT5 状态**: ❌ 完全缺失
- **功能描述**:
  - MCP 服务器配置管理（启用/禁用、参数配置）
  - MCP 运行时连接管理（启动/停止/健康检查）
  - MCP 市场（内置服务器安装/更新/卸载）
  - MCP 工具调用客户端
- **影响**: AI 助手无法使用 MCP 外部工具（天气、新闻、搜索等），功能受限
- **工作量估计**: 4-5 天

#### 5. **Skill 管理器 (Skill Loader/Marketplace)**
- **MT4 路径**:
  - `services/agent/skill_loader.py` (8KB)
  - `services/agent/skill_marketplace.py` (23KB)
  - `services/agent/skill_config.py` (4KB)
- **MT5 状态**: ❌ 完全缺失
- **功能描述**:
  - Skill 加载器（扫描/加载/热重载）
  - Skill 市场（发布/安装/更新/卸载）
  - Skill 配置管理
- **影响**: 无法动态扩展 AI 助手能力，skill 生态无法建立
- **工作量估计**: 3-4 天

#### 6. **工具注册中心 (Tool Registry)**
- **MT4 路径**: `services/agent/tool_registry.py` (17KB)
- **MT5 状态**: ❌ 完全缺失
- **功能描述**:
  - 工具动态注册/注销
  - 工具权限管理
  - 工具调用统计
  - 工具描述自动生成（用于 LLM function calling）
- **影响**: AI 工具管理混乱，无法统一管理工具权限和调用链路
- **工作量估计**: 2-3 天

#### 7. **上下文构建器 (Context Builder)**
- **MT4 路径**: `services/agent/context_builder.py` (12KB)
- **MT5 状态**: ❌ 完全缺失
- **功能描述**:
  - 实时行情上下文注入
  - 持仓/账户/成交上下文注入
  - 策略运行状态上下文注入
  - 新闻/信号上下文注入
- **影响**: AI 助手缺少实时上下文，回答可能脱离当前市场状态
- **工作量估计**: 2 天

---

### 🟢 P2 - 一般缺失（可延后实现）

#### 8. **纸面交易完整实现 (Paper Trading)**
- **MT4 路径**: `dashboard/backend/routes/paper_trading.py` (1.9KB) + `papertest/` 模块
- **MT5 状态**: ⚠️ 占位符存在，但功能未实现（直接返回 "本地纸面模式未启用（D4）"）
- **功能描述**:
  - 纸面交易账户管理
  - 纸面持仓/成交记录
  - 纸面交易重置
  - CSV 日志导出
- **影响**: 无法进行无风险的策略实盘验证
- **工作量估计**: 3-4 天（需要 bridge 层支持）

#### 9. **外部数据源 (External Data)**
- **MT4 路径**: `dashboard/backend/routes/external_data.py` (5KB)
- **MT5 状态**: ❌ 完全缺失
- **功能描述**:
  - 外部数据源配置（API key 管理）
  - 数据拉取任务管理
  - 数据缓存管理
- **影响**: 无法集成外部宏观数据、新闻数据、舆情数据
- **工作量估计**: 2 天

---

## 三、已实现但有差异的模块

### 1. **交易搭子 (Copilot)** ✅
- **MT5 独有功能**，MT4 版不存在
- 已完整实现：前端 UI + 后端管线 + 对抗性测试 + Playwright QA
- **状态**: commit 0deebda，179 tests passed, 22/22 QA passed

### 2. **AI 对话 (AI API)** ⚠️
- **MT4**: `dashboard/backend/routes/ai.py` (38KB) - 完整的会话管理、流式响应、工具调用
- **MT5**: `dashboard/ai_api.py` (16KB) - 基础对话功能，缺少 persona/mcp/skill 集成
- **差异**: MT5 版功能简化，缺少人设管理和外部工具生态

### 3. **策略管理 (Strategies)** ⚠️
- **MT4**: `dashboard/backend/routes/strategies.py` (11KB) - 策略增删改查、参数热更新、晋升管理
- **MT5**: `dashboard/ue2_api.py` 部分功能 - 基础策略池管理，缺少晋升口径检查
- **差异**: MT5 版缺少策略晋升自动化检查（四口径同向为正）

### 4. **报告系统 (Reports)** ⚠️
- **MT4**: `dashboard/backend/routes/reports.py` (22KB) - 周报/月报/年报自动生成
- **MT5**: 部分功能在 `docs/reports/shadow_weekly_*.md` - 手动生成，无自动化
- **差异**: MT5 版无自动报告生成机制

---

## 四、架构差异分析

### MT4 架构（复杂生态）
```
xauusd/
├── services/
│   ├── supervisor.py          # 监督者
│   ├── agent/                 # AI 生态
│   │   ├── persona_manager.py
│   │   ├── mcp_*.py
│   │   ├── skill_*.py
│   │   ├── tool_registry.py
│   │   └── context_builder.py
│   └── ...
├── dashboard/backend/
│   ├── routes/ (23 个路由文件)
│   ├── ai_service.py
│   ├── trade_analysis_ai.py
│   └── ...
└── papertest/                 # 纸面交易模块
```

### MT5 架构（简化重构）
```
shenjiMT5/
├── copilot/                   # 新增：交易搭子
│   ├── orchestrator.py
│   ├── frame_builder.py
│   └── ...
├── dashboard/
│   ├── app.py
│   ├── ai_api.py             # 简化版 AI
│   ├── copilot_api.py
│   ├── legacy_api.py
│   ├── ue2_api.py
│   ├── ue3_api.py
│   └── queries.py
└── (缺失 services/agent/ 整个生态)
```

**设计哲学差异**:
- **MT4**: 完整生态，强调扩展性（MCP/Skill/Tool 三层架构）
- **MT5**: 简化重构，强调契约和测试覆盖（Day1 规矩）

---

## 五、对抗性检查发现的问题

### 1. **交易搭子模块** ✅
- **安全性**: 已通过 43 个对抗性测试（命名卡口 + API 滥用 + WS 桥接健壮性）
- **健壮性**: 已通过 22 个 Playwright 模拟测试
- **结论**: 无安全漏洞，架构健壮

### 2. **纸面交易模块** ❌
- **问题**: 功能占位符，未实现
- **风险**: 用户点击"重置纸面交易"无任何效果，UI 无错误提示
- **建议**: 要么实现，要么前端隐藏该入口

### 3. **AI 对话模块** ⚠️
- **问题**: 缺少工具使用纪律注入，可能频繁调用外部付费 API
- **风险**: 成本失控（Alpha Vantage / NewsAPI 等有 rate limit）
- **建议**: 移植 MT4 的 `_TOOLING_RULES_ZH`，强制优先使用本地工具

### 4. **策略晋升流程** ⚠️
- **问题**: 缺少自动化晋升口径检查（AGENTS.md §4.3 四口径同向为正）
- **风险**: 人工检查遗漏，劣质策略进入实盘池
- **建议**: 实现自动化晋升门禁（回测 + 可复现窗口 + ex-riding 剔除）

---

## 六、改进方案和实施计划

### Phase 1: 核心补完（P0 优先级）

#### Task 1.1: 监督者系统移植
**工作量**: 3-4 天  
**依赖**: 无  
**交付物**:
1. `services/supervisor.py` - 移植 MT4 版本，适配 MT5 contract_risk
2. `dashboard/supervisor_api.py` - API 路由
3. `tests/test_supervisor.py` - 单元测试
4. `web/src/views/SupervisorView.vue` - 前端页面
5. 集成到 `tools/run_engine.py` 和 `dashboard/app.py`

**验收标准**:
- 开仓时记录入场快照
- 平仓后自动分析交易质量
- 策略健康度实时更新
- 告警系统触发（连续亏损/胜率/闪电单/硬止损）
- 前端实时显示策略健康卡片

#### Task 1.2: AI 人设管理移植
**工作量**: 2-3 天  
**依赖**: 无  
**交付物**:
1. `ai/persona_manager.py` - 移植 MT4 版本
2. `data/persona/soul.md` + `memory.md` - 默认人设文件
3. `dashboard/ai_api.py` 集成人设系统
4. `tests/test_persona_manager.py` - 单元测试
5. 工具使用纪律注入（优先本地工具）

**验收标准**:
- AI 对话带"金探"人设
- SOUL 可编辑（≤2000 字校验）
- 工具调用优先 get_market_price/get_positions 等本地工具
- 减少外部 API 调用（Alpha Vantage / NewsAPI）

#### Task 1.3: 回测引擎移植
**工作量**: 7-10 天  
**依赖**: Task 1.1 (Supervisor)  
**交付物**:
1. `engine/backtest.py` - 回测引擎核心
2. `dashboard/backtest_api.py` - API 路由
3. `tests/test_backtest.py` - 单元测试（含蒙特卡洛）
4. `web/src/views/BacktestView.vue` - 前端页面（参数配置、进度、报告）
5. 四口径晋升自动化检查集成

**验收标准**:
- 支持 M15/M30 多周期回测
- 生成标准回测报告（胜率、盈亏比、最大回撤、夏普比率）
- ex-riding 剔除逻辑（数据末端 4h 骑单不计入净利差）
- 全样本/可复现窗口双口径对比
- 四口径同向为正 → 自动标记"可晋升"

---

### Phase 2: 生态补完（P1 优先级）

#### Task 2.1: MCP 管理器移植
**工作量**: 4-5 天  
**依赖**: Task 1.2 (Persona)  
**交付物**:
1. `ai/mcp_config.py` + `mcp_runtime.py` + `mcp_client.py` - 移植 MT4 版本
2. `ai/mcp_marketplace.py` - MCP 市场（可选）
3. `dashboard/mcp_api.py` - API 路由
4. `tests/test_mcp_*.py` - 单元测试
5. `web/src/views/McpStoreView.vue` - 前端页面

**验收标准**:
- MCP 服务器配置管理（启用/禁用/参数）
- MCP 运行时健康检查（连接状态/工具清单）
- AI 对话可调用 MCP 外部工具
- 工具调用日志记录

#### Task 2.2: Skill 管理器移植
**工作量**: 3-4 天  
**依赖**: Task 1.2 (Persona)  
**交付物**:
1. `ai/skill_loader.py` + `skill_config.py` - 移植 MT4 版本
2. `ai/skill_marketplace.py` - Skill 市场（可选）
3. `dashboard/skill_api.py` - API 路由
4. `tests/test_skill_*.py` - 单元测试
5. `web/src/views/SkillStoreView.vue` - 前端页面

**验收标准**:
- Skill 热加载（无需重启）
- Skill 市场安装/卸载
- AI 对话可调用 Skill
- Skill 权限管理

#### Task 2.3: 工具注册中心 + 上下文构建器
**工作量**: 4-5 天  
**依赖**: Task 2.1, Task 2.2  
**交付物**:
1. `ai/tool_registry.py` - 工具注册中心
2. `ai/context_builder.py` - 上下文构建器
3. `dashboard/ai_api.py` 集成工具注册和上下文
4. `tests/test_tool_registry.py` + `test_context_builder.py`

**验收标准**:
- 工具动态注册/注销
- AI 对话自动注入实时上下文（行情/持仓/账户）
- 工具调用统计和权限管理

---

### Phase 3: 功能增强（P2 优先级）

#### Task 3.1: 纸面交易完整实现
**工作量**: 3-4 天  
**依赖**: Task 1.1 (Supervisor)  
**交付物**:
1. `core/paper_bridge.py` - 纸面交易桥接（移植 MT4 papertest 模块）
2. `dashboard/ue2_api.py` 实现 `/paper-trading/reset` 真实逻辑
3. `data/paper/` 目录结构
4. `tests/test_paper_trading.py` - 单元测试
5. 前端集成（重置按钮 → 确认对话框 → 成功提示）

**验收标准**:
- 纸面交易账户独立管理（余额、持仓、成交）
- 重置功能真实生效（清空持仓、历史归零）
- CSV 日志导出
- Supervisor 集成（纸面交易也受监督）

#### Task 3.2: 外部数据源集成
**工作量**: 2 天  
**依赖**: Task 2.1 (MCP)  
**交付物**:
1. `dashboard/external_data_api.py` - 移植 MT4 版本
2. `config/external_sources.json` - 数据源配置模板
3. `tests/test_external_data.py`
4. 前端配置页面

**验收标准**:
- 外部 API key 配置（加密存储）
- 数据拉取任务管理（定时/手动）
- 数据缓存管理（TTL、容量限制）

#### Task 3.3: 报告系统自动化
**工作量**: 3 天  
**依赖**: Task 1.1 (Supervisor), Task 1.3 (Backtest)  
**交付物**:
1. `dashboard/reports_api.py` - 移植 MT4 版本
2. `tools/generate_report.py` - 报告生成器
3. Cron 集成（每周一 09:00 自动生成周报）
4. `tests/test_reports.py`
5. 前端报告列表页

**验收标准**:
- 周报/月报/年报自动生成（Markdown + HTML）
- 报告内容：策略健康度、交易质量、盈亏分析、告警汇总
- 历史报告归档（`docs/reports/`）
- 前端一键下载报告

---

## 七、实施优先级建议

### 🚨 立即实施（本周内）
1. **Task 1.2: AI 人设管理移植**（2-3 天）
   - 风险：成本失控（频繁调用外部 API）
   - 收益：AI 对话质量提升 + 成本控制

### 🔥 高优先级（2 周内）
2. **Task 1.1: 监督者系统移植**（3-4 天）
   - 风险：无法及时发现策略异常
   - 收益：实盘风险管理核心能力

3. **Task 1.3: 回测引擎移植**（7-10 天）
   - 风险：违反 AGENTS.md 晋升口径，无法验证策略
   - 收益：策略研发闭环完整

### ⚡ 中优先级（1 个月内）
4. **Task 2.1: MCP 管理器移植**（4-5 天）
5. **Task 2.2: Skill 管理器移植**（3-4 天）
6. **Task 2.3: 工具注册中心 + 上下文构建器**（4-5 天）

### 🌟 低优先级（季度内）
7. **Task 3.1: 纸面交易完整实现**（3-4 天）
8. **Task 3.2: 外部数据源集成**（2 天）
9. **Task 3.3: 报告系统自动化**（3 天）

---

## 八、风险评估

### 技术风险
1. **回测引擎复杂度高**：MT4 版本 97KB，包含大量边界情况处理，移植时可能遗漏细节
   - **缓解**: 移植时保持完整测试覆盖，逐模块验证
2. **MCP/Skill 生态依赖外部库**：可能与 MT5 环境冲突
   - **缓解**: 虚拟环境隔离，依赖版本锁定

### 资源风险
1. **工作量大**：总计约 40-50 天工作量
   - **缓解**: 分阶段实施，优先 P0 任务
2. **测试成本高**：每个模块需要单元测试 + 集成测试 + QA
   - **缓解**: 复用 MT4 测试用例，自动化 QA 脚本

### 业务风险
1. **回测引擎缺失期间无法验证新策略**
   - **缓解**: 优先实施 Task 1.3，2 周内完成
2. **监督系统缺失期间实盘风险高**
   - **缓解**: 优先实施 Task 1.1，1 周内完成

---

## 九、结论

MT5 版本在架构简化和测试覆盖上优于 MT4 版本（Day1 规矩、契约三同步、179 tests），但在功能完整性上存在显著差距，**缺失 9 个关键模块**，其中 **监督者系统、回测引擎、AI 人设管理** 三个模块为最高优先级。

建议按照上述实施计划，用 **2 周时间完成 P0 任务**（监督者 + 人设 + 回测），**1 个月完成 P1 任务**（MCP + Skill + 工具注册），**季度内完成 P2 任务**（纸面交易 + 外部数据 + 报告自动化），最终实现功能对齐。

交易搭子模块（Copilot）是 MT5 独有的创新功能，已完整实现并通过对抗性测试，可作为 MT5 版本的差异化特性保留。

---

**报告生成者**: ZCode Agent  
**审计方法**: 代码对比 + 架构分析 + 模块清单  
**置信度**: 高（基于完整代码审查）
