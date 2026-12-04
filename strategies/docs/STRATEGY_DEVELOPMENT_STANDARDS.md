# 策略开发标准规范

> 本规范是策略开发的**强制性要求**，所有新策略/策略修改必须遵守。违反本规范将导致策略无法加载、静默跳过或实盘行为异常。
> 
> **核心原则**：所有接口必须以 `strategies/base.py` 和 `engine_standalone/main.py` 的实际调用为准，**禁止主观臆造**。

---

## 一、策略类接口契约（强制）

### 1.1 继承关系

```python
from strategies.base import BaseStrategy

class YourStrategyName(BaseStrategy):
    """你的策略类"""
    pass
```

**强制要求**：
- ✅ 必须继承 `BaseStrategy`
- ✅ 类名必须与文件名一致（不含 `.py`）
- ✅ `name` 属性必须在策略池中唯一（scanner 按文件名排序，**先出现者胜**）

---

### 1.2 必填类属性

```python
class YourStrategyName(BaseStrategy):
    # ── 身份标识（必填）──
    name = "your_strategy_name"              # 策略名，必须与 runtime_config.json 的池条目 key 一致
    default_timeframe = "M30"                # 默认周期，必须与池配置 timeframe 一致
    legacy_magics = []                       # 旧版 magic 列表（可选），用于兼容历史持仓
    
    # ── 版本纪律（必填）──
    STRATEGY_VERSION = "v1"                  # 版本号，每次修改 +1（例外：仅观测增强见 STRATEGY_VERSIONING.md）
    STRATEGY_MAGIC = 123456                  # 6 位 magic，与池配置一致
    STRATEGY_LEGACY_MAGICS = []              # 同 legacy_magics，重复声明用于回测脚本
    STRATEGY_CHANGELOG = [                   # 变更日志，每次修改追加
        {"version": "v1", "magic": 123456, "date": "2026-10-18",
         "desc": "初始版本"},
    ]
    
    # ── 引擎侧出场机制开关（必填）──
    # 若策略自带出场（check_ema20_exit），必须关闭引擎默认机制，防重复出场
    breakeven_enabled = False
    profit_drawdown_enabled = False
    trailing_stop_enabled = False
```

**强制要求**：
- ✅ `name` 必须是小写英文 + 下划线，禁止中文/空格/特殊字符
- ✅ `STRATEGY_MAGIC` 必须是 6 位整数，与 `dashboard/runtime_config.json` 的池条目 `magic` 字段一致
- ✅ `STRATEGY_CHANGELOG` 必须包含当前版本的完整描述，修改策略逻辑必须升 version
- ✅ **文件名 = `{YYYYMMDD}_{name}_v{版本号}.py`，且"版本号"必须等于模块级 `STRATEGY_VERSION`**
  （2026-10-29 起由校验器 **E10** 强制；改版本号必须同步改文件名，不能只改常量）。
  版本含小数点时文件名用**下划线**（`v2.2` → `_v2_2`）——scanner 用
  `importlib.import_module("strategies.<文件名>")` 加载，文件名里的点会被当成子模块，导入会失败。

---

---

## 1.2.1 保护层与分批止盈（强制，2026-10-28 起）

**分批止盈是所有策略的硬性标配，不允许例外。** 由引擎 `engine_standalone/protection.py` 统一执行，
策略无需（也不应）靠"不声明参数"来退出：

| 项 | 规则 |
|---|---|
| 接管范围 | 所有策略默认接管（`PROTECTION_TICK = False` 仅保留为应急开关，禁止常规使用） |
| 参数优先级 | 策略类常量 > 策略实例属性 > 运行时全局默认 |
| 全局默认 | 分批 2.0×ATR / 50%；保本 1.0×ATR；分批后 trail 1.5×ATR；未分批 trail 2.5×ATR |
| 分批门槛 | **强制 ≥0.02 手**（引擎 `max(2.0, 声明值)`）；0.01 手无法拆分 → 不分批，由保本 + trail 管理（预期行为，不是缺陷） |
| 可覆盖的类常量 | `PARTIAL_TP_ATR` / `PARTIAL_TP_FRAC` / `PARTIAL_TRAIL_ATR` / `TRAIL_ATR` / `PARTIAL_TP_MIN_LOTS` / `PROTECTION_BE_TRIGGER_ATR` / `PROTECTION_TRAIL_ATR` |
| 单项关闭 | 声明 `PROTECTION_BE_TRIGGER_ATR` / `PROTECTION_TRAIL_ATR` 时以它为准，**`0.0` = 关闭该项**（未声明则用全局默认）。关闭须有回测证据并在策略文档写明；分批不可关闭 |
| ATR 口径 | 入场时**冻结**（取 `entry_context.entry.indicators.atr` → 策略 `partial_atr` → 实时值兜底），不随行情膨胀 |

**两层级分工**（不要在策略里重复实现）：

- **保护层（引擎，逐 tick）**：分批止盈、保本（服务器 SL 移到入场价）、移动止损 —— 纯价格位移，不等 K 线闭合。
- **信号层（策略，按收盘）**：趋势反转、BB 硬止损、Stoch 死叉止盈等形态判定。

接管期间引擎**不再调用**策略的 `check_partial_exit`（防同一张票分批两次）；策略仍需实现它以支持关闭保护层的场景。

