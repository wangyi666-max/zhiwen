#!/usr/bin/env python3
"""Human-like acceptance for ZhiWen 4.0.0.

Runs an isolated temp server and drives a real headless Chrome with real
mouse/keyboard events, file uploads, downloads, offline/network failures,
browser back/forward, mobile viewport and axe-core accessibility scans.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
import urllib.parse
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from e2e_verify import Browser, Checker, HttpClient, ROOT, Server  # noqa: E402

AXE_PATH = ROOT / "frontend" / "node_modules" / "axe-core" / "axe.min.js"


def js_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def wait_text(browser: Browser, text: str, timeout: float = 30) -> None:
    browser.wait_for("document.body.innerText.includes(" + js_str(text) + ")", timeout)


def wait_toast(browser: Browser, text: str, timeout: float = 15) -> None:
    browser.wait_for("(() => { const t = document.querySelector('.toast'); return !!t && t.innerText.includes(" + js_str(text) + "); })()", timeout)


def rect_of(browser: Browser, selector: str):
    return browser.eval_js(
        "(() => { const el = document.querySelector(" + js_str(selector) + "); if (!el) return null; "
        "el.scrollIntoView({block:'center', inline:'center', behavior:'instant'}); const r = el.getBoundingClientRect(); "
        "return {x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height, text: (el.innerText || '').trim().slice(0, 80)}; })()"
    )


def real_click(browser: Browser, selector: str, settle: float = 0.15) -> None:
    r = rect_of(browser, selector)
    if not r:
        raise RuntimeError(f"real_click: selector not found: {selector}")
    time.sleep(0.08)
    browser.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": r["x"], "y": r["y"]})
    browser.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": r["x"], "y": r["y"], "button": "left", "clickCount": 1})
    browser.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": r["x"], "y": r["y"], "button": "left", "clickCount": 1})
    time.sleep(settle)


def real_click_text(browser: Browser, text: str, scope: str = "document", settle: float = 0.15) -> None:
    expr = (
        "(() => { const root = " + scope + "; const els = Array.from(root.querySelectorAll('button, a, [role=button]')); "
        "const el = els.find(x => (x.innerText || '').trim().includes(" + js_str(text) + ") && x.getClientRects().length); "
        "if (!el) return null; el.scrollIntoView({block:'center', inline:'center', behavior:'instant'}); const r = el.getBoundingClientRect(); "
        "return {x: r.left + r.width / 2, y: r.top + r.height / 2}; })()"
    )
    r = browser.eval_js(expr)
    if not r:
        raise RuntimeError(f"real_click_text: not found: {text}")
    time.sleep(0.08)
    browser.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": r["x"], "y": r["y"]})
    browser.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": r["x"], "y": r["y"], "button": "left", "clickCount": 1})
    browser.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": r["x"], "y": r["y"], "button": "left", "clickCount": 1})
    time.sleep(settle)


def press_key(browser: Browser, key: str, code: str | None = None, vk: int | None = None, modifiers: int = 0) -> None:
    code = code or key
    vk = vk if vk is not None else {"Enter": 13, "Tab": 9, "Escape": 27, "ArrowDown": 40, "ArrowUp": 38, "Backspace": 8, " ": 32}.get(key, 0)
    base = {"key": key, "code": code, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk, "modifiers": modifiers}
    browser.send("Input.dispatchKeyEvent", {"type": "keyDown", **base})
    browser.send("Input.dispatchKeyEvent", {"type": "keyUp", **base})
    time.sleep(0.08)


def real_type(browser: Browser, selector: str, text: str, clear: bool = True) -> None:
    real_click(browser, selector, settle=0.05)
    if clear:
        browser.send("Input.dispatchKeyEvent", {"type": "keyDown", "key": "a", "code": "KeyA", "windowsVirtualKeyCode": 65, "nativeVirtualKeyCode": 65, "modifiers": 2})
        browser.send("Input.dispatchKeyEvent", {"type": "keyUp", "key": "a", "code": "KeyA", "windowsVirtualKeyCode": 65, "nativeVirtualKeyCode": 65, "modifiers": 2})
        press_key(browser, "Backspace", "Backspace", 8)
    browser.send("Input.insertText", {"text": text})
    time.sleep(0.15)


def upload_file(browser: Browser, selector: str, path: Path) -> None:
    browser.send("DOM.enable")
    doc = browser.send("DOM.getDocument", {"depth": -1})
    node = browser.send("DOM.querySelector", {"nodeId": doc["root"]["nodeId"], "selector": selector})
    if not node.get("nodeId"):
        raise RuntimeError(f"upload_file: selector not found: {selector}")
    browser.send("DOM.setFileInputFiles", {"nodeId": node["nodeId"], "files": [str(path)]})
    time.sleep(0.3)


def set_offline(browser: Browser, offline: bool) -> None:
    browser.send("Network.enable")
    browser.send("Network.emulateNetworkConditions", {"offline": offline, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1})
    time.sleep(0.2)


def block_urls(browser: Browser, patterns: list[str]) -> None:
    browser.send("Network.enable")
    browser.send("Network.setBlockedURLs", {"urls": patterns})
    time.sleep(0.15)


def axe_scan(browser: Browser, axe_source: str) -> list[dict]:
    browser.eval_js(axe_source)
    return browser.eval_js(
        "axe.run(document, {runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}})"
        ".then(r => r.violations.map(v => ({id:v.id, impact:v.impact, help:v.help, nodes:v.nodes.length, targets:v.nodes.slice(0,3).map(n=>n.target.join(' '))})))"
    ) or []


def assert_axe(c: Checker, browser: Browser, axe_source: str, label: str) -> None:
    violations = axe_scan(browser, axe_source)
    serious = [v for v in violations if v.get("impact") in ("critical", "serious")]
    c.check(f"axe {label} no serious/critical", not serious, json.dumps(serious, ensure_ascii=False)[:500])


def set_select(browser: Browser, selector: str, value: str) -> None:
    browser.eval_js(
        "(() => { const el = document.querySelector(" + js_str(selector) + "); if (!el) return false; "
        "const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; setter.call(el, " + js_str(value) + "); "
        "el.dispatchEvent(new Event('change', {bubbles:true})); return true; })()"
    )
    time.sleep(0.2)


def fake_speech(browser: Browser, transcript: str = "西安市第一医院", error: str = "") -> None:
    browser.eval_js(
        "(() => { window.SpeechRecognition = class { constructor() { this.lang=''; this.interimResults=false; this.continuous=false; this.maxAlternatives=1; } "
        "start() { setTimeout(() => this.onstart && this.onstart(), 5); setTimeout(() => { "
        + ("this.onerror && this.onerror({error:" + js_str(error) + "}); this.onend && this.onend();" if error else
           "const results = [[{transcript:" + js_str(transcript) + "}]]; results[0].isFinal = true; this.onresult && this.onresult({resultIndex:0, results}); this.onend && this.onend();")
        + " }, 600); } stop() {} abort() {} }; return true; })()"
    )


def run_first_visit_and_search(c: Checker, browser: Browser, client: HttpClient, base: str, axe_source: str) -> None:
    c.section("真人验收：4.0 决策台 / 首次访问 / 类型化答案 / 回放 / 拒答")
    browser.goto(base + "/")
    wait_text(browser, "决策台")
    browser.wait_for("!!document.querySelector('[data-testid=decision-page]') && !!document.querySelector('#dec-query')", 30)
    c.check("首次打开看到 4.0 决策台", browser.eval_js("!!document.querySelector('[data-testid=decision-page]') && document.body.innerText.includes('Jev-native Decision OS') && document.body.innerText.includes('判断在模型，决策在代码')"))
    c.check("主界面只有 3 个入口", browser.eval_js("document.querySelectorAll('.dec-nav button').length === 3 && Array.from(document.querySelectorAll('.dec-nav button')).map(x => x.innerText.trim()).join('|') === '决策台|运行与校准|架构与接入'"))
    c.check("首次打开看到输入框与示例", browser.eval_js("!!document.querySelector('#dec-query') && document.querySelectorAll('.dec-examples .dec-chip').length >= 6"))
    c.check("决策台无控制台错误", not browser.errors(), str(browser.errors())[:300])
    assert_axe(c, browser, axe_source, "decision page")
    browser.screenshot("human-01-decision-home")

    real_type(browser, "#dec-query", "2025年各季度报警总数")
    real_click(browser, ".dec-form button[type=submit]")
    browser.wait_for("!!document.querySelector('[data-testid=decision-result]') && document.querySelector('[data-testid=decision-result]').innerText.includes('智能问数')", 30)
    c.check("决策台运行问数并返回结果", browser.eval_js("document.querySelector('[data-testid=decision-result]').innerText.includes('智能问数') && document.querySelectorAll('[data-testid=decision-result] table tbody tr').length >= 1"))
    c.check("决策台显示类型化答案", browser.eval_js("!!document.querySelector('[data-testid=answer-intent]') && !!document.querySelector('[data-testid=answer-risk]') && !!document.querySelector('[data-testid=answer-in_scope]')"))
    c.check("决策台显示隔离并行读出", browser.eval_js("document.body.innerText.includes('问题隔离并行') && document.body.innerText.includes('问题 ID 不送读出')"))
    c.check("决策台结果无控制台错误", not browser.errors(), str(browser.errors())[:300])
    assert_axe(c, browser, axe_source, "decision result")
    real_click(browser, "[data-testid=replay-btn]")
    browser.wait_for("!!document.querySelector('[data-testid=replay-result]')", 15)
    c.check("决策台回放一致", browser.eval_js("document.querySelector('[data-testid=replay-result]').innerText.includes('回放一致')"))
    browser.screenshot("human-02-decision-result")

    real_type(browser, "#dec-query", "帮我订一张去北京的机票")
    real_click(browser, ".dec-form button[type=submit]")
    browser.wait_for("!!document.querySelector('[data-testid=decision-result]') && document.querySelector('[data-testid=decision-result]').innerText.includes('边界拒答')", 30)
    c.check("决策台守卫拒答交易", browser.eval_js("document.querySelector('[data-testid=decision-result]').innerText.includes('边界拒答') && document.body.innerText.includes('守卫直接判定')"))
    c.check("决策台拒答无控制台错误", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("human-03-decision-refuse")

    c.section("真人验收：旧版搜索首页 / 搜索 / 键盘 / 后退 / 零结果 / 异常")
    browser.goto(base + "/?reset=1#/search")
    wait_text(browser, "智问搜索")
    browser.wait_for("!!document.querySelector('.hot-label + .hot-chip:not(.hot-skeleton)')", 30)
    c.check("旧版搜索页仍可访问", browser.eval_js("!!document.querySelector('.search-box input') && !!document.querySelector('[data-testid=voice-search-btn]')"))
    c.check("首次打开看到 30 秒上手", browser.eval_js("!!document.querySelector('[data-testid=search-onboarding]') && document.body.innerText.includes('30 秒上手')"))
    c.check("首次打开 4 个常用入口", browser.eval_js("document.querySelectorAll('.quick-link-card').length === 4"))
    c.check("首次打开高级能力默认折叠", browser.eval_js("document.querySelector('.search-advanced').getBoundingClientRect().height <= 2"))
    c.check("首次打开无控制台错误", not browser.errors(), str(browser.errors())[:300])
    assert_axe(c, browser, axe_source, "search home")
    browser.screenshot("human-01-search-home")

    real_click(browser, ".onboarding-dismiss")
    browser.wait_for("!document.querySelector('[data-testid=search-onboarding]')", 10)
    browser.goto(base + "/?reset=1#/search")
    wait_text(browser, "智问搜索")
    c.check("关闭 30 秒上手后刷新仍记住", browser.eval_js("!document.querySelector('[data-testid=search-onboarding]') && localStorage.getItem('zw_onboarding_dismissed') === '1'"))

    real_type(browser, ".search-box input", "西安市第一医院")
    browser.wait_for("document.querySelectorAll('.search-suggest button').length >= 1", 15)
    c.check("输入时出现即时建议", browser.eval_js("document.querySelectorAll('.search-suggest button').length >= 1"))
    press_key(browser, "ArrowDown", "ArrowDown", 40)
    browser.wait_for("!!document.querySelector('.search-suggest button.active')", 5)
    active_text = browser.eval_js("document.querySelector('.search-suggest button.active').innerText")
    c.check("方向键选中建议", bool(active_text), str(active_text))
    press_key(browser, "Enter", "Enter", 13)
    browser.wait_for("document.querySelectorAll('.search-result-card').length >= 1 && !document.body.innerText.includes('正在搜索收录索引')", 30)
    c.check("回车选中建议并搜索", browser.eval_js("document.querySelector('.search-box input').value.length > 0 && document.querySelectorAll('.search-result-card').length >= 1"))
    c.check("搜索结果包含医院档案", browser.eval_js("Array.from(document.querySelectorAll('.search-result-card')).some(x => x.innerText.includes('西安市第一医院'))"))
    c.check("搜索后地址栏可分享", browser.eval_js("location.hash.includes('/search?q=') && location.hash.includes('E2E') === false && location.hash.includes('%E8%A5%BF%E5%AE%89')"))
    c.check("搜索后最近搜索已记录", browser.eval_js("JSON.parse(localStorage.getItem('zw_recent_searches') || '[]').includes('西安市第一医院')"))
    assert_axe(c, browser, axe_source, "search results")
    browser.screenshot("human-02-search-results")

    real_type(browser, ".search-box input", "2026年各市的报警总数")
    press_key(browser, "Enter", "Enter", 13)
    browser.wait_for("document.querySelectorAll('.search-result-card').length >= 1 && document.body.innerText.includes('2026年各市的报警总数')", 30)
    c.check("第二次搜索成功", browser.eval_js("Array.from(document.querySelectorAll('.search-result-card')).some(x => x.innerText.includes('报警'))"))
    browser.eval_js("window.history.back()")
    browser.wait_for("document.querySelector('.search-box input')?.value === '西安市第一医院' && Array.from(document.querySelectorAll('.search-result-card')).some(x => x.innerText.includes('西安市第一医院'))", 20)
    c.check("浏览器后退回到上一次搜索", browser.eval_js("document.querySelector('.search-box input').value === '西安市第一医院' && Array.from(document.querySelectorAll('.search-result-card')).some(x => x.innerText.includes('西安市第一医院'))"))
    browser.eval_js("window.history.forward()")
    browser.wait_for("document.querySelector('.search-box input')?.value === '2026年各市的报警总数' && Array.from(document.querySelectorAll('.search-result-card')).some(x => x.innerText.includes('报警'))", 20)
    c.check("浏览器前进回到下一次搜索", browser.eval_js("document.querySelector('.search-box input').value === '2026年各市的报警总数'"))

    zero_q = "zzzz-真人验收-不存在"
    real_type(browser, ".search-box input", zero_q)
    press_key(browser, "Enter", "Enter", 13)
    browser.wait_for("!!document.querySelector('[data-testid=search-zero]')", 30)
    c.check("零结果给出恢复入口", browser.eval_js("document.querySelector('[data-testid=search-zero]').innerText.includes('去搜索运营补充收录') && document.querySelectorAll('[data-testid=search-zero] .hot-chip').length >= 1"))
    c.check("零结果页无控制台错误", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("human-03-zero-result")
    st, analytics = client.json("GET", "/api/search/analytics?days=7")
    c.check("零结果词自动记录到搜索运营", st == 200 and any(x.get("query") == zero_q for x in analytics.get("zero_result_queries", [])), str(analytics.get("zero_result_queries", []))[:240])
    real_click_text(browser, "2026年各市的报警总数", "document.querySelector('[data-testid=search-zero]')")
    browser.wait_for("document.querySelectorAll('.search-result-card').length >= 1 && !document.querySelector('[data-testid=search-zero]')", 30)
    c.check("零结果页点热门词恢复搜索", browser.eval_js("document.querySelectorAll('.search-result-card').length >= 1"))

    block_urls(browser, ["*api/search/multi*"])
    real_type(browser, ".search-box input", "西安市第一医院")
    press_key(browser, "Enter", "Enter", 13)
    browser.wait_for("!!document.querySelector('.refused-card')", 20)
    c.check("接口失败显示错误与重试", browser.eval_js("document.querySelector('.refused-card').innerText.includes('重试')"))
    block_urls(browser, [])
    real_click_text(browser, "重试")
    browser.wait_for("document.querySelectorAll('.search-result-card').length >= 1 && !document.querySelector('.refused-card')", 30)
    c.check("点击重试后恢复搜索", browser.eval_js("document.querySelectorAll('.search-result-card').length >= 1"))

    real_type(browser, ".search-box input", "<img src=x onerror=window.__xss=1>")
    press_key(browser, "Enter", "Enter", 13)
    browser.wait_for("!!document.querySelector('[data-testid=search-zero]') || document.querySelectorAll('.search-result-card').length >= 1", 30)
    c.check("搜索词中的脚本不会执行", browser.eval_js("window.__xss === undefined && !document.querySelector('img[src=\"x\"]')"))

    browser.goto(base + "/#/not-a-real-page")
    browser.wait_for("!!document.querySelector('[data-testid=not-found]')", 20)
    c.check("未知路由显示 404 页面", browser.eval_js("document.querySelector('[data-testid=not-found]').innerText.includes('404') && document.body.innerText.includes('返回通用搜索')"))
    browser.screenshot("human-04-not-found")
    real_click_text(browser, "返回通用搜索")
    wait_text(browser, "智问搜索")
    c.check("404 可返回搜索首页", browser.eval_js("location.hash.includes('/search')"))

    browser.eval_js("window.dispatchEvent(new Event('offline'))")
    browser.wait_for("!!document.querySelector('.offline-banner')", 10)
    c.check("断网显示离线提示", browser.eval_js("document.querySelector('.offline-banner').innerText.includes('离线壳')"))
    browser.eval_js("window.dispatchEvent(new Event('online'))")
    browser.wait_for("!document.querySelector('.offline-banner')", 10)
    c.check("恢复网络后离线提示消失", browser.eval_js("!document.querySelector('.offline-banner')"))


def run_voice_and_chat(c: Checker, browser: Browser, client: HttpClient, base: str, axe_source: str) -> None:
    c.section("真人验收：语音搜索 / 语音输入 / 问数 / 弹窗键盘 / 会话")
    browser.goto(base + "/#/search")
    wait_text(browser, "智问搜索")
    fake_speech(browser, transcript="西安市第一医院")
    real_click(browser, "[data-testid=voice-search-btn]")
    browser.wait_for("!!document.querySelector('[data-testid=voice-listening]')", 10)
    c.check("语音识别中显示正在听", browser.eval_js("document.querySelector('[data-testid=voice-listening]').innerText.includes('正在听')"))
    browser.wait_for("document.querySelectorAll('.search-result-card').length >= 1", 30)
    c.check("语音识别后自动搜索", browser.eval_js("document.querySelector('.search-box input').value === '西安市第一医院' && Array.from(document.querySelectorAll('.search-result-card')).some(x => x.innerText.includes('西安市第一医院'))"))
    c.check("语音搜索无控制台错误", not browser.errors(), str(browser.errors())[:300])

    browser.goto(base + "/?reset=1#/search")
    wait_text(browser, "智问搜索")
    fake_speech(browser, error="not-allowed")
    real_click(browser, "[data-testid=voice-search-btn]")
    wait_toast(browser, "麦克风权限被拒绝")
    c.check("麦克风权限拒绝有中文提示", browser.eval_js("document.querySelector('.toast').innerText.includes('麦克风权限被拒绝')"))
    browser.eval_js("delete window.SpeechRecognition; delete window.webkitSpeechRecognition;")
    real_click(browser, "[data-testid=voice-search-btn]")
    wait_toast(browser, "当前浏览器不支持语音识别")
    c.check("不支持语音时提示文字输入降级", browser.eval_js("document.querySelector('.toast').innerText.includes('直接输入文字')"))

    browser.goto(base + "/#/chat")
    wait_text(browser, "通用搜索与问数引擎")
    fake_speech(browser, transcript="2026年各市的报警总数")
    real_click(browser, ".composer [data-testid=voice-search-btn]")
    browser.wait_for("document.querySelector('.composer textarea').value === '2026年各市的报警总数'", 10)
    c.check("问数语音识别后填入输入框", browser.eval_js("document.querySelector('.composer textarea').value === '2026年各市的报警总数' && document.querySelectorAll('.ai-card').length === 0"))
    press_key(browser, "Enter", "Enter", 13)
    browser.wait_for("Array.from(document.querySelectorAll('.ai-card')).some(x => x.innerText.includes('西安市'))", 45)
    c.check("问数回车发送并返回结果", browser.eval_js("Array.from(document.querySelectorAll('.ai-card')).some(x => x.innerText.includes('西安市'))"))
    c.check("问数结果有图表/表格", browser.eval_js("!!document.querySelector('.result-table, .echart, canvas')"))
    c.check("问数结果有导出链接", browser.eval_js("!!document.querySelector('a[href*=\"/export\"]') && !!document.querySelector('a[href*=\"/report\"]')"))
    export_href = browser.eval_js("document.querySelector('a[href*=\"/export\"]')?.getAttribute('href') || ''")
    report_href = browser.eval_js("document.querySelector('a[href*=\"/report\"]')?.getAttribute('href') || ''")
    if export_href:
        st, _ = client.json("GET", export_href)
        c.check("导出 CSV 链接可访问", st == 200, str(st))
    if report_href:
        st, _ = client.json("GET", report_href)
        c.check("导出报告链接可访问", st == 200, str(st))
    assert_axe(c, browser, axe_source, "chat answer")
    browser.screenshot("human-05-chat-answer")

    real_click_text(browser, "查看 SQL")
    browser.wait_for("!!document.querySelector('.sql-panel')", 10)
    c.check("查看 SQL 面板打开", browser.eval_js("document.querySelector('.sql-panel').innerText.includes('SELECT')"))
    real_click_text(browser, "编辑并重跑")
    browser.wait_for("!!document.querySelector('.modal')", 10)
    c.check("SQL 弹窗打开并聚焦内部", browser.eval_js("(() => { const m = document.querySelector('.modal'); return !!m && m.contains(document.activeElement); })()"))
    for _ in range(6):
        press_key(browser, "Tab", "Tab", 9)
    c.check("SQL 弹窗 Tab 焦点不逃逸", browser.eval_js("(() => { const m = document.querySelector('.modal'); return !!m && m.contains(document.activeElement); })()"))
    press_key(browser, "Escape", "Escape", 27)
    browser.wait_for("!document.querySelector('.modal')", 10)
    c.check("Esc 关闭 SQL 弹窗", browser.eval_js("!document.querySelector('.modal')"))
    real_click_text(browser, "编辑并重跑")
    browser.wait_for("!!document.querySelector('.modal')", 10)
    real_click_text(browser, "运行 SQL", "document.querySelector('.modal')")
    browser.wait_for("document.querySelector('.modal')?.innerText.includes('执行成功')", 30)
    c.check("编辑 SQL 后重跑成功", browser.eval_js("document.querySelector('.modal').innerText.includes('执行成功')"))
    real_click_text(browser, "关闭", "document.querySelector('.modal')")
    browser.wait_for("!document.querySelector('.modal')", 10)

    real_click_text(browser, "有用")
    wait_toast(browser, "感谢反馈")
    c.check("有用反馈记录成功", browser.eval_js("document.querySelector('.toast').innerText.includes('感谢反馈')"))
    real_click_text(browser, "不准确")
    wait_toast(browser, "已记录反馈")
    c.check("不准确反馈记录成功", browser.eval_js("document.querySelector('.toast').innerText.includes('已记录反馈')"))
    real_click_text(browser, "纠正 SQL")
    browser.wait_for("!!document.querySelector('.modal')", 10)
    c.check("纠正 SQL 弹窗打开", browser.eval_js("document.querySelector('.modal').innerText.includes('纠正 SQL')"))
    press_key(browser, "Escape", "Escape", 27)
    browser.wait_for("!document.querySelector('.modal')", 10)

    browser.wait_for("document.querySelectorAll('.session-item').length >= 1", 10)
    c.check("会话列表出现当前会话", browser.eval_js("document.querySelectorAll('.session-item').length >= 1"))
    real_click_text(browser, "新建会话")
    browser.wait_for("document.body.innerText.includes('通用搜索与问数引擎') && document.querySelectorAll('.ai-card').length === 0", 10)
    c.check("新建会话回到首页", browser.eval_js("document.querySelectorAll('.ai-card').length === 0"))
    real_click(browser, ".session-open")
    browser.wait_for("document.querySelectorAll('.ai-card').length >= 1", 15)
    c.check("点击历史会话恢复消息", browser.eval_js("document.querySelectorAll('.ai-card').length >= 1"))
    real_click(browser, ".session-item .del")
    browser.wait_for("document.querySelectorAll('.session-item').length === 0", 10)
    c.check("删除会话后列表移除", browser.eval_js("document.querySelectorAll('.session-item').length === 0"))
    c.check("问数流程无控制台错误", not browser.errors(), str(browser.errors())[:300])


def run_documents(c: Checker, browser: Browser, base: str, work_dir: Path) -> None:
    c.section("真人验收：文档知识库（真实文件上传 / 搜索 / 高亮 / 删除）")
    title = "真人验收文档 2026"
    keyword = "ZW-HUMAN-2026"
    txt = work_dir / "human-acceptance.md"
    txt.write_text(f"# {title}\n\n药占比口径说明：{keyword} 用于真人验收，搜索命中后应高亮本片段。\n\n第二段：门诊人次与药占比需要按月度口径统计。\n", encoding="utf-8")
    big = work_dir / "too-big.txt"
    big.write_bytes(b"x" * (6 * 1024 * 1024))

    browser.goto(base + "/#/admin/documents")
    wait_text(browser, "文档知识库")
    browser.wait_for("!!document.querySelector('.doc-file-input')", 15)
    c.check("文档页空状态/上传表单可用", browser.eval_js("!!document.querySelector('.doc-file-input') && !!document.querySelector('.form-grid input.input')"))
    upload_file(browser, ".doc-file-input", big)
    wait_toast(browser, "文件超过 5 MB 限制")
    c.check("超过 5MB 文件被拒绝", browser.eval_js("document.querySelector('.toast').innerText.includes('5 MB')"))
    upload_file(browser, ".doc-file-input", txt)
    browser.wait_for("document.body.innerText.includes('human-acceptance.md')", 10)
    real_type(browser, ".form-grid input.input", title)
    real_click_text(browser, "上传并收录")
    wait_toast(browser, "已收录文档")
    browser.wait_for("document.body.innerText.includes(" + js_str(title) + ")", 20)
    c.check("真实文件上传并收录", browser.eval_js("document.body.innerText.includes(" + js_str(title) + ") && document.body.innerText.includes('human-acceptance.md')"))
    c.check("上传后统计更新", browser.eval_js("Array.from(document.querySelectorAll('.stat-card')).some(x => x.innerText.includes('文档数') && Number(x.querySelector('.value')?.innerText || 0) >= 1)"))

    browser.goto(base + "/#/search")
    wait_text(browser, "智问搜索")
    real_type(browser, ".search-box input", keyword)
    press_key(browser, "Enter", "Enter", 13)
    browser.wait_for("document.querySelectorAll('.search-result-card[data-kind=\"document\"]').length >= 1 && !document.body.innerText.includes('正在搜索收录索引')", 30)
    c.check("搜索命中上传文档", browser.eval_js("Array.from(document.querySelectorAll('.search-result-card[data-kind=\"document\"]')).some(x => x.innerText.includes(" + js_str(title) + "))"))
    real_click(browser, ".search-result-card[data-kind=\"document\"]")
    browser.wait_for("!!document.querySelector('.doc-page') && document.querySelectorAll('.doc-chunk').length >= 1", 20)
    c.check("文档阅读页打开并高亮", browser.eval_js("document.querySelector('.doc-page').innerText.includes(" + js_str(title) + ") && document.querySelectorAll('.doc-chunk-text mark').length >= 1"))
    c.check("文档阅读页无控制台错误", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("human-06-document-viewer")

    browser.goto(base + "/#/admin/documents")
    wait_text(browser, "文档知识库")
    browser.wait_for("document.body.innerText.includes(" + js_str(title) + ")", 20)
    browser.eval_js("window.confirm = () => true")
    real_click(browser, "[aria-label^=\"删除文档：\"]")
    wait_toast(browser, "文档已删除")
    browser.wait_for("!document.body.innerText.includes(" + js_str(title) + ")", 15)
    c.check("删除文档后列表移除", browser.eval_js("!document.body.innerText.includes(" + js_str(title) + ")"))


def click_row_action(browser: Browser, row_text: str, aria_label: str) -> None:
    r = browser.eval_js(
        "(() => { const row = Array.from(document.querySelectorAll('tbody tr')).find(tr => tr.innerText.includes(" + js_str(row_text) + ")); "
        "if (!row) return null; const btn = Array.from(row.querySelectorAll('button')).find(b => b.getAttribute('aria-label') === " + js_str(aria_label) + "); "
        "if (!btn) return null; btn.scrollIntoView({block:'center'}); const r = btn.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2}; })()"
    )
    if not r:
        raise RuntimeError(f"click_row_action: not found: {row_text} / {aria_label}")
    time.sleep(0.08)
    browser.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": r["x"], "y": r["y"]})
    browser.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": r["x"], "y": r["y"], "button": "left", "clickCount": 1})
    browser.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": r["x"], "y": r["y"], "button": "left", "clickCount": 1})
    time.sleep(0.15)


def run_admin_crud(c: Checker, browser: Browser, base: str, axe_source: str) -> None:
    c.section("真人验收：管理后台 18 模块 / 指标 CRUD / 搜索运营 / 数据接入")
    browser.goto(base + "/#/admin")
    wait_text(browser, "运营概览")
    c.check("后台 18 个模块入口", browser.eval_js("document.querySelectorAll('.subnav-item').length === 18"))
    labels = ["运营概览", "搜索运营", "效果评测", "审计与缺口", "业务配置包", "数据接入", "文档知识库", "插件与子模块", "数据字典", "指标管理", "维度管理", "术语与规则", "示例问答", "API 工具", "知识问答", "路由配置", "角色权限", "模型设置"]
    for label in labels:
        real_click_text(browser, label, "document.querySelector('.subnav')", settle=0.35)
        browser.wait_for("document.querySelector('.admin-content')?.innerText.length > 20", 15)
        c.check(f"后台模块可打开：{label}", browser.eval_js("document.querySelector('.admin-content').innerText.length > 20"))
    c.check("后台模块切换无控制台错误", not browser.errors(), str(browser.errors())[:300])

    browser.goto(base + "/#/admin/metrics")
    wait_text(browser, "指标管理")
    real_click_text(browser, "新增指标")
    browser.wait_for("!!document.querySelector('.modal')", 10)
    real_type(browser, ".modal .form-grid .field:nth-child(1) input", "真人验收测试指标")
    real_type(browser, ".modal .form-grid .field:nth-child(2) input", "真人测试")
    real_type(browser, ".modal .form-grid .field:nth-child(3) textarea", "COUNT(a.alarm_id)")
    real_type(browser, ".modal .form-grid .field:nth-child(4) input", "fact_alarm")
    real_type(browser, ".modal .form-grid .field:nth-child(6) input", "起")
    real_type(browser, ".modal .form-grid .field:nth-child(8) textarea", "真人验收临时指标")
    real_click_text(browser, "保存", "document.querySelector('.modal')")
    wait_toast(browser, "指标已保存")
    browser.wait_for("document.body.innerText.includes('真人验收测试指标')", 15)
    c.check("新增指标保存成功", browser.eval_js("document.body.innerText.includes('真人验收测试指标')"))
    click_row_action(browser, "真人验收测试指标", "编辑指标")
    browser.wait_for("!!document.querySelector('.modal')", 10)
    real_type(browser, ".modal .form-grid .field:nth-child(1) input", "真人验收测试指标2")
    real_click_text(browser, "保存", "document.querySelector('.modal')")
    wait_toast(browser, "指标已保存")
    browser.wait_for("document.body.innerText.includes('真人验收测试指标2')", 15)
    c.check("编辑指标保存成功", browser.eval_js("document.body.innerText.includes('真人验收测试指标2')"))
    browser.eval_js("window.confirm = () => true")
    click_row_action(browser, "真人验收测试指标2", "删除指标")
    wait_toast(browser, "已删除")
    browser.wait_for("!document.body.innerText.includes('真人验收测试指标2')", 15)
    c.check("删除指标成功", browser.eval_js("!document.body.innerText.includes('真人验收测试指标2')"))
    assert_axe(c, browser, axe_source, "admin metrics")

    browser.goto(base + "/#/admin/searchops")
    wait_text(browser, "搜索运营")
    real_click_text(browser, "同义词")
    browser.wait_for("document.body.innerText.includes('保存同义词')", 10)
    real_type(browser, ".form-grid .field:nth-child(1) input", "真人测试词")
    real_type(browser, ".form-grid .field:nth-child(2) input", "真人别名")
    real_click_text(browser, "保存同义词")
    wait_toast(browser, "同义词已保存")
    browser.wait_for("document.body.innerText.includes('真人测试词')", 15)
    c.check("新增同义词保存成功", browser.eval_js("document.body.innerText.includes('真人测试词') && document.body.innerText.includes('真人别名')"))
    click_row_action(browser, "真人测试词", "删除同义词")
    wait_toast(browser, "同义词已删除")
    browser.wait_for("!document.body.innerText.includes('真人测试词')", 15)
    c.check("删除同义词成功", browser.eval_js("!document.body.innerText.includes('真人测试词')"))

    real_click_text(browser, "自定义收录")
    browser.wait_for("document.body.innerText.includes('保存自定义收录')", 10)
    real_type(browser, ".form-grid .field:nth-child(1) input", "真人验收外部来源")
    real_type(browser, ".form-grid .field:nth-child(2) input", "https://example.com/human")
    real_type(browser, ".form-grid .field:nth-child(3) input", "真人验收")
    real_type(browser, ".form-grid .field:nth-child(4) input", "真人,验收")
    real_type(browser, ".form-grid .field:nth-child(5) input", "真人验收临时外部收录")
    real_click_text(browser, "保存自定义收录")
    wait_toast(browser, "自定义收录已保存")
    browser.wait_for("document.body.innerText.includes('真人验收外部来源')", 15)
    c.check("新增自定义收录成功", browser.eval_js("document.body.innerText.includes('真人验收外部来源')"))
    click_row_action(browser, "真人验收外部来源", "删除自定义收录")
    wait_toast(browser, "自定义收录已删除")
    browser.wait_for("!document.body.innerText.includes('真人验收外部来源')", 15)
    c.check("删除自定义收录成功", browser.eval_js("!document.body.innerText.includes('真人验收外部来源')"))

    real_click_text(browser, "置顶结果")
    browser.wait_for("document.body.innerText.includes('保存置顶结果')", 10)
    real_type(browser, ".form-grid .field:nth-child(1) input", "真人置顶词")
    real_type(browser, ".form-grid .field:nth-child(2) input", "真人置顶标题")
    real_type(browser, ".form-grid .field:nth-child(3) input", "https://example.com/pin")
    real_type(browser, ".form-grid .field:nth-child(4) input", "0")
    real_type(browser, ".form-grid .field:nth-child(5) input", "真人验收置顶")
    real_click_text(browser, "保存置顶结果")
    wait_toast(browser, "置顶结果已保存")
    browser.wait_for("document.body.innerText.includes('真人置顶标题')", 15)
    c.check("新增置顶结果成功", browser.eval_js("document.body.innerText.includes('真人置顶标题')"))
    click_row_action(browser, "真人置顶标题", "删除置顶结果")
    wait_toast(browser, "置顶结果已删除")
    browser.wait_for("!document.body.innerText.includes('真人置顶标题')", 15)
    c.check("删除置顶结果成功", browser.eval_js("!document.body.innerText.includes('真人置顶标题')"))

    real_click_text(browser, "搜索分析")
    browser.wait_for("document.body.innerText.includes('零结果搜索词')", 10)
    c.check("搜索分析显示零结果词", browser.eval_js("document.body.innerText.includes('zzzz-真人验收-不存在')"))
    click_row_text(browser, "zzzz-真人验收-不存在", "补收录")
    browser.wait_for("document.body.innerText.includes('保存自定义收录')", 10)
    c.check("零结果词可一键补收录", browser.eval_js("document.querySelector('.form-grid .field:nth-child(1) input')?.value.includes('zzzz-真人验收-不存在')"))
    real_click_text(browser, "收录索引")
    browser.wait_for("document.body.innerText.includes('重建索引')", 10)
    real_click_text(browser, "重建索引")
    wait_toast(browser, "索引已重建")
    c.check("收录索引可重建", browser.eval_js("document.querySelector('.toast').innerText.includes('索引已重建')"))
    assert_axe(c, browser, axe_source, "admin searchops")


def click_row_text(browser: Browser, row_text: str, button_text: str) -> None:
    r = browser.eval_js(
        "(() => { const row = Array.from(document.querySelectorAll('tbody tr')).find(tr => tr.innerText.includes(" + js_str(row_text) + ") && Array.from(tr.querySelectorAll('button')).some(b => (b.innerText || '').includes(" + js_str(button_text) + "))); "
        "if (!row) return null; const btn = Array.from(row.querySelectorAll('button')).find(b => (b.innerText || '').includes(" + js_str(button_text) + ")); "
        "if (!btn) return null; btn.scrollIntoView({block:'center'}); const r = btn.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2}; })()"
    )
    if not r:
        raise RuntimeError(f"click_row_text: not found: {row_text} / {button_text}")
    time.sleep(0.08)
    browser.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": r["x"], "y": r["y"]})
    browser.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": r["x"], "y": r["y"], "button": "left", "clickCount": 1})
    browser.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": r["x"], "y": r["y"], "button": "left", "clickCount": 1})
    time.sleep(0.15)


def wait_download(download_dir: Path, timeout: float = 30) -> Path | None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        files = sorted(download_dir.glob("*.zip"))
        if files:
            return files[-1]
        time.sleep(0.3)
    return None


def run_ingest_packs_plugins_eval(c: Checker, browser: Browser, base: str, axe_source: str) -> None:
    c.section("真人验收：数据接入 / 配置包 / 插件 / 评测 / 日志 / 设置 / 写操作")
    browser.goto(base + "/#/admin/ingest")
    wait_text(browser, "数据接入")
    real_type(browser, ".form-grid .field:nth-child(1) input", "真人验收数据")
    real_type(browser, ".form-grid .field:nth-child(6) textarea", "region,amount,order_date\n西安,100,2026-01-05\n宝鸡,200,2026-01-06")
    real_click_text(browser, "生成业务配置包")
    wait_toast(browser, "已生成业务配置包")
    browser.wait_for("document.body.innerText.includes('接入结果')", 20)
    c.check("CSV 数据接入生成配置包", browser.eval_js("document.body.innerText.includes('接入结果') && document.body.innerText.includes('2 行') && document.body.innerText.includes('region')"))
    c.check("数据接入无控制台错误", not browser.errors(), str(browser.errors())[:300])

    browser.goto(base + "/#/admin/packs")
    wait_text(browser, "业务配置包")
    real_click_text(browser, "配置体检")
    wait_toast(browser, "配置体检")
    c.check("配置包体检可执行", browser.eval_js("document.querySelector('.toast').innerText.includes('配置体检')"))
    real_type(browser, "input[aria-label=\"快照说明\"]", "真人验收快照")
    real_click_text(browser, "创建快照")
    wait_toast(browser, "已创建快照")
    browser.wait_for("document.body.innerText.includes('真人验收快照')", 15)
    c.check("配置包创建快照成功", browser.eval_js("document.body.innerText.includes('真人验收快照')"))

    browser.goto(base + "/#/admin/plugins")
    wait_text(browser, "插件与子模块")
    browser.wait_for("document.querySelectorAll('.data-table tbody tr').length >= 13", 20)
    c.check("插件列表加载", browser.eval_js("document.querySelectorAll('.data-table tbody tr').length >= 13"))
    real_click_text(browser, "重载 plugins/ 目录")
    wait_toast(browser, "已重载")
    c.check("插件目录可重载", browser.eval_js("document.querySelector('.toast').innerText.includes('已重载')"))
    click_row_text(browser, "能源", "停用")
    wait_toast(browser, "已停用")
    c.check("插件可停用", browser.eval_js("document.querySelector('.toast').innerText.includes('已停用')"))
    browser.wait_for("Array.from(document.querySelectorAll('tbody tr')).some(tr => tr.innerText.includes('能源') && Array.from(tr.querySelectorAll('button')).some(b => b.innerText.includes('启用')))", 15)
    click_row_text(browser, "能源", "启用")
    wait_toast(browser, "已启用")
    c.check("插件可重新启用", browser.eval_js("document.querySelector('.toast').innerText.includes('已启用')"))

    browser.goto(base + "/#/admin/eval")
    wait_text(browser, "效果评测")
    real_click_text(browser, "运行评测")
    wait_toast(browser, "评测完成", 180)
    browser.wait_for("document.body.innerText.includes('35 / 35') && document.querySelectorAll('.data-table tbody tr').length >= 30", 30)
    c.check("闭卷评测运行完成", browser.eval_js("document.body.innerText.includes('100') && document.body.innerText.includes('执行准确率')"))
    c.check("评测结果逐题表渲染", browser.eval_js("document.querySelectorAll('.data-table tbody tr').length >= 30 && document.body.innerText.includes('35 / 35')"))
    c.check("评测无控制台错误", not browser.errors(), str(browser.errors())[:300])

    browser.goto(base + "/#/admin/logs")
    wait_text(browser, "审计日志")
    c.check("审计日志有记录", browser.eval_js("document.querySelectorAll('.data-table tbody tr').length >= 1"))
    real_click_text(browser, "用户反馈")
    browser.wait_for("document.body.innerText.includes('评价')", 10)
    c.check("用户反馈页可打开", browser.eval_js("document.body.innerText.includes('评价')"))
    real_click_text(browser, "能力缺口")
    browser.wait_for("document.body.innerText.includes('原因')", 10)
    c.check("能力缺口页可打开", browser.eval_js("document.body.innerText.includes('原因')"))

    browser.goto(base + "/#/admin/settings")
    wait_text(browser, "引擎与大模型设置")
    c.check("模型设置表单有标签", browser.eval_js("Array.from(document.querySelectorAll('.field label')).length >= 4 && Array.from(document.querySelectorAll('.field label')).every(l => l.getAttribute('for'))"))
    real_click_text(browser, "保存设置")
    wait_toast(browser, "模型设置已保存")
    c.check("模型设置可保存", browser.eval_js("document.querySelector('.toast').innerText.includes('模型设置已保存')"))
    assert_axe(c, browser, axe_source, "admin settings")

    browser.goto(base + "/#/actions")
    wait_text(browser, "写操作 Action 网关")
    c.check("写操作页选择框有标签", browser.eval_js("!!document.querySelector('select[aria-label=\"选择写操作\"]')"))
    c.check("写操作页无控制台错误", not browser.errors(), str(browser.errors())[:300])
    assert_axe(c, browser, axe_source, "actions page")


def run_engine_page(c: Checker, browser: Browser, base: str, axe_source: str) -> None:
    c.section("真人验收：企业级决策引擎 / 业务在上层")
    browser.goto(base + "/#/engine")
    wait_text(browser, "企业级决策引擎")
    browser.wait_for("!!document.querySelector('[data-testid=engine-page]') && !!document.querySelector('[data-testid=engine-decision]')", 40)
    c.check("决策引擎页渲染", browser.eval_js("document.body.innerText.includes('企业级决策引擎') && document.body.innerText.includes('业务系统在上层')"))
    c.check("决策引擎自动返回结果", browser.eval_js("document.querySelector('[data-testid=engine-decision]')?.getAttribute('data-decision') === 'search' && document.querySelectorAll('[data-testid=engine-results] .engine-result-item').length >= 1"))
    c.check("决策引擎清单显示接口", browser.eval_js("document.querySelector('[data-testid=engine-manifest]')?.innerText.includes('/api/engine/decide') && document.querySelector('[data-testid=engine-manifest]')?.innerText.includes('REST API')"))
    c.check("决策引擎页无控制台错误", not browser.errors(), str(browser.errors())[:300])
    assert_axe(c, browser, axe_source, "engine page")
    browser.screenshot("human-11-engine-page")

    real_type(browser, "[data-testid=engine-query]", "帮我订一张去北京的机票")
    real_click(browser, "[data-testid=engine-run]")
    browser.wait_for("document.querySelector('[data-testid=engine-decision]')?.getAttribute('data-decision') === 'refuse'", 30)
    c.check("决策引擎拒答交易", browser.eval_js("document.querySelector('[data-testid=engine-decision]').innerText.includes('边界拒答') && document.querySelector('[data-testid=engine-decision]').innerText.includes('不执行')"))
    c.check("决策引擎拒答无控制台错误", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("human-12-engine-refuse")


def run_judge_page(c: Checker, browser: Browser, base: str, axe_source: str) -> None:
    c.section("真人验收：3.0 判断台 / 问 → 判 → 办")
    browser.goto(base + "/#/judge")
    wait_text(browser, "判断台")
    browser.wait_for("!!document.querySelector('[data-testid=judge-page]') && !!document.querySelector('[data-testid=judge-preset-project_review]')", 30)
    c.check("判断台页面渲染", browser.eval_js("document.body.innerText.includes('判断台') && document.body.innerText.includes('问 → 判 → 办') && document.body.innerText.includes('本地离线')"))
    c.check("判断台四个预设", browser.eval_js("document.querySelectorAll('.judge-preset-card').length === 4"))
    c.check("判断台 State 与 Questions 面板", browser.eval_js("!!document.querySelector('[data-testid=judge-state]') && document.querySelectorAll('.judge-question-row').length >= 4"))
    c.check("判断台无控制台错误", not browser.errors(), str(browser.errors())[:300])
    assert_axe(c, browser, axe_source, "judge page")
    real_click(browser, "[data-testid=judge-run]")
    browser.wait_for("!!document.querySelector('[data-testid=judge-result]') && !!document.querySelector('[data-testid=judge-verdict]')", 30)
    c.check("判断台运行返回裁决", browser.eval_js("document.querySelector('[data-testid=judge-verdict]').innerText.includes('保持精简') && document.querySelector('[data-testid=judge-result]').innerText.includes('代码策略裁决')"))
    c.check("判断台 Noul/Score/Choice 三类回答", browser.eval_js("!!document.querySelector('[data-testid=judge-answer-docs_concise]') && !!document.querySelector('[data-testid=judge-answer-architecture_clarity]') && !!document.querySelector('[data-testid=judge-answer-next_improvement]') && document.querySelector('[data-testid=judge-answer-docs_concise]').innerText.includes('96%')"))
    c.check("判断台代码策略动作", browser.eval_js("!!document.querySelector('[data-testid=judge-policy-ship_v3]') && !!document.querySelector('[data-testid=judge-policy-enable_auth_https]') && document.querySelector('[data-testid=judge-policy]').innerText.includes('决策在代码')"))
    c.check("判断台外部模型未调用", browser.eval_js("document.querySelector('[data-testid=judge-result]').innerText.includes('外部模型未调用')"))
    browser.screenshot("human-13-judge-result")
    real_click(browser, "[data-testid=judge-preset-launch_check]")
    browser.wait_for("document.querySelector('[data-testid=judge-preset-launch_check]').classList.contains('active')", 10)
    c.check("判断台切换预设", browser.eval_js("document.querySelector('[data-testid=judge-state]').value.includes('production_hardened') === false && document.querySelector('[data-testid=judge-state]').value.includes('demo_mode')"))
    real_click(browser, "[data-testid=judge-run]")
    browser.wait_for("!!document.querySelector('[data-testid=judge-policy-block_production]')", 30)
    c.check("判断台上线检查拦截生产", browser.eval_js("document.querySelector('[data-testid=judge-verdict]').innerText.includes('可发布公开 Demo') && !!document.querySelector('[data-testid=judge-policy-block_production]')"))
    c.check("判断台运行后无控制台错误", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("human-14-judge-launch")
    browser.goto(base + "/#/search")
    wait_text(browser, "智问搜索")
    browser.wait_for("!!document.querySelector('.zw3-flow')", 20)
    c.check("首页问判办三层入口", browser.eval_js("!!document.querySelector('[data-testid=pillar-ask]') && !!document.querySelector('[data-testid=pillar-judge]') && !!document.querySelector('[data-testid=pillar-act]') && document.querySelector('.search-hero').innerText.includes('问 → 判 → 办')"))
    c.check("首页四个入口含判断台", browser.eval_js("document.querySelectorAll('.quick-link-card').length === 4 && Array.from(document.querySelectorAll('.quick-link-card')).some(x => x.innerText.includes('判断台'))"))
    browser.screenshot("human-15-search-3.0")


def run_decision_os(c: Checker, browser: Browser, base: str, axe_source: str) -> None:
    c.section("真人验收：4.0 运行与校准 / 架构与接入")
    browser.goto(base + "/#/runs")
    wait_text(browser, "运行与校准")
    browser.wait_for("!!document.querySelector('[data-testid=runs-page]') && document.querySelectorAll('.dec-run-item').length >= 1", 30)
    c.check("运行与校准页渲染", browser.eval_js("document.body.innerText.includes('运行与校准') && document.querySelectorAll('.dec-stat').length === 4"))
    c.check("运行记录包含刚才的决策", browser.eval_js("Array.from(document.querySelectorAll('.dec-run-item')).some(x => x.innerText.includes('2025年各季度报警总数'))"))
    c.check("运行与校准无控制台错误", not browser.errors(), str(browser.errors())[:300])
    assert_axe(c, browser, axe_source, "runs page")
    browser.eval_js("(() => { const item = Array.from(document.querySelectorAll('.dec-run-item')).find(x => x.innerText.includes('2025年各季度报警总数')); item.querySelector('.dec-btn.ghost').click(); return true; })()")
    browser.wait_for("!!document.querySelector('[data-testid=run-detail]')", 15)
    browser.wait_for("document.querySelector('[data-testid=run-detail]').innerText.includes('策略规则')", 10)
    c.check("运行详情显示类型化答案与轨迹", browser.eval_js("document.querySelector('[data-testid=run-detail]').innerText.includes('route_ask_data') && document.querySelector('[data-testid=run-detail]').innerText.includes('完整轨迹 JSON')"))
    real_click_text(browser, "回放校验", "document.querySelector('[data-testid=run-detail]')")
    browser.wait_for("!!document.querySelector('[data-testid=runs-replay-result]')", 15)
    c.check("运行记录回放一致", browser.eval_js("document.querySelector('[data-testid=runs-replay-result]').innerText.includes('回放一致')"))
    browser.eval_js("(() => { const item = Array.from(document.querySelectorAll('.dec-run-item')).find(x => x.innerText.includes('2025年各季度报警总数')); item.querySelector('.dec-outcome-btn.good').click(); return true; })()")
    browser.wait_for("document.querySelector('[data-testid=runs-page]').innerText.includes('好结果占比') && !!document.querySelector('.dec-cal-table')", 15)
    browser.wait_for("document.querySelector('.dec-cal-table').innerText.includes('100.0%')", 15)
    c.check("结果反馈更新校准视图", browser.eval_js("document.querySelector('.dec-cal-table').innerText.includes('100.0%')"))
    c.check("运行与校准交互无控制台错误", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("human-16-runs-calibration")

    browser.goto(base + "/#/connect")
    wait_text(browser, "架构与接入")
    browser.wait_for("!!document.querySelector('[data-testid=connect-page]')", 30)
    c.check("架构与接入页渲染", browser.eval_js("document.querySelectorAll('.dec-pipe-card').length === 7 && document.querySelectorAll('.dec-three-card').length === 3"))
    c.check("架构页展示类型化原语", browser.eval_js("document.querySelectorAll('.dec-prim-card').length === 3 && document.body.innerText.includes('(K * max(p) - 1) / (K - 1)')"))
    c.check("架构页展示 API 与模型指标", browser.eval_js("document.querySelector('.dec-api-table').innerText.includes('/api/decision/run') && document.body.innerText.includes('Intent') === false && document.querySelector('.dec-model-grid').innerText.includes('intent')"))
    c.check("架构页展示调研来源与边界", browser.eval_js("document.querySelectorAll('.dec-ref-col').length === 3 && document.body.innerText.includes('本地 readout 是离线特征模型')"))
    c.check("架构页提供兼容入口", browser.eval_js("Array.from(document.querySelectorAll('.dec-links .dec-chip')).some(x => x.innerText.includes('管理后台'))"))
    c.check("架构与接入无控制台错误", not browser.errors(), str(browser.errors())[:300])
    assert_axe(c, browser, axe_source, "connect page")
    browser.screenshot("human-17-connect-architecture")


def run_design_system(c: Checker, browser: Browser, base: str, axe_source: str) -> None:
    c.section("真人验收：3.0.0 企业级设计系统 / 命令面板")
    browser.goto(base + "/#/search")
    wait_text(browser, "智问搜索")
    c.check("设计系统搜索顶栏深墨蓝", browser.eval_js("getComputedStyle(document.querySelector('.search-topbar')).backgroundImage.includes('linear-gradient')"))
    c.check("设计系统搜索 hero 深墨蓝面板", browser.eval_js("getComputedStyle(document.querySelector('.search-hero')).backgroundImage.includes('linear-gradient') && getComputedStyle(document.querySelector('.search-hero')).borderRadius === '24px'"))
    c.check("设计系统 hero 标题白字", browser.eval_js("getComputedStyle(document.querySelector('.search-hero h1')).color === 'rgb(248, 250, 252)'"))
    c.check("设计系统常用入口圆角", browser.eval_js("getComputedStyle(document.querySelector('.quick-link-card')).borderRadius === '14px'"))
    c.check("演示导览入口可见", browser.eval_js("!!document.querySelector('[data-testid=demo-tour-open]')"))
    real_click(browser, "[data-testid=demo-tour-open]")
    browser.wait_for("!!document.querySelector('[data-testid=demo-tour]')", 10)
    c.check("演示导览五步齐全", browser.eval_js("document.querySelectorAll('.demo-tour-step').length === 5 && document.querySelector('[data-testid=demo-tour]').innerText.includes('通用搜索') && document.querySelector('[data-testid=demo-tour]').innerText.includes('智能问数') && document.querySelector('[data-testid=demo-tour]').innerText.includes('企业级决策引擎') && document.querySelector('[data-testid=demo-tour]').innerText.includes('企业级交付')"))
    assert_axe(c, browser, axe_source, "demo tour")
    browser.screenshot("human-19-demo-tour")
    real_click_text(browser, "去引擎", "document.querySelector('[data-testid=demo-tour]')")
    browser.wait_for("!!document.querySelector('[data-testid=engine-page]')", 30)
    c.check("演示导览跳转决策引擎", browser.eval_js("location.hash === '#/engine'"))
    browser.goto(base + "/#/search")
    wait_text(browser, "智问搜索")
    real_type(browser, ".search-box input", "西安市第一医院")
    press_key(browser, "Enter", "Enter", 13)
    browser.wait_for("document.querySelectorAll('.search-result-card').length >= 1 && !!document.querySelector('[data-testid=search-ask-btn]')", 30)
    c.check("搜索结果可用这句话问数", browser.eval_js("document.querySelector('[data-testid=search-ask-btn]').innerText.includes('用这句话问数')"))
    real_click(browser, "[data-testid=search-ask-btn]")
    browser.wait_for("location.hash.includes('/chat') && document.querySelectorAll('.msg-user').length >= 1", 30)
    c.check("用这句话问数直达问数并自动提问", browser.eval_js("location.hash.includes('/chat') && Array.from(document.querySelectorAll('.msg-user')).some(x => x.innerText.includes('西安市第一医院'))"))
    browser.screenshot("human-20-ask-from-search")
    browser.eval_js("fetch('/api/sessions').then(r => r.json()).then(list => Promise.all((list || []).map(s => fetch('/api/sessions/' + s.id, { method: 'DELETE' })))).then(() => true)")
    time.sleep(0.4)
    browser.goto(base + "/#/search")
    wait_text(browser, "智问搜索")
    c.check("快速导航按钮可见", browser.eval_js("!!document.querySelector('[data-testid=command-trigger]')"))
    real_click(browser, "[data-testid=command-trigger]")
    browser.wait_for("!!document.querySelector('[data-testid=command-palette]')", 10)
    c.check("命令面板打开", browser.eval_js("document.querySelector('[data-testid=command-palette]').innerText.includes('工作区') && document.querySelector('[data-testid=command-palette]').innerText.includes('管理后台')"))
    browser.wait_for("document.activeElement === document.querySelector('[data-testid=command-input]')", 5)
    c.check("命令面板输入框自动聚焦", browser.eval_js("document.activeElement === document.querySelector('[data-testid=command-input]')"))
    assert_axe(c, browser, axe_source, "command palette")
    browser.screenshot("human-13-command-palette")
    real_type(browser, "[data-testid=command-input]", "决策引擎")
    browser.wait_for("document.querySelectorAll('.cmdk-item').length >= 1 && document.querySelector('.cmdk-item').innerText.includes('决策引擎')", 10)
    press_key(browser, "Enter", "Enter", 13)
    browser.wait_for("!!document.querySelector('[data-testid=engine-page]')", 30)
    c.check("命令面板回车跳转决策引擎", browser.eval_js("location.hash === '#/engine'"))
    press_key(browser, "k", "KeyK", 75, modifiers=2)
    browser.wait_for("!!document.querySelector('[data-testid=command-palette]')", 10)
    c.check("Ctrl+K 打开命令面板", browser.eval_js("!!document.querySelector('[data-testid=command-palette]')"))
    press_key(browser, "Escape", "Escape", 27)
    browser.wait_for("!document.querySelector('[data-testid=command-palette]')", 10)
    c.check("Esc 关闭命令面板", browser.eval_js("!document.querySelector('[data-testid=command-palette]')"))
    browser.goto(base + "/#/chat")
    wait_text(browser, "通用搜索与问数引擎")
    c.check("设计系统侧栏深墨蓝", browser.eval_js("getComputedStyle(document.querySelector('.sidebar')).backgroundImage.includes('linear-gradient')"))
    c.check("设计系统主顶栏深墨蓝", browser.eval_js("getComputedStyle(document.querySelector('.topbar')).backgroundImage.includes('linear-gradient')"))
    c.check("侧栏新增管理后台入口", browser.eval_js("Array.from(document.querySelectorAll('.sidebar .nav-item')).some(x => x.innerText.includes('管理后台'))"))
    c.check("智能问数顶栏标题正式", browser.eval_js("document.querySelector('.topbar h1')?.innerText.includes('智能问数')"))
    c.check("设计系统问数页无控制台错误", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("human-14-design-system-chat")
    browser.goto(base + "/#/engine")
    wait_text(browser, "接入代码")
    browser.wait_for("document.querySelectorAll('.engine-code-tab').length === 4 && !!document.querySelector('[data-testid=engine-code]')", 20)
    c.check("引擎接入代码默认 cURL", browser.eval_js("document.querySelector('.engine-code-tab.active').innerText === 'cURL' && document.querySelector('[data-testid=engine-code]').innerText.includes('curl -s') && document.querySelector('[data-testid=engine-code]').innerText.includes('/api/engine/decide')"))
    real_click_text(browser, "JavaScript", "document.querySelector('.engine-code-tabs')")
    browser.wait_for("document.querySelector('[data-testid=engine-code]').innerText.includes('fetch(')", 10)
    c.check("引擎接入代码切到 JavaScript", browser.eval_js("document.querySelector('.engine-code-tab.active').innerText === 'JavaScript' && document.querySelector('[data-testid=engine-code]').innerText.includes('fetch(') && document.querySelector('[data-testid=engine-code]').innerText.includes('window.location.href')"))
    real_click_text(browser, "Python", "document.querySelector('.engine-code-tabs')")
    browser.wait_for("document.querySelector('[data-testid=engine-code]').innerText.includes('requests.post')", 10)
    c.check("引擎接入代码切到 Python", browser.eval_js("document.querySelector('[data-testid=engine-code]').innerText.includes('import requests') && document.querySelector('[data-testid=engine-code]').innerText.includes('requests.post')"))
    real_click_text(browser, "MCP", "document.querySelector('.engine-code-tabs')")
    browser.wait_for("document.querySelector('[data-testid=engine-code]').innerText.includes('zhiwen_decide')", 10)
    c.check("引擎接入代码切到 MCP", browser.eval_js("document.querySelector('[data-testid=engine-code]').innerText.includes('tools/call') && document.querySelector('[data-testid=engine-code]').innerText.includes('zhiwen_decide')"))
    c.check("引擎接入代码说明完整", browser.eval_js("document.querySelector('.engine-code-foot').innerText.includes('只读检索与决策') && document.querySelector('.engine-code-foot').innerText.includes('decision / results / links / trace') && document.querySelector('.engine-code-foot').innerText.includes('role_id')"))
    real_click_text(browser, "复制代码", "document.querySelector('.engine-code-bar')")
    browser.wait_for("!!document.querySelector('.toast') || document.body.innerText.includes('复制失败')", 6)
    c.check("引擎复制代码给出反馈", browser.eval_js("document.body.innerText.includes('已复制接入代码') || document.body.innerText.includes('复制失败')"))
    assert_axe(c, browser, axe_source, "engine snippets")
    browser.screenshot("human-15-engine-snippets")
    c.check("引擎接入代码无控制台错误", not browser.errors(), str(browser.errors())[:300])
    browser.goto(base + "/#/admin")
    wait_text(browser, "运营概览")
    c.check("电脑端后台保留 18 个模块侧栏", browser.eval_js("getComputedStyle(document.querySelector('.subnav')).display !== 'none' && document.querySelectorAll('.subnav-item').length === 18 && getComputedStyle(document.querySelector('.admin-mobile-picker')).display === 'none'"))


def run_delivery_download(c: Checker, browser: Browser, base: str, work_dir: Path, axe_source: str) -> None:
    c.section("真人验收：交付中心 / 真人验收脚本 / 一键交付包下载")
    browser.goto(base + "/#/delivery")
    wait_text(browser, "企业级项目交付")
    browser.wait_for("document.querySelectorAll('.delivery-stage').length === 5 && document.querySelectorAll('.delivery-check-row').length >= 6", 30)
    c.check("交付中心五步法渲染", browser.eval_js("document.querySelectorAll('.delivery-stage').length === 5 && document.body.innerText.includes('启动与范围确认')"))
    c.check("交付中心真人验收脚本渲染", browser.eval_js("!!document.querySelector('[data-testid=human-checks]') && document.querySelectorAll('[data-testid=human-checks] .delivery-check-row').length === 11"))
    c.check("交付中心真人验收脚本含真实手机待环境", browser.eval_js("document.querySelector('[data-testid=human-checks]').innerText.includes('真实手机与真实环境') && document.querySelector('[data-testid=human-checks]').innerText.includes('待环境')"))
    c.check("交付中心企业级决策引擎区块", browser.eval_js("!!document.querySelector('[data-testid=engine-delivery]') && document.querySelector('[data-testid=engine-delivery]').innerText.includes('企业级决策引擎') && document.querySelector('[data-testid=engine-delivery]').innerText.includes('/api/engine/decide')"))
    assert_axe(c, browser, axe_source, "delivery page")
    browser.screenshot("human-07-delivery-human-checks")

    download_dir = work_dir / "downloads"
    download_dir.mkdir(parents=True, exist_ok=True)
    try:
        browser.send("Page.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(download_dir)})
    except Exception:
        browser.send("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(download_dir)})
    real_click(browser, "[data-testid=delivery-download]")
    wait_toast(browser, "交付包已开始下载", 20)
    zip_path = wait_download(download_dir, 30)
    c.check("点击下载得到 zip 文件", zip_path is not None and zip_path.exists(), str(zip_path))
    if zip_path:
        with zipfile.ZipFile(zip_path) as zf:
            names = set(zf.namelist())
            expected = {"README.md", "01-项目计划.md", "02-验收清单.md", "03-演示脚本.md", "04-上线检查清单.md", "05-真人验收脚本.md", "06-企业级决策引擎.md", "config-pack.json", "manifest.json"}
            c.check("交付包包含 05 真人验收脚本", expected.issubset(names), str(names))
            c.check("交付包包含 06 企业级决策引擎", "06-企业级决策引擎.md" in names and "POST /api/engine/decide" in zf.read("06-企业级决策引擎.md").decode("utf-8", errors="ignore"), str(names))
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            c.check("交付包 manifest 版本 4.0.0", manifest.get("version") == "4.0.0" and len(manifest.get("files", [])) == 8, str(manifest)[:200])
            all_text = "\n".join(zf.read(n).decode("utf-8", errors="ignore") for n in names)
            c.check("交付包不含密钥", all(x not in all_text for x in ("sk-", "api_key", "password=", "LLM_API_KEY=")))


def run_mobile_and_pwa(c: Checker, browser: Browser, client: HttpClient, base: str, axe_source: str) -> None:
    c.section("真人验收：手机 390×844 / 底部导航 / PWA / 离线壳")
    browser.set_viewport(390, 844, mobile=True, scale=2)
    try:
        browser.goto(base + "/")
        wait_text(browser, "决策台")
        browser.wait_for("!!document.querySelector('[data-testid=decision-page]')", 20)
        c.check("手机 4.0 决策台无横向溢出", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        c.check("手机 4.0 顶部 3 入口", browser.eval_js("document.querySelectorAll('.dec-nav button').length === 3 && Array.from(document.querySelectorAll('.dec-nav button')).every(b => b.getBoundingClientRect().height >= 34)"))
        assert_axe(c, browser, axe_source, "mobile decision")
        browser.screenshot("human-21-mobile-decision")
        browser.goto(base + "/#/runs")
        wait_text(browser, "运行与校准")
        c.check("手机运行与校准无横向溢出", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        browser.goto(base + "/#/connect")
        wait_text(browser, "架构与接入")
        c.check("手机架构与接入无横向溢出", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        browser.screenshot("human-22-mobile-connect")

        browser.goto(base + "/#/search")
        wait_text(browser, "智问搜索")
        browser.wait_for("!!document.querySelector('.hot-label + .hot-chip:not(.hot-skeleton)')", 30)
        c.check("手机搜索无横向溢出", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        c.check("手机底部 5 项导航", browser.eval_js("getComputedStyle(document.querySelector('.mobile-tabbar')).display === 'flex' && document.querySelectorAll('.mobile-tabbar button').length === 5"))
        c.check("手机底部导航触控高度 >= 44", browser.eval_js("Array.from(document.querySelectorAll('.mobile-tabbar button')).every(b => b.getBoundingClientRect().height >= 44)"))
        c.check("手机语音按钮触控尺寸 >= 40", browser.eval_js("(() => { const b = document.querySelector('[data-testid=voice-search-btn]'); const r = b.getBoundingClientRect(); return r.width >= 40 && r.height >= 40; })()"))
        c.check("手机搜索首屏有常用入口", browser.eval_js("document.querySelectorAll('.quick-link-card').length === 4"))
        c.check("手机命令面板触发按钮为图标按钮", browser.eval_js("(() => { const b = document.querySelector('.command-trigger'); const r = b.getBoundingClientRect(); return getComputedStyle(b).display !== 'none' && r.width > 0 && r.width <= 64 && r.height >= 32 && document.documentElement.scrollWidth <= window.innerWidth + 2; })()"))
        assert_axe(c, browser, axe_source, "mobile search")
        browser.screenshot("human-08-mobile-search")
        real_click(browser, "[data-testid=command-trigger]")
        browser.wait_for("!!document.querySelector('[data-testid=command-palette]')", 10)
        c.check("手机命令面板可打开并聚焦输入框", browser.eval_js("document.querySelector('[data-testid=command-palette]').innerText.includes('工作区') && document.activeElement === document.querySelector('[data-testid=command-input]')"))
        press_key(browser, "Escape", "Escape", 27)
        browser.wait_for("!document.querySelector('[data-testid=command-palette]')", 10)
        c.check("手机 Esc 关闭命令面板", browser.eval_js("!document.querySelector('[data-testid=command-palette]')"))

        real_type(browser, ".search-box input", "西安市第一医院")
        press_key(browser, "Enter", "Enter", 13)
        browser.wait_for("document.querySelectorAll('.search-result-card').length >= 1 && document.querySelectorAll('.search-result-card mark.zw-hl').length >= 1 && !document.body.innerText.includes('正在搜索收录索引')", 30)
        c.check("手机搜索结果高亮查询词", browser.eval_js("Array.from(document.querySelectorAll('.search-result-title mark.zw-hl')).some(x => x.innerText === '西安市第一医院') && getComputedStyle(document.querySelector('.search-result-title mark.zw-hl')).backgroundColor !== 'rgba(0, 0, 0, 0)'"))
        c.check("手机结果页搜索框吸顶", browser.eval_js("getComputedStyle(document.querySelector('.search-results-search')).position === 'sticky' && document.querySelector('.search-results-search .search-box input').value === '西安市第一医院'"))
        c.check("手机结果卡操作按钮在视口内", browser.eval_js("(() => { const btns = Array.from(document.querySelectorAll('.search-result-actions button')); if (!btns.length) return false; return btns.every(b => { const r = b.getBoundingClientRect(); return r.width > 0 && r.left >= 0 && r.right <= window.innerWidth + 1; }); })()"))
        c.check("手机搜索结果无横向溢出", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        assert_axe(c, browser, axe_source, "mobile search results")
        browser.screenshot("human-16-mobile-search-results")

        real_click_text(browser, "问数", "document.querySelector('.mobile-tabbar')")
        wait_text(browser, "通用搜索与问数引擎")
        c.check("手机底部导航切到问数", browser.eval_js("location.hash.includes('/chat') && document.querySelector('.mobile-tabbar button.active')?.innerText.includes('问数')"))
        c.check("手机问数输入框不被底栏遮挡", browser.eval_js("(() => { const c = document.querySelector('.composer'); const t = document.querySelector('.mobile-tabbar'); return !!c && !!t && c.getBoundingClientRect().bottom <= t.getBoundingClientRect().top + 2; })()"))
        real_type(browser, ".composer textarea", "2026年各市的报警总数")
        press_key(browser, "Enter", "Enter", 13)
        browser.wait_for("Array.from(document.querySelectorAll('.ai-card')).some(x => x.innerText.includes('西安市'))", 45)
        c.check("手机问数可发送并返回结果", browser.eval_js("Array.from(document.querySelectorAll('.ai-card')).some(x => x.innerText.includes('西安市'))"))
        c.check("手机问数无横向溢出", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        c.check("手机问数输入提示精简", browser.eval_js("getComputedStyle(document.querySelector('.composer-hint .hint-mobile')).display !== 'none' && getComputedStyle(document.querySelector('.composer-hint .hint-desktop')).display === 'none'"))
        browser.screenshot("human-09-mobile-chat")

        real_click_text(browser, "文档", "document.querySelector('.mobile-tabbar')")
        wait_text(browser, "文档知识库")
        c.check("手机底部导航切到文档", browser.eval_js("location.hash.includes('/admin/documents') && document.querySelector('.mobile-tabbar button.active')?.innerText.includes('文档')"))
        c.check("手机文档页无横向溢出", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        c.check("手机后台用下拉选择器替代侧栏", browser.eval_js("getComputedStyle(document.querySelector('.admin-mobile-picker')).display !== 'none' && getComputedStyle(document.querySelector('.subnav')).display === 'none' && document.querySelectorAll('[data-testid=admin-mobile-nav] option').length === 18 && document.querySelector('[data-testid=admin-mobile-nav]').value === 'documents'"))
        browser.eval_js("(() => { const sel = document.querySelector('[data-testid=admin-mobile-nav]'); const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; setter.call(sel, 'overview'); sel.dispatchEvent(new Event('change', { bubbles: true })); })()")
        browser.wait_for("document.querySelector('[data-testid=admin-mobile-nav]').value === 'overview' && document.querySelector('.admin-content').innerText.includes('累计问数')", 20)
        c.check("手机后台下拉切换模块", browser.eval_js("document.querySelector('[data-testid=admin-mobile-nav]').value === 'overview' && document.querySelector('.admin-content').innerText.includes('累计问数') && document.querySelector('.mobile-tabbar button.active')?.innerText.includes('文档')"))
        browser.eval_js("(() => { const sel = document.querySelector('[data-testid=admin-mobile-nav]'); const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; setter.call(sel, 'documents'); sel.dispatchEvent(new Event('change', { bubbles: true })); })()")
        browser.wait_for("document.querySelector('[data-testid=admin-mobile-nav]').value === 'documents' && document.body.innerText.includes('文档知识库')", 20)
        browser.screenshot("human-17-mobile-admin")

        real_click_text(browser, "交付", "document.querySelector('.mobile-tabbar')")
        wait_text(browser, "企业级项目交付")
        browser.wait_for("document.querySelectorAll('.delivery-stage').length === 5", 30)
        c.check("手机底部导航切到交付", browser.eval_js("location.hash.includes('/delivery') && document.querySelector('.mobile-tabbar button.active')?.innerText.includes('交付')"))
        c.check("手机交付页无横向溢出", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        browser.screenshot("human-10-mobile-delivery")

        real_click_text(browser, "更多", "document.querySelector('.mobile-tabbar')")
        wait_text(browser, "企业级能力地图")
        c.check("手机底部导航切到更多", browser.eval_js("location.hash.includes('/more') && document.querySelector('.mobile-tabbar button.active')?.innerText.includes('更多')"))
        c.check("手机更多页无横向溢出", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        c.check("手机更多页有安装入口", browser.eval_js("!!document.querySelector('[data-testid=more-install-btn]')"))

        for route, marker in [
            ("/#/search", "智问搜索"), ("/#/engine", "企业级决策引擎"), ("/#/chat", "通用搜索与问数引擎"), ("/#/admin/documents", "文档知识库"),
            ("/#/delivery", "企业级项目交付"), ("/#/more", "企业级能力地图"), ("/#/engines", "可插拔检索架构"),
            ("/#/apis", "API 接入窗口"), ("/#/scenarios", "场景中心"), ("/#/submodules", "子模块中心"),
            ("/#/arch", "方案架构"), ("/#/actions", "写操作 Action 网关"), ("/#/jimu", "JimuReport"),
            ("/#/dashboard", "监管大屏"), ("/#/admin", "运营概览"),
        ]:
            browser.goto(base + route)
            wait_text(browser, marker, 30)
            time.sleep(0.4)
            c.check(f"手机无横向溢出：{route}", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        browser.goto(base + "/#/engine")
        wait_text(browser, "接入代码", 30)
        browser.wait_for("!!document.querySelector('[data-testid=engine-code]')", 15)
        c.check("手机引擎接入代码不出屏", browser.eval_js("document.querySelector('.engine-code').getBoundingClientRect().right <= window.innerWidth + 2 && document.documentElement.scrollWidth <= window.innerWidth + 2"))
        c.check("手机引擎四个代码 tab 可换行显示", browser.eval_js("(() => { const tabs = Array.from(document.querySelectorAll('.engine-code-tab')); return tabs.length === 4 && tabs.every(t => { const r = t.getBoundingClientRect(); return r.left >= 0 && r.right <= window.innerWidth + 1; }); })()"))
        browser.screenshot("human-18-mobile-engine")
    finally:
        browser.clear_viewport()

    c.section("真人验收：PWA / 离线壳 / 键盘 / 跳过导航")
    browser.goto(base + "/#/search")
    wait_text(browser, "智问搜索")
    c.check("PWA manifest 可访问", client.request("GET", "/manifest.webmanifest")[0] == 200)
    c.check("PWA 图标可访问", client.request("GET", "/icon-192.png")[0] == 200 and client.request("GET", "/icon-512.png")[0] == 200)
    c.check("PWA service worker 可访问", client.request("GET", "/sw.js")[0] == 200)
    browser.wait_for("!!navigator.serviceWorker && navigator.serviceWorker.getRegistrations().then(r => r.length >= 1)", 15)
    c.check("PWA service worker 已注册", browser.eval_js("navigator.serviceWorker.getRegistrations().then(r => r.length >= 1)"))
    browser.wait_for("caches.keys().then(keys => keys.includes('zhiwen-v4.0.0'))", 15)
    c.check("PWA 缓存版本 4.0.0", browser.eval_js("caches.keys().then(keys => keys.includes('zhiwen-v4.0.0'))"))
    c.check("PWA 离线壳已缓存", browser.eval_js("caches.match('/index.html').then(r => !!r)"))

    browser.eval_js("document.activeElement?.blur?.(); document.body.focus();")
    press_key(browser, "Tab", "Tab", 9)
    browser.wait_for("document.activeElement?.classList.contains('skip-link')", 5)
    c.check("Tab 首先聚焦跳过导航", browser.eval_js("document.activeElement?.classList.contains('skip-link')"))
    press_key(browser, "Enter", "Enter", 13)
    browser.wait_for("document.activeElement?.id === 'main-content'", 5)
    c.check("跳过导航把焦点移到主内容", browser.eval_js("document.activeElement?.id === 'main-content'"))
    press_key(browser, "/", "Slash", 191)
    browser.wait_for("document.activeElement === document.querySelector('.search-box input')", 5)
    c.check("按 / 聚焦搜索框", browser.eval_js("document.activeElement === document.querySelector('.search-box input')"))
    real_type(browser, ".search-box input", "西安")
    browser.wait_for("document.querySelectorAll('.search-suggest button').length >= 1", 15)
    press_key(browser, "Escape", "Escape", 27)
    browser.wait_for("!document.querySelector('.search-suggest')", 5)
    c.check("Esc 关闭搜索建议", browser.eval_js("!document.querySelector('.search-suggest')"))
    assert_axe(c, browser, axe_source, "search after keyboard")


def main() -> int:
    parser = argparse.ArgumentParser(description="ZhiWen human-like acceptance")
    parser.add_argument("--keep-temp", action="store_true")
    parser.add_argument("--screenshots-dir", default=str(ROOT / "data" / "human-screenshots"))
    args = parser.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    if not AXE_PATH.exists():
        print(f"axe-core not found at {AXE_PATH}; run `pnpm install` in frontend/")
        return 2
    axe_source = AXE_PATH.read_text(encoding="utf-8")
    data_dir = tempfile.mkdtemp(prefix="zhiwen_human_")
    work_dir = Path(tempfile.mkdtemp(prefix="zhiwen_human_work_"))
    c = Checker()
    server: Server | None = None
    browser: Browser | None = None
    try:
        server = Server(data_dir, env_extra={"ZHIWEN_ONLINE_SEARCH": "1"}).start()
        client = HttpClient(server.base)
        browser = Browser(Path(args.screenshots_dir))
        run_first_visit_and_search(c, browser, client, server.base, axe_source)
        run_decision_os(c, browser, server.base, axe_source)
        run_engine_page(c, browser, server.base, axe_source)
        run_judge_page(c, browser, server.base, axe_source)
        run_design_system(c, browser, server.base, axe_source)
        run_voice_and_chat(c, browser, client, server.base, axe_source)
        run_documents(c, browser, server.base, work_dir)
        run_admin_crud(c, browser, server.base, axe_source)
        run_ingest_packs_plugins_eval(c, browser, server.base, axe_source)
        run_delivery_download(c, browser, server.base, work_dir, axe_source)
        run_mobile_and_pwa(c, browser, client, server.base, axe_source)
    except Exception as exc:
        c.failed.append(("unexpected exception", repr(exc)))
        print(f"\nUNEXPECTED ERROR: {exc!r}")
        if server:
            print(server.log_tail())
    finally:
        if browser:
            browser.close()
        if server:
            server.stop()
        if args.keep_temp:
            print(f"\nTemp data kept at: {data_dir}\nWork dir kept at: {work_dir}")
        else:
            shutil.rmtree(data_dir, ignore_errors=True)
            shutil.rmtree(work_dir, ignore_errors=True)
    print("\n" + "=" * 60)
    print(f"Human acceptance summary: {c.passed} passed, {len(c.failed)} failed, {len(c.skipped)} skipped")
    if c.failed:
        for name, detail in c.failed:
            print(f"  FAILED: {name}  {detail}")
        return 1
    print("ALL HUMAN ACCEPTANCE CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
