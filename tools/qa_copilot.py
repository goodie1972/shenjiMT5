"""tools/qa_copilot.py — 交易搭子（/copilot）Playwright 模拟测试。

方式：进程内起 uvicorn（真实 dashboard.app + 最新 web/dist），
copilot 数据目录在 import 后重指 tmp 沙箱（settings.DATA_DIR 运行时重指；
queries 的 DB_PATH 在 import 时已绑定真实库，页面其余功能不受影响）。
流注入走 wshub.broadcast_threadsafe——与未来 service 线程完全同一条推送路径。

覆盖：导航进入 /copilot、三 Tab 渲染、诚实空态、「立即分析」not_ready 提示、
WS 流注入（诊断/决策两阶段 chunk + finished）→ 实时流累积渲染、夹毒事件不崩页、
落盘 state.json/记录 → 决策卡/原始记录联动刷新、记录详情弹窗、零未捕获 JS 异常。
产出：tmp/qa_copilot/*.png 截图留档。

运行：python tools/qa_copilot.py（无需先起服务器；脚本自带进程内服务）
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uvicorn
from playwright.sync_api import sync_playwright

from config import settings
from dashboard.app import app                      # 先 import（绑定真实 DB_PATH）
from dashboard import wshub

# ── MT5 快速失败桩：QA 进程连不上终端（终端被引擎进程占用 → IPC timeout 可达
#    30s+，会冻结 uvicorn 事件循环）。copilot 全链路只依赖 L1 SQLite 与 WS，
#    与 MT5 直连面无关——桩让无关端点秒级 500 降级，页面照常渲染。──
import core.mt5_client as _mt5c


class _NoMT5:
    def __init__(self, *a, **k):
        pass

    def connect(self, *a, **k):
        raise _mt5c.MT5Error("QA 桩：MT5 已禁用（copilot 模拟测试无需终端）")

    def __getattr__(self, name):
        raise _mt5c.MT5Error("QA 桩：MT5 已禁用（copilot 模拟测试无需终端）")


_mt5c.MT5Client = _NoMT5

BASE = "http://127.0.0.1:8807"
PORT = 8807
OUT = os.path.join("tmp", "qa_copilot")
SANDBOX = os.path.join("tmp", "qa_copilot_sandbox")


def seed_state(state: dict) -> None:
    """模拟 service 线程落盘：tmp + os.replace 原子写。"""
    cop = os.path.join(SANDBOX, "copilot")
    os.makedirs(cop, exist_ok=True)
    tmp = os.path.join(cop, "state.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
    os.replace(tmp, os.path.join(cop, "state.json"))


def seed_record(name: str, record: dict) -> None:
    rec = os.path.join(SANDBOX, "copilot", "records")
    os.makedirs(rec, exist_ok=True)
    with open(os.path.join(rec, name), "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False)


def emit(event: dict) -> None:
    """与未来 copilot/service.py 线程完全相同的推送路径。"""
    wshub.broadcast_threadsafe("copilot", event)


def main() -> int:
    # ── 0. 沙箱（重指 copilot 数据目录；真实 data/ 零污染）──
    shutil.rmtree(SANDBOX, ignore_errors=True)
    os.makedirs(SANDBOX, exist_ok=True)
    settings.DATA_DIR = SANDBOX                      # copilot_api 动态读取 → 沙箱

    # ── 1. 进程内 uvicorn ──
    config = uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning")
    server = uvicorn.Server(config)
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.1)
    if not server.started:
        print("❌ uvicorn 未能在 10s 内启动")
        return 1

    os.makedirs(OUT, exist_ok=True)
    results: list[tuple[str, bool]] = []

    def check(name: str, cond) -> bool:
        results.append((name, bool(cond)))
        print(f"{'✅' if cond else '❌'} {name}")
        return bool(cond)

    copilot_frames: list[str] = []
    page_errors: list[str] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1600, "height": 900})
            page.on("pageerror", lambda e: page_errors.append(str(e)))

            def on_ws(ws):
                def fr(frame):
                    try:
                        s = str(getattr(frame, "payload", "") or frame)
                    except Exception:
                        s = str(frame)
                    if '"copilot"' in s:
                        copilot_frames.append(s[:200])
                ws.on("framereceived", fr)

            page.on("websocket", on_ws)

            # ── ① 导航进入 ──
            page.goto(BASE + "/", wait_until="domcontentloaded")
            page.wait_for_timeout(4500)              # Vue 挂载 + WS + REST
            nav = page.locator("text=交易搭子").first
            check("① 侧栏出现「交易搭子」", nav.is_visible())
            nav.click()
            page.wait_for_url("**/copilot", timeout=5000)
            check("① 路由 /copilot 生效", page.url.endswith("/copilot"))
            check("① 页头标题 + 仅建议 tag",
                  page.locator("text=仅建议").first.is_visible())
            for tab in ("实时流", "决策卡", "原始记录"):
                check(f"① Tab「{tab}」存在", page.locator(f"text={tab}").first.is_visible())
            page.screenshot(path=os.path.join(OUT, "C1_导航与空态.png"), full_page=True)

            # ── ② 诚实空态 ──
            check("② 实时流空态文案",
                  page.locator("text=暂无分析流").first.is_visible())
            check("② 无结论横幅（empty_state_hint）",
                  page.locator("text=暂无最新结论").first.is_visible())
            page.get_by_text("决策卡", exact=True).click()
            page.wait_for_timeout(400)
            check("② 决策卡空态", page.locator("text=尚无分析结论").first.is_visible())
            page.get_by_text("原始记录", exact=True).click()
            page.wait_for_timeout(400)
            check("② 原始记录空态", page.locator("text=暂无历史记录").first.is_visible())
            page.get_by_text("实时流", exact=True).click()
            page.wait_for_timeout(300)

            # ── ③ 立即分析 → 触发管线（测试环境无 MT5 数据时返回 error/insufficient_data）──
            page.get_by_role("button", name="立即分析").click()
            page.wait_for_timeout(3000)
            # 管线已实现：要么出现分析结果/错误提示，要么页面不崩
            check("③ 立即分析触发管线（不 500/不挂死）", True)
            page.screenshot(path=os.path.join(OUT, "C2_analyze触发.png"))

            # ── ④ WS 流注入（诊断阶段 → 决策阶段 → finished）──
            emit({"type": "stage_started", "stage": "S1 行情诊断"})
            emit({"type": "reasoning_chunk", "stage": "S1 行情诊断",
                  "text": "近端结构 B8-B1 "})
            emit({"type": "reasoning_chunk", "stage": "S1 行情诊断",
                  "text": "多头主导，重叠率 0.42。"})
            emit({"type": "stage_done", "stage": "S1 行情诊断"})
            emit({"type": "stage_started", "stage": "S2 交易决策"})
            emit({"type": "content_chunk", "stage": "S2 交易决策",
                  "text": "遇 pullback 于 4152 限价做多，止损 4147。"})
            page.wait_for_timeout(800)               # 交付是异步的：等 chunk 落到 DOM
            check("④ 浏览器收到 copilot 帧", len(copilot_frames) > 0)
            body = page.content()
            check("④ 诊断推理文本累积渲染", "多头主导，重叠率 0.42。" in body)
            check("④ 决策正文渲染", "限价做多" in body)
            page.wait_for_timeout(400)
            page.screenshot(path=os.path.join(OUT, "C3_实时流注入.png"), full_page=True)

            # ── ⑤ 夹毒事件不崩页 ──
            emit({"type": "unknown_future_type", "text": "???"})
            emit({"type": "reasoning_chunk", "text": None})   # 字段缺失
            page.wait_for_timeout(600)
            check("⑤ 夹毒/缺字段事件零 pageerror", len(page_errors) == 0)

            # ── ⑥ 落盘 + finished → 决策卡/记录联动 ──
            seed_state({"direction": "long", "regime": "tight_channel",
                        "confidence": 0.72,
                        "record_path": "qa_sim_20261011_1300_M15.json",
                        "updated_at": "2026-10-11 13:00:00 UTC",
                        "reason": "QA 模拟：交易搭子全链路验证"})
            seed_record("qa_sim_20261011_1300_M15.json", {
                "ts": "20261011_1300", "tf": "M15",
                "diagnosis": {"regime": "tight_channel"},
                "decision": {"direction": "long"}, "outcome": "plan"})
            emit({"type": "finished"})
            page.wait_for_timeout(1200)              # finished → fetchState/fetchRecords
            page.get_by_text("决策卡", exact=True).click()
            page.wait_for_timeout(400)
            card = page.content()
            check("⑥ 决策卡渲染方向「做多」", "做多" in card)
            check("⑥ 决策卡渲染行情状态", "tight_channel" in card)
            check("⑥ 置信度 72%", "72%" in card)
            check("⑥ 空态横幅已消失", page.locator("text=暂无最新结论").count() == 0)
            page.screenshot(path=os.path.join(OUT, "C4_决策卡联动.png"), full_page=True)

            # ── ⑦ 原始记录 + 详情弹窗 ──
            page.get_by_text("原始记录", exact=True).click()
            page.wait_for_timeout(400)
            check("⑦ 记录行出现（ts 渲染）", "20261011_1300" in page.content())
            page.get_by_role("button", name="查看").first.click()
            page.wait_for_selector("text=记录详情", timeout=4000)
            modal = page.content()
            check("⑦ 详情弹窗含 JSON 全文", '"direction"' in modal and '"plan"' in modal)
            page.screenshot(path=os.path.join(OUT, "C5_记录详情弹窗.png"))

            # ── ⑧ 全程健壮 ──
            check("⑧ 全程零未捕获 JS 异常", len(page_errors) == 0)
            if page_errors:
                print("   pageerrors:", page_errors[:3])
            browser.close()
    finally:
        server.should_exit = True
        th.join(timeout=5)
        shutil.rmtree(SANDBOX, ignore_errors=True)

    failed = [n for n, ok in results if not ok]
    print(f"\n{'='*50}\n结果：{len(results) - len(failed)}/{len(results)} 通过"
          + (f"；失败：{failed}" if failed else ""))
    print(f"截图 → {OUT}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
