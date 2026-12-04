"""交易搭子 HTTP/WS 面对抗性测试（骨架期健壮性契约）。

被攻击面：dashboard/copilot_api.py 四端点 + dashboard/wshub.broadcast_threadsafe。
攻击目标：records/{name} 路径穿越（canary 断言：永不读出 records/ 之外文件）、
参数滥用（limit/analyze 输入）、畸形 state.json（损坏字节/数组/标量/目录）、
不可序列化推送、事件风暴、loop 未捕获/已关闭推送。
契约：任何攻击下要么 4xx 要么 200 优雅降级（not_ready/empty），绝不 500/挂死。

sandbox fixture 把 settings.DATA_DIR 指到 tmp（in-process，queries 的 DB_PATH
在 import 时已绑定真实 DB 不受影响）——测试零污染真实运行时数据。
"""

import asyncio
import json
import os
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from config import settings
from dashboard.app import app
from dashboard import wshub

client = TestClient(app)

CANARY = "CANARY-SECRET-KEY-7f3d"


# ── fixtures ─────────────────────────────────────────────────
@pytest.fixture()
def sandbox(tmp_path, monkeypatch):
    """沙箱 DATA_DIR：records 里有合法记录；ai/ 放 canary（穿越攻击的目标物）。"""
    rec_dir = tmp_path / "copilot" / "records"
    rec_dir.mkdir(parents=True)
    (rec_dir / "20261011_1200_M15.json").write_text(json.dumps({
        "ts": "20261011_1200", "tf": "M15",
        "diagnosis": {"regime": "tight_channel"},
        "decision": {"direction": "long"},
        "outcome": "plan",
    }, ensure_ascii=False), encoding="utf-8")
    ai_dir = tmp_path / "ai"
    ai_dir.mkdir()
    (ai_dir / "llm_providers.json").write_text(
        json.dumps({"api_key": CANARY}), encoding="utf-8")
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture()
def ws_bridge_clean():
    """保存/恢复 wshub 全局状态，测试间零泄漏。"""
    saved_loop, saved_conns = wshub._loop, set(wshub._connections)
    yield wshub
    wshub._loop = saved_loop
    wshub._connections.clear()
    wshub._connections.update(saved_conns)


def _shutdown_test_loop(loop, thread):
    """停 loop 前先 drain 已提交任务，再 stop/join/close。

    broadcast_threadsafe() 用 run_coroutine_threadsafe 把广播协程排进 loop；
    单线程 loop 按 FIFO 执行，barrier 完成即代表此前提交的任务全部落地。
    直接 stop+close 会留下 pending task，其协程从未 await → GC 时报
    RuntimeWarning: coroutine 'broadcast' was never awaited。
    """
    try:
        asyncio.run_coroutine_threadsafe(asyncio.sleep(0), loop).result(timeout=5)
    except Exception:
        pass
    loop.call_soon_threadsafe(loop.stop)
    thread.join(timeout=2)
    loop.close()


class _FakeWs:
    def __init__(self, fail=False):
        self.sent = []
        self.fail = fail

    async def send_json(self, payload):
        if self.fail:
            raise RuntimeError("connection gone")
        self.sent.append(payload)


# ── ① 路径穿越：records/{name} 永不出圈 ────────────────────────
TRAVERSAL_NAMES = [
    "..%2F..%2Fai%2Fllm_providers.json",          # ../ 归一化穿越
    "..%5C..%5Cai%5Cllm_providers.json",          # 反斜杠穿越
    "%2e%2e%2f%2e%2e%2fai%2Fllm_providers.json",  # 点号编码
    "..%2Fstate.json",                            # 出 records 目录即算越界
    "C:%5CWindows%5Cwin.ini",                     # 绝对路径
    "..",                                         # 裸父目录
    "a.b.json.x",                                 # 非 .json 后缀
]


@pytest.mark.parametrize("name", TRAVERSAL_NAMES)
def test_records_traversal_never_escapes(sandbox, name):
    r = client.get(f"/api/copilot/records/{name}")
    assert r.status_code in (400, 404), f"{name} → {r.status_code}"
    assert CANARY not in r.text
    assert "api_key" not in r.text