### 1.2.2 入场节拍（强制）

- ✅ 信号必须基于**已闭合 K 线**（`candles[-2]`），不得用未完成 K 线判方向。
- ✅ **同策略同方向在同一根已闭合 K 线上只允许开一次**（引擎 `_entry_allowed_on_bar` 强制；下一根放行）。
  背景：2026-10-28 出现 3 张重复票合计 -68.72（占当天亏损 29%）。
- ✅ 出场**不受闭合限制**：价格到了即执行（保护层逐 tick）。
- ✅ **换 magic 只在"改名 / 新策略"时发生**：`name` 变化或新增策略 → 分配新 magic，旧号加入
  `STRATEGY_LEGACY_MAGICS`（继续管理历史持仓），并同步池条目 `magic`；新号须在"全仓已用 magic"内唯一。
- ✅ **仅升版本不换 magic**：参数/逻辑调整、引擎侧保护参数统一 → 保持 magic 不变，只更新
  `STRATEGY_VERSION` 与 `STRATEGY_CHANGELOG`（并同步文件名版本，见 E10）。

---

### 1.3 必填实例方法（按调用顺序）

#### ① `__init__(self, bridge, magic, timeframe)`

```python
def __init__(self, bridge: MT4BridgeBase, magic: int = 0, timeframe: str = ""):
    super().__init__(bridge, magic, timeframe)
    # 初始化你的状态变量
    self._exit_state: dict = {}
    # 若需持久化，初始化 threading.Lock
    self._state_lock = threading.Lock()
    # 加载持久化状态（若有）
    self._load_state()
```

**强制要求**：
- ✅ 必须调用 `super().__init__(bridge, magic, timeframe)`
- ✅ 禁止覆盖 `self.bridge` / `self.symbol` / `self.magic` / `self.timeframe` / `self.candles`
- ✅ 若需出场状态持久化，必须用 `threading.Lock` 保护并发

---

#### ② `generate_signal(self) -> Optional[tuple]`

**引擎调用**：`strategies/base.py:476`（`on_tick` 内部调用）

```python
def generate_signal(self) -> Optional[tuple]:
    """生成交易信号（基于已闭合 bar1，禁止用 forming bar0）。
    
    return: 6-tuple
        (signal, score_long, score_short, factors_long, factors_short, indicator_values)
        - signal: OrderType.BUY | OrderType.SELL | None
        - score_long: int (0~1 或多头打分)
        - score_short: int (0~1 或空头打分)
        - factors_long: list[str] (多头因子标签，如 ["TREND-LONG", "ADX-GATE"])
        - factors_short: list[str] (空头因子标签)
        - indicator_values: dict (可 JSON 序列化，用于回测归因/数据库记录)
    
    数据读取：
        - 当前价：self.candles[-2].close（已闭合 bar1）
        - 指标单值：self.get_indicator("adx")（bar1 值）
        - 指标历史：self.get_indicator_series("adx", 14)（最近 14 根已闭合 bar，旧→新）
    """
    if len(self.candles) < 30:  # 至少 30 根 bar 才判定
        return None
    
    # 逐 bar 去重（防同一根 bar 重复开仓）
    bar_ts = self.candles[-2].time if len(self.candles) >= 2 else None
    if bar_ts is not None and getattr(self, '_last_signal_bar_ts', None) == bar_ts:
        return None
    
    # 读取指标（必须基于 bar1 = candles[-2]）
    adx = self.get_indicator("adx")
    atr = self.get_indicator("atr")
    if adx is None or atr is None or atr <= 0:
        return None
    
    # 你的入场逻辑...
    if 你的入场条件:
        # 记录本 bar 已发信号
        self._last_signal_bar_ts = bar_ts
        return (OrderType.BUY, 1, 0, ["YOUR-TAG"], [], {"adx": adx, "atr": atr})
    
    return None
```

**强制要求**：
- ✅ 返回值必须是 **6-tuple**，缺一不可
- ✅ 必须用 `self.candles[-2]`（已闭合 bar1），**禁止用 `candles[-1]`（forming bar0）**
- ✅ 必须用 `self.get_indicator(name)` 读指标，**禁止自己算**（除非策略特殊需求）
- ✅ 必须实现逐 bar 去重（`_last_signal_bar_ts` 守卫），防同一根 bar 重复开仓
- ✅ `signal` 必须是 `OrderType.BUY` 或 `OrderType.SELL`，**禁止用 `OrderType.CLOSE`（不存在）**

---

#### ③ `get_dynamic_sl_tp(self, direction, entry_price, atr_val=None, position_type="entry") -> tuple[float, float]`

**引擎调用**：`engine_standalone/main.py:2581/2633`（开仓时挂死 SL/TP）

