"""两阶段流水线：S1 诊断 → precheck 短路 → S2 决策。"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, Optional, Tuple, Union, List

from copilot.frame_builder import build_frame, Frame, InsufficientData
from copilot.features import build_features
from copilot.validator import validate_json
from copilot.retry_policy import should_retry
from copilot.prompt_assembler import assemble_prompt
from copilot.llm_client import StreamClient, AIReply
from copilot.state import state_set
from copilot.records import record_write

logger = logging.getLogger("copilot.orchestrator")
MIN_BARS = 20


def run_analysis(frame_or_tf, previous_record=None):
    """运行完整两阶段分析，返回结果 dict。"""
    if isinstance(frame_or_tf, str):
        tf = str(frame_or_tf)[:64]
        try:
            frame = build_frame(tf=tf, count=100)
        except Exception as e:
            return _err("insufficient_data", str(e))
    elif isinstance(frame_or_tf, Frame):
        frame = frame_or_tf
    else:
        return _err("invalid_input", "frame_or_tf 必须是 Frame 或 tf 字符串")

    events = []
    _broadcast("stage_started", {"stage": "one", "detail": "程序特征提取"}, events)

    try:
        features_result = build_features(frame, _get_bars(frame))
    except Exception as e:
        logger.error(f"特征计算失败: {e}")
        return _err("feature_error", f"特征计算异常: {e}")

    regime = features_result.get("regime", "undefined")
    bar_types = features_result.get("bar_types", [])
    _broadcast("reasoning_chunk", {"content": f"主导态: {regime}"}, events)

    precheck_v, precheck_d, precheck_r = _precheck(regime, bar_types, features_result)
    if precheck_v in ("standby", "unsure"):
        logger.info(f"预检短路: {precheck_v}")
        rp = _write_rec(precheck_d, regime, 0.0, precheck_v, precheck_r)
        state_set(precheck_d, regime, 0.0, rp, precheck_r)
        _broadcast("content_chunk", {"content": precheck_r}, events)
        _broadcast("stage_done", {"stage": "one", "verdict": precheck_v}, events)
        _broadcast("finished", {"status": "finished", "verdict": precheck_v}, events)
        return {
            "status": "finished", "verdict": precheck_v,
            "direction": precheck_d, "regime": regime,
            "confidence": 0.0, "reason": precheck_r,
            "record_path": rp, "events": events,
        }

    _broadcast("stage_started", {"stage": "two", "detail": "策略决策"}, events)

    try:
        prompt_dict = assemble_prompt(frame, stage="two")
    except Exception as e:
        return _err("prompt_error", f"提示词组装异常: {e}")

    llm_reply = None
    try:
        from copilot.llm_client import get_client
        client = get_client()
        if client and client.is_available():
            llm_reply = client.generate(prompt=prompt_dict["user"], max_tokens=4000)
        else:
            logger.info("无 LLM Provider，程序合成决策")
    except Exception as e:
        logger.warning(f"LLM 异常，降级: {e}")

    if llm_reply and llm_reply.content:
        parsed = _parse_llm(llm_reply.content)
    else:
        parsed = _synth_decision(regime, bar_types, features_result)

    val = validate_json(parsed)
    if not val.ok and should_retry(val.error_class):
        parsed = _synth_decision(regime, bar_types, features_result)
        val = validate_json(parsed)

    rp = _write_rec(
        parsed.get("direction", "undefined"),
        parsed.get("regime", "undefined"),
        float(parsed.get("confidence", 0.0)),
        parsed.get("bar_type", "unknown"),
        parsed.get("reason", ""),
    )
    state_set(
        parsed.get("direction", "undefined"),
        parsed.get("regime", "undefined"),
        float(parsed.get("confidence", 0.0)),
        rp, parsed.get("reason", ""),
    )

    _broadcast("content_chunk", {"content": parsed.get("reason", "")}, events)
    _broadcast("stage_done", {"stage": "two", "verdict": parsed.get("bar_type", "unknown")}, events)
    _broadcast("finished", {"status": "finished", "verdict": parsed.get("bar_type", "unknown")}, events)

    return {
        "status": "finished", "verdict": parsed.get("bar_type", "unknown"),
        "direction": parsed.get("direction", "undefined"),
        "regime": parsed.get("regime", "undefined"),
        "confidence": float(parsed.get("confidence", 0.0)),
        "reason": parsed.get("reason", ""),
        "record_path": rp, "events": events,
    }


def _err(verdict, reason):
    return {
        "status": "error", "verdict": verdict,
        "direction": "undefined", "regime": "undefined",
        "confidence": 0.0, "reason": reason,
        "record_path": None, "events": [],
    }


def _broadcast(event, data, events):
    msg = {"channel": "copilot", "event": event, **data}
    events.append(msg)
    try:
        from dashboard import wshub
        wshub.broadcast_threadsafe("copilot", msg)
    except Exception:
        pass


def _get_bars(frame):
    return list(frame.ohlcv) if frame.ohlcv else []


def _precheck(regime, bar_types, features_result):
    if regime == "undefined" or features_result is None:
        return ("standby", "undefined", "行情未就绪，等待 EMA 与特征数据")
    if regime in ("bullish", "bearish"):
        if not bar_types:
            return ("standby", regime, "主导态明确但缺乏趋势 bar 支持")
        latest = bar_types[0]
        if latest in ("trend_bull", "trend_bear"):
            d = "long" if latest == "trend_bull" else "short"
            return ("unsure", d, f"检测到 {latest}，等待确认")
        return ("standby", "undefined", "行情处于内部/平局状态，等待突破")
    return ("unsure", "undefined", "状态未定向，继续阶段二分析")


def _write_rec(direction, regime, confidence, verdict, reason):
    return record_write({
        "ts": int(time.time() * 1000), "tf": "M15",
        "direction": direction, "regime": regime,
        "confidence": confidence, "verdict": verdict, "reason": reason,
    })


def _parse_llm(content):
    import json
    s = content.strip()
    if s.startswith("```"):
        lines = s.split("\n")
        if len(lines) > 2:
            s = "\n".join(lines[1:-1]) if lines[-1] == "```" else "\n".join(lines[1:])
    try:
        p = json.loads(s)
        if isinstance(p, dict):
            return p
    except (json.JSONDecodeError, ValueError):
        pass
    return {"direction": "undefined", "regime": "undefined",
            "confidence": 0.0, "bar_type": "inside",
            "reason": "LLM 响应解析失败，改用程序合成决策"}


def _synth_decision(regime, bar_types, features_result):
    if regime == "bullish":
        direction = "long"
    elif regime == "bearish":
        direction = "short"
    else:
        direction = "undefined"

    if not bar_types:
        verdict, conf, reason = "inside", 0.5, "程序合成：无 bar_type 数据，默认观望"
    else:
        bt = bar_types[0]
        opts = {
            "trend_bull": ("trend_bull", 0.75, "程序合成：多头趋势形态"),
            "trend_bear": ("trend_bear", 0.75, "程序合成：空头趋势形态"),
            "outside": ("outside", 0.65, "程序合成：反转 outside 形态"),
            "doji": ("doji", 0.4, "程序合成：doji 形态，市场犹豫"),
            "inside": ("inside", 0.5, "程序合成：inside 形态，继续观望"),
            "flat": ("flat", 0.5, "程序合成：flat 形态，市场整理"),
        }
        verdict, conf, reason = opts.get(bt, ("flat", 0.5, "程序合成：默认 flat"))

    if direction == "undefined":
        conf *= 0.3

    return {
        "direction": direction, "regime": regime,
        "confidence": conf, "bar_type": verdict, "reason": reason,
    }