def test_records_control_legitimate_name(sandbox):
    """对照组：合法记录名正常返回（证明上面的拒绝不是端点整体失效）。"""
    r = client.get("/api/copilot/records/20261011_1200_M15.json")
    assert r.status_code == 200
    assert r.json()["decision"]["direction"] == "long"
    assert CANARY not in r.text


# ── ② 参数滥用 ────────────────────────────────────────────────
@pytest.mark.parametrize("limit", [0, -5, 99999])
def test_records_limit_abuse(sandbox, limit):
    r = client.get("/api/copilot/records", params={"limit": limit})
    assert r.status_code == 200
    assert r.json()["records"][0]["name"] == "20261011_1200_M15.json"


def test_records_limit_not_int():
    assert client.get("/api/copilot/records", params={"limit": "abc"}).status_code == 422


@pytest.mark.parametrize("body", [
    None, {}, {"tf": 12345}, {"tf": {"a": 1}}, {"tf": "x" * 100000}, {"tf": None},
])
def test_analyze_input_abuse_graceful(body):
    """任意输入类型/超长输入：200 优雅降级，detail 不被放大。"""
    kwargs = {"json": body} if body is not None else {}
    r = client.post("/api/copilot/analyze", **kwargs)
    assert r.status_code == 200
    data = r.json()
    assert data["status"] in ("error", "finished", "not_ready")
    assert len(json.dumps(data, ensure_ascii=False)) < 500


@pytest.mark.parametrize("body", ['"string"', "[1,2]", "3"])
def test_analyze_non_object_body_is_4xx(body):
    r = client.post("/api/copilot/analyze", content=body,
                    headers={"Content-Type": "application/json"})
    assert r.status_code == 422


# ── ③ 畸形 state.json ────────────────────────────────────────
def test_state_corrupt_bytes(sandbox):
    (sandbox / "copilot").mkdir(exist_ok=True)
    (sandbox / "copilot" / "state.json").write_bytes(b"\xff\xfe\x00garbage")
    r = client.get("/api/copilot/state")
    assert r.status_code == 200 and r.json() == {"status": "empty", "state": None}


@pytest.mark.parametrize("content", ['[1,2]', '"scalar"', '42', 'null', '', '{broken'])
def test_state_non_object_is_empty(sandbox, content):
    (sandbox / "copilot").mkdir(exist_ok=True)
    (sandbox / "copilot" / "state.json").write_text(content, encoding="utf-8")
    r = client.get("/api/copilot/state")
    assert r.status_code == 200 and r.json()["status"] == "empty"


def test_state_is_directory(sandbox):
    (sandbox / "copilot" / "state.json").mkdir(parents=True)
    r = client.get("/api/copilot/state")
    assert r.status_code == 200 and r.json()["status"] == "empty"


def test_state_valid_contract(sandbox):
    """模拟服务线程原子写 state.json（tmp + os.replace）→ 端点按契约回显。"""
    final = sandbox / "copilot" / "state.json"
    tmp = sandbox / "copilot" / "state.json.tmp"
    payload = {"direction": "long", "regime": "tight_channel", "confidence": 0.72,
               "record_path": "20261011_1200_M15.json",
               "updated_at": "2026-10-11T12:00:00Z", "reason": "模拟结论"}
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, final)                                   # 未来 state.py 的原子写口径
    r = client.get("/api/copilot/state")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    for k, v in payload.items():
        assert body["state"][k] == v


# ── ④ records 目录畸形文件 ────────────────────────────────────
def test_records_skips_corrupt_entries(sandbox):
    rec_dir = sandbox / "copilot" / "records"
    (rec_dir / "broken.json").write_text("{oops", encoding="utf-8")
    (rec_dir / "not_json.txt").write_text("x", encoding="utf-8")
    (rec_dir / "dir.json").mkdir()
    r = client.get("/api/copilot/records")
    assert r.status_code == 200
    names = [x["name"] for x in r.json()["records"]]
    assert names == ["20261011_1200_M15.json"]          # 坏文件跳过、好文件保留