```python
def get_dynamic_sl_tp(self, direction, entry_price: float, atr_val: float = None,
                      position_type: str = "entry") -> tuple[float, float]:
    """返回 (stop_loss, take_profit) 价格。
    
    参数：
        - direction: OrderType.BUY | OrderType.SELL
        - entry_price: 入场价
        - atr_val: 当前 ATR 值（**引擎不传，必须有默认值**）
        - position_type: "entry" | "partial"（分批止盈后剩余仓位）
    
    return: (sl, tp)
        - 若返回 (None, None)：引擎不挂死 SL/TP，完全交给策略侧出场
        - 若返回具体价格：引擎开仓时立即挂 F053 设置 SL/TP
    """
    if atr_val is None:
        atr_val = self.get_indicator("atr") or 10.0
    if atr_val <= 0:
        atr_val = 10.0
    
    if direction == OrderType.BUY:
        sl = entry_price - 2.0 * atr_val
        tp = 0  # 无止盈
        return sl, tp
    else:
        sl = entry_price + 2.0 * atr_val
        tp = 0
        return sl, tp
```

**强制要求**：
- ✅ `atr_val` 必须有默认值 `None`（**引擎调用不传**），兜底用 `self.get_indicator("atr")`
- ✅ 返回值必须是 `(sl, tp)` 2-tuple，禁止只返回一个值
- ✅ 若策略自带出场（check_ema20_exit），建议返回 `(None, None)`，让硬止损只兜底不干预

---

#### ④ `mark_extreme_entry(self, ticket, entry_signal=None)`

**引擎调用**：`engine_standalone/main.py:943/1739/2190/2667`（成交回调，初始化出场状态）

```python
def mark_extreme_entry(self, ticket: int | str, entry_signal: dict | None = None):
    """成交回调：初始化该 ticket 的出场状态（冻结入场快照）。
    
    参数：
        - ticket: 订单号（int 或 str）
        - entry_signal: 入场信号详情（可选），含 `indicator_values`（冻结 atr0/nsp0 等）
    
    必须做：
        - 初始化 `self._exit_state[str(ticket)]`
        - 若需持久化，立即落盘（原子写 + 节流）
    """
    self._last_exit_detail = None  # 清空上一笔出场归因，防串值
    t = str(ticket)
    if t in self._exit_state:
        return  # 幂等
    
    iv = (entry_signal or {}).get("indicator_values") or {}
    atr0 = iv.get("atr0") or self.get_indicator("atr") or 10.0
    self._exit_state[t] = {
        "peak": None,
        "atr0": float(atr0),
        "entry_bar_ts": self._bar1_ts(),  # 自创辅助方法
        "partial_done": False,
        "saved_at": time.time(),
    }
    self._flush_state(force=True)  # 立即落盘
```

**强制要求**：
- ✅ 必须幂等（同一 ticket 多次调用不覆盖）
- ✅ 必须冻结入场快照（`atr0` / `nsp0` / `entry_bar_ts`），供出场逻辑用
- ✅ 若需持久化，必须立即落盘（防引擎重启丢状态）
- ✅ 必须清空 `_last_exit_detail`（防上一笔出场归因串到本笔）

**签名兼容（重要，引擎 `main.py:1672-1695` `_mark_extreme_entry_compat` 用 inspect 探测）**：
- 引擎按签名自动适配：方法含 `entry_signal` 参数 → `fn(ticket, entry_signal=快照)`；
  否则回退单参 `fn(ticket)`。
- 因此 **`(self, ticket)` 单参**（7 个存量策略的签名）与 **`(self, ticket, entry_signal=None)` 双参**均合法。
- **新策略一律用双参签名**——单参拿不到入场快照，只能从 `_last_signal` 兜底（重启/晚检时可能拿错信号）。

---

#### ⑤ `check_partial_exit(self, position, bid, ask) -> float`

**引擎调用**：`engine_standalone/main.py:2193-2209`（部分出场钩子，实时/纸面通用）

```python
def check_partial_exit(self, position, bid: float, ask: float) -> float:
    """分批出场钩子：返回平仓比例 0~1（0 = 不动作）。
    
    参数：
        - position: 持仓对象（含 ticket / order_type / open_price / volume）
        - bid, ask: 当前买卖价
    
    return: 平仓比例 (0~1)
        - 0.0：不动作
        - 0.5：平 50%
        - 1.0：全平（但常规是用 check_ema20_exit 做全平）
    
    引擎行为：
        - 若返回 0<ratio<1：引擎走 `_execute_partial_close`（F072 纸面 PaperBridge 结算）
        - 部分平仓单独成一条成交记录（ticket 加 "p1" 后缀、exit_reason="partial_tp" 或 "partial_sl"）
        - 剩余仓位继续交给 check_ema20_exit 评估
    """
    t = str(getattr(position, 'ticket', id(position)))
    st = self._exit_state.get(t)
    if st is None or st.get("partial_done"):
        return 0.0
    
    is_buy = getattr(position, 'order_type', 'BUY') in ('OP_BUY', 'BUY')
    if not is_buy:
        return 0.0  # 若只做多
    
    # 你的部分出场逻辑...
    if 你的部分出场条件:
        st["partial_done"] = True
        self._flush_state(force=True)
        return 0.7  # 平 70%
    
    return 0.0
```

**强制要求**：
- ✅ 返回值必须是 `float` (0~1)，禁止返回 `None` / `bool` / `int`
- ✅ 必须用 `str(getattr(position, 'ticket', id(position)))` 取 ticket（兼容实盘/纸面）
- ✅ 必须检查 `partial_done` 守卫（每笔只触发一次）
- ✅ 若触发部分平仓，必须立即落盘状态（防重启后重复触发）

---

