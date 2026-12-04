"""公式策略安全求值器（自研，非 AlphaMaster StackVM 源码，遵守 AGPL 红线）。

供回测中心「公式策略」与一键生成的策略文件共用。
表达式支持：
  变量 : close open high low volume
  函数 : sma(x,p) ema(x,p) rsi(x,p)
         macd(x[,f,s,g]) macd_sig(x) bb_up(x[,p]) bb_dn(x[,p]) bb_mid(x[,p])
         cross_up(a,b) cross_dn(a,b) abs(x) sqrt(x) log(x) sign(x) max(a,b) min(a,b)
  运算 : + - * / ** %  比较(> < >= <= == !=)  逻辑(and/or 或 & |)
输出数值序列，sign>0 多 / <0 空 / 0 中性（仅在非 0 时翻转，中性沿用前仓）。
"""
import ast
import numpy as np
import talib


def _call(name: str, args: list):
    if name == "sma":
        return np.nan_to_num(talib.SMA(args[0], timeperiod=int(args[1])), nan=0.0)
    if name == "ema":
        return np.nan_to_num(talib.EMA(args[0], timeperiod=int(args[1])), nan=0.0)
    if name == "rsi":
        return np.nan_to_num(talib.RSI(args[0], timeperiod=int(args[1])), nan=50.0)
    if name == "macd":
        m, s, _ = talib.MACD(args[0],
                             fastperiod=int(args[1]) if len(args) > 1 else 12,
                             slowperiod=int(args[2]) if len(args) > 2 else 26,
                             signalperiod=int(args[3]) if len(args) > 3 else 9)
        return np.nan_to_num(m, nan=0.0)
    if name == "macd_sig":
        _, s, _ = talib.MACD(args[0])
        return np.nan_to_num(s, nan=0.0)
    if name == "bb_up":
        up, _, _ = talib.BBANDS(args[0], timeperiod=int(args[1]) if len(args) > 1 else 20)
        return np.nan_to_num(up, nan=0.0)
    if name == "bb_dn":
        _, _, dn = talib.BBANDS(args[0], timeperiod=int(args[1]) if len(args) > 1 else 20)
        return np.nan_to_num(dn, nan=0.0)
    if name == "bb_mid":
        _, mid, _ = talib.BBANDS(args[0], timeperiod=int(args[1]) if len(args) > 1 else 20)
        return np.nan_to_num(mid, nan=0.0)
    if name == "cross_up":
        a, b = args[0], args[1]
        return ((a > b) & (np.roll(a, 1) <= np.roll(b, 1))).astype(float)
    if name == "cross_dn":
        a, b = args[0], args[1]
        return ((a < b) & (np.roll(a, 1) >= np.roll(b, 1))).astype(float)
    if name == "abs":
        return np.abs(args[0])
    if name == "sqrt":
        return np.sqrt(np.abs(args[0]))
    if name == "log":
        return np.log(np.abs(args[0]) + 1e-9)
    if name == "sign":
        return np.sign(args[0])
    if name == "max":
        return np.maximum(args[0], args[1]) if len(args) > 1 else np.max(args[0])
    if name == "min":
        return np.minimum(args[0], args[1]) if len(args) > 1 else np.min(args[0])
    raise ValueError(f"未知函数 {name}")


_ALLOWED = {"sma", "ema", "rsi", "macd", "macd_sig", "bb_up", "bb_dn", "bb_mid",
            "cross_up", "cross_dn", "abs", "sqrt", "log", "sign", "max", "min"}


def _ev(node, ctx):
    if isinstance(node, ast.Expression):
        return _ev(node.body, ctx)
    if isinstance(node, ast.BinOp):
        l = _ev(node.left, ctx); r = _ev(node.right, ctx)
        op = node.op
        if isinstance(op, ast.Add): return l + r
        if isinstance(op, ast.Sub): return l - r
        if isinstance(op, ast.Mult): return l * r
        if isinstance(op, ast.Div): return l / r
        if isinstance(op, ast.Pow): return l ** r
        if isinstance(op, ast.Mod): return l % r
        if isinstance(op, ast.BitAnd): return l & r
        if isinstance(op, ast.BitOr): return l | r
        raise ValueError("不支持的运算符")
    if isinstance(node, ast.UnaryOp):
        v = _ev(node.operand, ctx)
        if isinstance(node.op, ast.USub): return -v
        if isinstance(node.op, ast.UAdd): return +v
        raise ValueError("不支持的一元运算")
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            out = _ev(node.values[0]).astype(bool)
            for x in node.values[1:]: out &= _ev(x).astype(bool)
            return out.astype(float)
        out = _ev(node.values[0]).astype(bool)
        for x in node.values[1:]: out |= _ev(x).astype(bool)
        return out.astype(float)
    if isinstance(node, ast.Compare):
        l = _ev(node.left, ctx)
        n = len(l) if hasattr(l, "__len__") else 1
        out = np.ones(n, dtype=bool)
        for op, comp in zip(node.ops, node.comparators):
            r = _ev(comp, ctx)
            if isinstance(op, ast.Gt): out &= (l > r)
            elif isinstance(op, ast.Lt): out &= (l < r)
            elif isinstance(op, ast.GtE): out &= (l >= r)
            elif isinstance(op, ast.LtE): out &= (l <= r)
            elif isinstance(op, ast.Eq): out &= (l == r)
            elif isinstance(op, ast.NotEq): out &= (l != r)
            else: raise ValueError("不支持的比较")
        return out.astype(float)
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _ALLOWED:
            raise ValueError("禁止调用或未知函数")
        return _call(node.func.id, [_ev(a, ctx) for a in node.args])
    if isinstance(node, ast.Name):
        if node.id in ctx: return ctx[node.id]
        raise ValueError(f"未知变量 {node.id}")
    if isinstance(node, ast.Constant):
        return float(node.value) if isinstance(node.value, (int, float)) else node.value
    raise ValueError(f"不支持的语法: {type(node).__name__}")


def eval_formula(expr: str, close, open_=None, high=None, low=None, volume=None) -> np.ndarray:
    n = len(close)
    open_ = open_ if open_ is not None else close
    high = high if high is not None else close
    low = low if low is not None else close
    volume = volume if volume is not None else np.ones(n)
    ctx = {
        "close": np.asarray(close, float),
        "open": np.asarray(open_, float),
        "high": np.asarray(high, float),
        "low": np.asarray(low, float),
        "volume": np.asarray(volume, float),
    }
    tree = ast.parse(expr, mode="eval")
    return np.asarray(_ev(tree, ctx), dtype=float)


def formula_to_signals(expr: str, close, open_=None, high=None, low=None, volume=None) -> list[int]:
    """公式 → signals（1/-1/0）。sign>0 多、<0 空、0 沿用前仓。"""
    val = eval_formula(expr, close, open_, high, low, volume)
    n = len(val)
    sig = np.zeros(n, dtype=int)
    prev = 0
    for i in range(n):
        v = float(val[i])
        s = 1 if v > 0 else (-1 if v < 0 else 0)
        if s != 0:
            sig[i] = s
            prev = s
        else:
            sig[i] = prev
    return sig.tolist()