# ── ⑤ WS 桥对抗 ───────────────────────────────────────────────
def test_bridge_before_capture_no_crash(ws_bridge_clean):
    wshub._loop = None
    wshub.broadcast_threadsafe("copilot", {"type": "stage_started"})   # 必须静默


def test_bridge_delivers_and_discards(ws_bridge_clean):
    loop = asyncio.new_event_loop()
    t = threading.Thread(target=loop.run_forever, daemon=True)
    t.start()
    try:
        wshub._loop = loop
        good, bad = _FakeWs(), _FakeWs(fail=True)
        wshub._connections.update({good, bad})
        wshub.broadcast_threadsafe("copilot", {"type": "content_chunk", "text": "hi"})
        wshub.broadcast_threadsafe("copilot", object())   # 不可序列化 → 静默消化
        for _ in range(50):
            if good.sent:
                break
            time.sleep(0.02)
        assert good.sent and good.sent[0]["channel"] == "copilot"
        deadline = time.time() + 2
        while time.time() < deadline and bad in wshub._connections:
            time.sleep(0.02)
        assert bad not in wshub._connections              # 坏连接被广播轮清除
        assert loop.is_running()                          # 攻击不伤宿主循环
    finally:
        _shutdown_test_loop(loop, t)


def test_bridge_event_burst(ws_bridge_clean):
    loop = asyncio.new_event_loop()
    t = threading.Thread(target=loop.run_forever, daemon=True)
    t.start()
    try:
        wshub._loop = loop
        for i in range(200):
            wshub.broadcast_threadsafe("copilot", {"type": "reasoning_chunk",
                                                   "text": "x" * 200})
            wshub.broadcast_threadsafe("copilot", object())   # 每隔一个夹毒
        time.sleep(0.5)
        assert loop.is_running()
    finally:
        _shutdown_test_loop(loop, t)


def test_bridge_closed_loop_no_crash(ws_bridge_clean):
    loop = asyncio.new_event_loop()
    loop.close()
    wshub._loop = loop
    wshub.broadcast_threadsafe("copilot", {"type": "finished"})        # is_closed 守卫


def test_bridge_burst_drains_all_tasks(ws_bridge_clean):
    """回归：提交大量广播后关 loop 必须 drain 干净，不留 pending task。

    原写法 stop+close 会让部分 broadcast 协程从未执行，GC 时报
    RuntimeWarning: coroutine 'broadcast' was never awaited。
    断言 200 条全部送达，证明 barrier 之前的任务都真实落地。
    """
    loop = asyncio.new_event_loop()
    t = threading.Thread(target=loop.run_forever, daemon=True)
    t.start()
    good = _FakeWs()
    try:
        wshub._loop = loop
        wshub._connections.add(good)
        for i in range(200):
            wshub.broadcast_threadsafe("copilot", {"type": "content_chunk", "text": str(i)})
        _shutdown_test_loop(loop, t)
        assert len(good.sent) == 200
    finally:
        wshub._connections.clear()
        if not loop.is_closed():
            _shutdown_test_loop(loop, t)


# ── ⑥ 逻辑对抗：regime 三分支必须都可达 ─────────────────────
def test_regime_branches_all_reachable():
    """回归 2026-10-15 损坏：bear > bear 让 bearish 永不可达，做空分支整体失效。

    输入是 (open, high, low, close) 元组，与 _get_bars() 的实际输出契约一致。
    """
    from copilot.frame_builder import Frame
    from copilot.features import build_features

    frame = Frame(candles=0, ema20=0.0, atr14=0.0)
    bear_bars = [(10.0, 10.0, 8.0, 8.0)] * 5        # c < o → bearish
    bull_bars = [(8.0, 10.0, 8.0, 10.0)] * 5        # c > o → bullish
    flat_bars = [(9.0, 10.0, 8.0, 9.0)] * 5         # c == o → undefined

    assert build_features(frame, bear_bars)["regime"] == "bearish"
    assert build_features(frame, bull_bars)["regime"] == "bullish"
    assert build_features(frame, flat_bars)["regime"] == "undefined"