#### ⑥ `check_ema20_exit(self, position, bid, ask) -> bool`

**引擎调用**：`engine_standalone/main.py:2211`（全平出场，实时/纸面通用）

```python
def check_ema20_exit(self, position, bid: float, ask: float) -> bool:
    """全平出场：返回 True 触发平仓（引擎走 F072 close_order）。
    
    参数：
        - position: 持仓对象
        - bid, ask: 当前买卖价
    
    return: bool
        - True：触发全平
        - False：继续持仓
    
    出场优先级（建议）：
        ① 分批止盈（check_partial_exit 已平 70%，剩余 30% 交此处）
        ② 趋势反转（EMA 死叉 / BBI 死叉）
        ③ Chandelier 止损（峰值回吐 N×atr0）
        ④ 时间止损（持仓 ≥ N 小时）
    """
    t = str(getattr(position, 'ticket', id(position)))
    st = self._exit_state.get(t)
    if st is None:
        self._init_exit_state(t)  # 惰性兜底
        st = self._exit_state.get(t)
        if st is None:
            return False
    
    is_buy = getattr(position, 'order_type', 'BUY') in ('OP_BUY', 'BUY')
    price = bid if is_buy else ask
    
    # 更新峰值（tick 级）
    if st["peak"] is None:
        st["peak"] = float(getattr(position, 'open_price', price))
    if is_buy:
        st["peak"] = max(st["peak"], price)
    else:
        st["peak"] = min(st["peak"], price)
    
    # ① Chandelier 止损
    atr0 = st["atr0"]
    if is_buy and price <= st["peak"] - 2.2 * atr0:
        self._last_exit_detail = {"exit_type": "chandelier", "side": "LONG", ...}
        self._flush_state(force=True)
        return True
    
    # ② EMA 死叉
    ema20 = self.get_indicator("ema_20")
    ema60 = self.get_indicator("ema_60")
    if is_buy and ema20 is not None and ema60 is not None and ema20 < ema60:
        self._last_exit_detail = {"exit_type": "ema_death_cross", ...}
        self._flush_state(force=True)
        return True
    
    # ③ 时间止损
    entry_bar_ts = st.get("entry_bar_ts")
    cur_bar_ts = self._bar1_ts()
    if entry_bar_ts and cur_bar_ts and (cur_bar_ts - int(entry_bar_ts)) >= 12 * 3600:
        self._last_exit_detail = {"exit_type": "time_stop", ...}
        self._flush_state(force=True)
        return True
    
    self._flush_state()  # 节流落盘
    return False
```

**强制要求**：
- ✅ 返回值必须是 `bool`，禁止返回 `None` / `int`
- ✅ 必须惰性兜底 `_init_exit_state`（防 `mark_extreme_entry` 未被调用时崩溃）
- ✅ 必须更新 `_last_exit_detail`（引擎写入 `trades.exit_detail`，用于出场归因）
- ✅ 必须落盘状态（若需持久化）

---

### 1.4 禁止行为（强制）

| ❌ 禁止 | ✅ 正确 |
|--------|--------|
| `from models.models import Bar` | `from core.bridge import MT4BridgeBase, OrderType, Candle` |
| 自定义 `on_tick(self, bar0, bar1)` | 实现 `generate_signal() -> 6-tuple` |
| `OrderType.CLOSE` | `OrderType.BUY` / `OrderType.SELL` |
| `self.get_positions()` | 引擎不暴露此方法，用 `position` 参数传给你的钩子 |
| `self.data_provider.get_bar_index()` | 无此属性，用 `self._bar1_ts()` 自创辅助 |
| `get_dynamic_sl_tp(direction, entry_price)`（不传 atr_val） | `get_dynamic_sl_tp(direction, entry_price, atr_val=None, ...)` |
| 内存 list 每 tick append 同一 bar 值算斜率 | `get_indicator_series(name, n)`（DB 按 K 线对齐） |
| 用 `candles[-1]`（forming bar0）算指标 | 只用 `candles[-2]`（已闭合 bar1） |

---

## 二、指标读取规范

### 2.1 单值读取（bar1）

```python
adx = self.get_indicator("adx")      # 已闭合 bar1 的 ADX 值
atr = self.get_indicator("atr")      # 已闭合 bar1 的 ATR 值
ema20 = self.get_indicator("ema_20") # DataFactory v13+ 提供
bbi_a = self.get_indicator("bbi_a")  # DataFactory v15+ 提供
```

**强制要求**：
- ✅ 必须判 `None` 和 `<=0`（指标缺失/预热不足时 fail-safe）
- ✅ 禁止用 `candles[-1]` 自己算指标（重绘风险）

---

### 2.2 历史序列读取（用于斜率/分位/背离）

```python
# 读取最近 14 根已闭合 bar 的 ADX（旧→新，末项=bar1）
adx_series = self.get_indicator_series("adx", 14)
if len(adx_series) < 14:
    return None  # DB 历史不足，预热中

# 算斜率：(最新 - 次新) / 2（与原回测一致）
adx_slope = (adx_series[-1] - adx_series[-2]) / 2.0

# 算 30 分位（ATR 门禁）
atr_series = self.get_indicator_series("atr", 200)
if len(atr_series) >= 50:
    atr_p30 = self._percentile(atr_series, 0.3)  # 自创辅助方法
    if atr < atr_p30:
        return None  # ATR 低于 30 分位，不入场
```

**强制要求**：
- ✅ 必须用 `get_indicator_series(name, n)`，**禁止**用内存 list 每 tick append
- ✅ 必须检查序列长度（新键如 `bbi_a/bbi_b` 在 `indicator_snapshots` 无历史，需预热 2 根才够算斜率）
- ✅ 分位数计算必须用线性插值（不依赖 numpy），防环境缺失

---

## 三、出场状态持久化规范（2026-10-13 后强制）

### 3.1 为什么需要持久化？

引擎重启（计划任务/手动/崩溃）会导致内存 `_exit_state` 清空，chandelier 峰值被重置回入场价，止损阈值抬高 3~5 倍，亏损放大。

**实证**：2026-10-13 晨 5 空单 peak=4150.58 被重置 → chandelier 阈值抬高 ~9$ → 亏损放大 ~3 倍（-40~-46/笔，本应 ~-16/笔）。

---

### 3.2 标准实现模式（对齐 v2/v5.1）

```python
import json, os, threading, time

class YourStrategyName(BaseStrategy):
    STATE_DIR = os.path.join("data", "strategy_state")
    STATE_FLUSH_INTERVAL = 15.0  # 节流：15s 内最多落盘一次
    STATE_MAX_AGE = 48 * 3600    # TTL 48h，超期自动清理
    STATE_MAX_TICKETS = 50       # 最多保留 50 个 ticket（防文件膨胀）
    
    def __init__(self, bridge, magic, timeframe):
        super().__init__(bridge, magic, timeframe)
        self._exit_state: dict = {}
        self._state_lock = threading.Lock()
        self._last_flush_ts = 0.0
        self._load_state()  # 重启恢复
    
    def _state_path(self) -> str:
        return os.path.join(self.STATE_DIR, f"{self.name}_exit_state.json")
    
    def _load_state(self):
        """重启恢复出场状态（48h TTL）"""
        path = self._state_path()
        if not os.path.exists(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            tickets = data.get("tickets") or {}
            now = time.time()
            restored = {}
            for t, st in tickets.items():
                if now - float(st.get("saved_at", 0)) < self.STATE_MAX_AGE:
                    restored[t] = st
            if restored:
                self._exit_state = restored
                logger.info(f"[{self.name}] 恢复出场状态 {len(restored)} 个 ticket")
        except Exception as e:
            logger.warning(f"[{self.name}] 加载出场状态失败：{e}")
    
    def _flush_state(self, force: bool = False):
        """节流落盘（原子写：.tmp + os.replace）"""
        now = time.time()
        with self._state_lock:
            if not force and (now - self._last_flush_ts) < self.STATE_FLUSH_INTERVAL:
                return
            self._last_flush_ts = now
            # 清理过期 + 限制数量
            cleaned = {t: st for t, st in self._exit_state.items()
                       if now - float(st.get("saved_at", 0)) < self.STATE_MAX_AGE}
            if len(cleaned) > self.STATE_MAX_TICKETS:
                sorted_t = sorted(cleaned.keys(), key=lambda t: cleaned[t].get("saved_at", 0))
                cleaned = {t: cleaned[t] for t in sorted_t[-self.STATE_MAX_TICKETS:]}
            self._exit_state = cleaned
            # 原子写
            path = self._state_path()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"tickets": self._exit_state, "updated_at": time.time()}, f)
            os.replace(tmp, path)
```

**强制要求**：
- ✅ 必须用 `threading.Lock` 保护并发（`_flush_state` 可能在 `mark_extreme_entry` / `check_partial_exit` / `check_ema20_exit` 中被多线程调用）
- ✅ 必须原子写（`.tmp` + `os.replace`），防写入中断导致文件损坏
- ✅ 必须节流（15s 内最多一次），防频繁 IO 拖慢主循环
- ✅ 必须 TTL 清理（48h），防文件无限膨胀
- ✅ 必须限制 ticket 数量（50 个上限），防内存泄漏

---

## 四、策略文档规范

### 4.1 文档位置（强制）

```
strategies/docs/strategies/{YYYYMMDD}_{策略名}_v{版本号}_cn.md
strategies/docs/strategies/{YYYYMMDD}_{策略名}_v{版本号}_en.md
```

**强制要求**：
- ✅ 必须同时提供中英文版本，**不得混用**
- ✅ 文件名必须与 `.py` 文件同名（日期 + 名字 + 版本号）
- ✅ 文档内容必须包含：入场因子表、出场逻辑表、参数说明、回测结果
- ✅ 换版时 frontmatter 的 `name` 沿用策略池稳定标识（不随版本变），
  且文件名日期前缀 `YYYYMMDD` 与版本号必须递增。
  `dashboard/backend/strategy_logics.py` **v4 起**在 `name` 相同的多份文档中
  按「日期 → 版本号数值」取**最新**一份喂给策略中心；若新文档换了 `name`、
  或日期/版本号没递增，面板会继续停在旧版逻辑（2026-11-10 v4 修复的实际故障）。

---

### 4.2 frontmatter 格式（v5 起强制，2026-11-18）

```markdown
---
name: ema_regime_m30_v5_1
magic: 661705
version: v5.1
display: EMA Regime M30 v5.1
desc: EMA20/60 双层共振 + BBI 双层确认，网格优化版（近 3 年夏普 2.86）
desc_en: EMA20/60 dual-layer resonance + BBI confirmation, grid-optimized (3Y Sharpe 2.86)
category: 趋势    # 策略分类：见下方「策略分类定义」
comfort_zone_cn: ADX 25-40；MSK 08:00-23:00；非极端震荡市   # 舒适区间（中文）
comfort_zone_en: ADX 25-40; MSK 08:00-23:00; non-extreme ranging regimes  # 舒适区间（英文）
---
```

#### 策略分类定义（`category`，必填）

| 分类 | 含义 | 典型特征 | 代表策略 |
|------|------|---------|---------|
| **趋势** | 顺势跟踪，依赖方向持续性 | ADX 门槛、EMA 排列、DI 方向同步；在趋势形成或延续期盈利，震荡市亏损 | m15_followave、m30_followave_st3_obs_v1、deeprunner |
| **趋势（弱趋势起步型）** | 顺势跟踪的细分：仅在趋势刚启动阶段有效 | ADX 弱区（15-25）、DI差小（≤10），趋势已运行后（DI差大）反而亏钱 | new_follow_wave_m15/m30 |
| **价值回归** | 均值回归，价格偏离轨道后反向操作 | BB 触轨、Stoch 超买超卖、背离/插针确认；高波动区有效，趋势市亏钱 | fish_eaten_v5 |
| **震荡** | 纯震荡策略，剔除所有趋势信号 | BB 带宽收缩、三条件趋势排除、逆向强平；趋势市会被连续止损 | bb_osc_m30/h1 |

> 📌 `type` 字段为旧版遗留（部分文档仍用），新文档统一使用 `category`。面板渲染以 `category` 为准。

#### 舒适区间定义（`comfort_zone_cn` / `comfort_zone_en`，必填）

每个策略的「舒适区间」描述在何种市场条件下该策略有效，包含以下维度（按需选取）：

- **ADX 区间**：`ADX 25-40`、`ADX ≥25`、`ADX [15,45]` 等
- **时段窗口**：如 `MSK 08:00-23:00`（欧美流动性窗口）、`MSK 00-07`（亚盘禁入）
- **波动率状态**：如 `低波动 + BB 缩窄`、`ATR 分位 <0.90`
- **特殊条件**：如 `DI差 ≤10`、`H4 大势锚同向`

**禁止空白**。即使某策略尚未积累足够数据（如 nfw_m30 当前仅 7 笔），也须写明逻辑预期和等待验证的状态。

---

### 4.3 必备章节

```markdown
## 策略逻辑

### 入场条件（多头）
| 因子 | 阈值 | 说明 |
|------|------|------|
| ADX 门禁 | ≥15 | 趋势强度门槛 |
| ATR 分位 | ≥30% | 波动率门槛（最近 200 根） |
| EMA 双层 | nsp>0, dnsp≥0.02 | 方向 + 斜率差 |
| 回踩范围 | -0.3~+0.5×ATR | 价格在 ema20 附近 |
| BBI 双层 | nsp_bbi>0, dnsp_bbi≥0.01 | 第二层确认 |

### 出场逻辑
| 类型 | 条件 | 平仓比例 |
|------|------|----------|
| 分批止盈 | BBI 死叉持续 3 根 bar | 70% |
| 趋势反转 | EMA 死叉（ema20<ema60） | 100% |
| Chandelier | 峰值回吐 2.2×atr0 | 100% |
| 时间止损 | 持仓 ≥12h | 100% |

## 参数说明

| 参数 | 默认值 | 说明 |
|------|--------|------|
| ADX_MIN | 15.0 | 趋势强度门槛 |
| CHANDELIER_MULT | 2.2 | Chandelier 回吐倍数 |
| TIME_STOP_HOURS | 12 | 时间止损阈值 |

## 回测结果

### 网格扫描最优组合（#6/36）
- 周期：M30
- 回测区间：2023-10-17 ~ 2026-10-17（近 3 年）
- 笔数：32
- 胜率：40.6%
- 净利润：+$185.77
- PF：1.82
- 夏普：2.86
- Calmar：1.09
- 去 Top5：-$151.97

### 全样本（20 年）
- 笔数：4834
- 净利润：+$2791
- 夏普：0.91
- 最大回撤：-$306
```

---

## 五、Git 提交规范

### 5.1 主仓（xauusd）提交内容

```bash
# 框架层改动
services/data_factory.py          # v15: bbi_a/bbi_b
dashboard/runtime_config.json     # 策略池配置
strategies/20261016_ema_regime_m30_v5_1.py  # 策略文件
strategies/docs/strategies/...    # 策略文档
```

**提交信息**：
```
feat(strategy): ema_regime_m30_v5_1 上线（网格优化 + 接口修复）

- 策略逻辑：ADX≥15 + ATR≥30 分位 + EMA/BBI 双层共振，BBI 死叉 3 根平 70%
- 工程修复：对齐真实引擎契约（generate_signal 6-tuple + check_* 钩子）
- 修复斜率失真：改用 get_indicator_series（DB 按 K 线对齐）
- 出场状态持久化：data/strategy_state/（原子写 + 15s 节流 + 48h TTL）
- 回测结果：近 3 年 32 笔/40.6% 胜率/夏普 2.86

BREAKING CHANGE: 需整进程重启引擎（scanner 缓存绑定文件名）
Magic: 661705
Pool: paper_trading.pool = ["ema_regime_m30_v5_1"]
```

---

### 5.2 策略仓（shenji-strategies）提交内容

```bash
# 只提交策略相关文件
20261016_ema_regime_m30_v5_1.py
docs/strategies/20261016_ema_regime_m30_v5_1_{cn,en}.md
```

**提交信息**：
```
feat: ema_regime_m30_v5_1（网格优化 + 接口修复）

同主仓提交信息，省略框架层描述
```

---

## 六、上线 CheckList

上线前必须逐项检查，缺一不可：

- [ ] **接口契约**：已实现 `generate_signal`（6-tuple）+ `get_dynamic_sl_tp`（atr_val=None）+ `mark_extreme_entry` + `check_partial_exit` + `check_ema20_exit`
- [ ] **无臆造接口**：无 `from models.models import Bar` / `OrderType.CLOSE` / `self.get_positions()` / `self.data_provider.*`
- [ ] **指标读取**：只用 `get_indicator` + `get_indicator_series`，无内存 list 每 tick append
- [ ] **逐 bar 去重**：`_last_signal_bar_ts` 守卫已实现
- [ ] **出场状态持久化**：`data/strategy_state/` 已实现（原子写 + 节流 + TTL）
- [ ] **文档齐全**：`_cn.md` + `_en.md` 已放入 `strategies/docs/strategies/`
- [ ] **Magic 一致**：`STRATEGY_MAGIC` = `runtime_config.json` 池条目 `magic`
- [ ] **池配置**：`paper_trading.pool` 已加入策略名
- [ ] **编译检查**：`python -m py_compile strategies/你的策略.py` 通过
- [ ] **Import 检查**：`python -c "import importlib; m=importlib.import_module('strategies.你的文件'); print('OK')"` 通过
- [ ] **整进程重启**：杀进程 → `C:\Python314\python.exe dashboard/backend/main.py`
- [ ] **API 验证**：`GET /api/engine/strategies` 返回策略在 running 列表，无 `Unknown strategy` 警告
- [ ] **Git 提交**：主仓 + 策略仓已提交，提交信息含 Magic/Pool/BREAKING CHANGE

---

## 七、契约校验工具（开发阶段必跑，上线前清零 ERROR）

**工具**：`python tools/validate_strategy_contract.py [文件路径] [--smoke] [--self-test]`

**用法**：
```bash
# 全量扫描 strategies/（backup/drafts/docs/templates 自动排除）
python tools/validate_strategy_contract.py

# 单文件校验 + 真实 import 冒烟（与 scanner 同路径验证能 import + 能实例化）
python tools/validate_strategy_contract.py strategies/20261016_xxx_v1.py --smoke

# 工具自检（防检查项失效：坏样例必须命中 E1/E2/E6，好样例不得误报）
python tools/validate_strategy_contract.py --self-test
```

**判定**：
- `[ERROR]` 必然导致「无法加载 / 接口不被引擎调用 / 运行时崩溃」，上线前必须清零
- `[WARN]` 可能异常或为存量遗留，需人工确认
- 退出码：0 = 全过（或仅 WARN）；1 = 存在 ERROR；2 = 工具自身错误

**检查项清单**（每条都有 `engine_standalone/main.py` 或 `strategies/base.py` 的代码依据）：

| 代码 | 级别 | 检查内容 | 事故根因 |
|------|------|---------|---------|
| E0 | ERROR | 语法错误（py_compile 必挂） | — |
| E1 | ERROR | 禁止 `from models.models import Bar` / `models.*` | v5.1 事故根因①：模块不存在 |
| E2 | ERROR | `OrderType` 非法成员（只允许 BUY/SELL） | v5.1 事故根因③：无 CLOSE 成员 |
| E3 | ERROR | 命名符合策略格式却无 BaseStrategy 类 | 策略永不加载 |
| E4 | ERROR | 缺少 `from strategies.base import BaseStrategy` | 基类契约唯一入口 |
| E5 | ERROR | 自定义 __init__ 未调用 super().__init__ | base 初始化缺失 → AttributeError |
| E6 | ERROR | 自定义 on_tick 带参（应为无参） | v5.1 事故根因②：引擎无参调用 |
| E7 | ERROR | 缺少 generate_signal(self) 实现 | base 抽象方法，未实现=类不可实例化 |
| E8 | ERROR | 出场钩子参数数不足（check_ema20_exit/check_partial_exit/mark_extreme_entry） | 引擎 getattr 命中即调用，签名错=运行时异常 |
| E9 | ERROR | STRATEGY_MAGIC 非 6 位整数 / 未填（=0） | 池条目对齐校验无法进行 |
| W1 | WARN | 缺少 STRATEGY_VERSION / STRATEGY_CHANGELOG | 版本纪律 |
| W2 | WARN | 未定义 get_dynamic_sl_tp（可接受） | 引擎不挂服务器侧 SL/TP |
| W3 | WARN | 类属性 name 不符合小写下划线命名 | 池条目 key 对齐 |
| W4 | WARN | super().__init__() 未传 bridge | base 初始化缺失 |
| W5 | WARN | 覆盖 on_tick()（须完整复刻三步） | 数据不刷新/信号不记录 |
| W6 | WARN | 文件名不符合 YYYYMMDD_name_vN.py | 命名规范 |
| W7 | WARN | 文件名 stem 与类 name 不一致 | scanner 排序冲突排查 |
| W8 | WARN | 无 BaseStrategy 类但非策略格式（helper 模块正常） | scanner 静默跳过 |
| W9 | WARN | 有 `generate_signal` 却从不自报结构化 gates | 决策详情面板入场段只能显示「未记录」（2026-10-30 起，见 §十） |

**上线 CheckList（规范 §八 之外，校验工具配套）**：
- [ ] `python tools/validate_strategy_contract.py 策略文件.py --smoke` → `[PASS]` + `[SMOKE] import+实例化 OK`
- [ ] 全量扫描 `python tools/validate_strategy_contract.py` → **ERROR 0**
- [ ] `--self-test` → `SELF-TEST PASS`（防检查项失效）

---

## 八、参考实现

- ✅ **趋势追踪类**：`strategies/20260927_m30_followave_v2.py`（分批止盈 + 状态持久化）
- ✅ **Regime 类**：`strategies/20261016_ema_regime_m30_v5_1.py`（接口修复版，网格优化）
- ✅ **模板文件**：`strategies/templates/strategy_template.py`（空白模板，直接填空）

---

## 九、常见问题

### Q1: 策略不加载，日志报 `No module named 'xxx'`

**根因**：import 了不存在的模块（如 `from models.models import Bar`）。

**解决**：scanner 会捕获 import 异常并静默跳过（`logger.warning(f"[Scan] load strategies.xxx failed: {e}")`）。检查 `tmp/launcher.log`，删除臆造 import。

---

### Q2: 策略已注册但永不入场

**根因 1**：斜率用内存 list 每 tick append 同一 bar 值 → 斜率恒 0。

**解决**：改用 `get_indicator_series(name, n)`（DB 按 K 线对齐）。

**根因 2**：用 `candles[-1]`（forming bar0）算指标 → 重绘/未来函数。

**解决**：只用 `candles[-2]`（已闭合 bar1）。

---

### Q3: 前端报「已在系统」，但策略不在 running 列表

**根因**：策略 import 失败从未注册，但 `runtime_config.json` 池配置已引用它。

**解决**：先修复 import 错误 → 整进程重启 → 确认 `GET /api/engine/strategies` 返回策略在 running 列表。

---

### Q4: 引擎重启后 chandelier 止损阈值抬高，亏损放大

**根因**：`_exit_state` 只存内存，重启后 peak 被重置回入场价。

**解决**：立即实现出场状态持久化（见 §三），`data/strategy_state/` 必须落盘。

---

## 十、门禁自报（gates）—— 决策详情面板的数据来源

成交页「决策详情」的入场段只渲染策略自己吐出的结构化门禁；字符串因子只能显示标签，
数值位必然是「未记录」。样板见 `zs_breakout`（`20261024_zs_breakout_v2_2.py`），
`m15_followave` / `m30_followave` 已改造。

写法：`generate_signal()` 返回 **8 元组**，第 7 项（confidence）没有就填 `None`，第 8 项是
`{"long": [self.gate(...), ...], "short": [...]}`。

```python
return (OrderType.BUY, 1, 0, ["FOLLOWAVE-LONG"], [], indicators, None, {
    "long": [
        self.gate("adx", "ADX 趋势强度", value=round(adx, 1), threshold=self.ADX_MIN,
                  desc="低于门槛不入场", pass_=adx >= self.ADX_MIN),
    ],
    "short": [],
})
```

约定：
- **第 7 项必须占位**（`base.on_tick` 用 `len(result) > 7` 才写 gates，少一位会把 gates 当成
  confidence 丢掉；`len(result) > 6` 那一项才是 confidence）。
- `self.gate(key, label, value=None, threshold=None, pass_=True, desc="", **extra)`
  （`strategies/base.py:495`，staticmethod）：`extra` 原样并入门禁项（如 `enabled=`）。
- 门禁条数建议 4 条（面板渲染上限 6，多余收进「其余门禁」）。
- `value` / `threshold` 给**真数值**，价格 `round(x, 2)`；确实没记录就给 `None`，**不要用 0 顶替**。
- `desc` 写人话（面板的中文成句直接引用）。
- 契约校验 **W9** 会对「有 `generate_signal` 却完全不自报」的策略发 WARN（**不阻断提交**，
  规则见 `tools/validate_strategy_contract.py::_check_gates_self_report`）。

---

## 十一、版本历史

| 版本 | 日期 | 变更 |
|------|------|------|
| v1 | 2026-10-18 | 初始版本，基于 v5.1 接口修复事故反向推导 |
| v1.1 | 2026-10-30 | 新增 §十「门禁自报（gates）」；契约校验增 W9 软告警 |

---

**最后强调**：本规范是**强制性要求**，不是建议。违反本规范导致策略无法加载/静默跳过/实盘异常，责任自负。