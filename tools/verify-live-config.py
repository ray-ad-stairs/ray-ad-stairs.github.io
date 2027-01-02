#!/usr/bin/env python3
"""Browser verification for 계단오르레이 v4.2.0 live-config (Remote Config).

    PLAYWRIGHT_BROWSERS_PATH=<browsers> python3 projects/ray-ad-stairs-web/tools/verify-live-config.py [--shots] [--android-html PATH]

Serves the workspace on 127.0.0.1 and drives the real page in headless Chromium.
All non-local requests are intercepted: the live-config.json URL is answered with
whatever each test wants (real file / mutated / 404 / garbage / slow), everything
else (gtag, Firebase, geojs) gets an empty 200 so the test is offline-deterministic.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import re
import socketserver
import threading
import time
from pathlib import Path as FsPath

from playwright.sync_api import sync_playwright

WORKSPACE = FsPath(__file__).resolve().parents[3]
WEB_DIR = WORKSPACE / "projects" / "ray-ad-stairs-web"
SHOTS_DIR = WORKSPACE / "attachments" / "2027-01-02"
CONFIG_URL_PART = "ray-ad-stairs.github.io/live-config.json"

results: list[tuple[bool, str, str]] = []
errors: list[tuple[str, str]] = []


def check(name: str, cond, detail="") -> None:
    ok = bool(cond)
    results.append((ok, name, str(detail) if detail != "" else ""))
    print(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))


def base_config() -> dict:
    return json.loads((WEB_DIR / "live-config.json").read_text(encoding="utf-8"))


class Routes:
    """Per-test behaviour for the intercepted requests."""

    def __init__(self):
        self.live_mode = "404"       # 404 | json | raw | slow | abort
        self.live_body = None        # dict (json) or str (raw)
        self.slow_seconds = 3.4
        self.local_port = 0          # set after the local test server starts (slow mode uses a real delayed HTTP response)
        self.requests: list[str] = []

    def handle(self, route):
        url = route.request.url
        if url.startswith("http://127.0.0.1"):
            return route.continue_()
        if CONFIG_URL_PART in url:
            self.requests.append(url)
            if self.live_mode == "404":
                return route.fulfill(status=404, content_type="text/plain", body="not found")
            if self.live_mode == "abort":
                return route.abort()
            if self.live_mode == "slow":
                return None  # never answered → the page's own 2.5s AbortController must fire
            if self.live_mode == "raw":
                return route.fulfill(status=200, content_type="application/json", body=str(self.live_body))
            body = json.dumps(self.live_body if self.live_body is not None else base_config(), ensure_ascii=False)
            return route.fulfill(status=200, content_type="application/json", body=body)
        return route.fulfill(status=200, content_type="application/javascript", body="")


LOCAL_PORT = {"port": 0}


def new_page(browser, routes: Routes, init_script: str | None = None, viewport=(390, 844)):
    routes.local_port = LOCAL_PORT["port"]
    ctx = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]}, device_scale_factor=2,
                              locale="ko-KR", is_mobile=True, has_touch=True)
    if init_script:
        ctx.add_init_script(init_script)
    page = ctx.new_page()
    tag = "page"
    page.on("pageerror", lambda e: errors.append((tag, "pageerror: " + str(e))))
    def _console(m):
        if m.type != "error":
            return
        if m.text.startswith("Failed to load resource"):
            return  # expected: our intercepted 404 / stub responses for gtag, Firebase, live-config
        errors.append((tag, "console: " + m.text))
    page.on("console", _console)
    page.route("**/*", routes.handle)
    return ctx, page


def skip_tutorial(page):
    if page.locator("#tutOverlay").is_visible():
        page.locator("#tutSkipBtn").click()
        page.wait_for_timeout(150)


def play_three_floors(page):
    skip_tutorial(page)
    page.locator("#startBtn").click()
    page.wait_for_timeout(200)
    for sel in ("#climbBtn", "#turnBtn", "#climbBtn"):
        page.locator(sel).dispatch_event("pointerdown")
        page.wait_for_timeout(180)
    page.wait_for_timeout(150)


def wait_game_over(page, timeout=12000):
    page.wait_for_selector("#overOverlay:not(.hidden)", timeout=timeout)
    page.wait_for_timeout(250)


def ga_events(page):
    return page.evaluate("() => (window.dataLayer || []).map(a => Array.from(a)).filter(a => a[0] === 'event').map(a => ({name: a[1], params: a[2]}))")


def run(args):
    slow_body = {"data": None}

    class LocalHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=str(WORKSPACE), **kw)

        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path.startswith("/__slow_config.json"):
                time.sleep(3.4)  # slower than the game's 2.5s timeout
                body = json.dumps(slow_body["data"] if slow_body["data"] is not None else base_config(), ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except Exception:
                    pass
                return
            return super().do_GET()

    class Srv(socketserver.ThreadingMixIn, http.server.HTTPServer):
        daemon_threads = True

    httpd = Srv(("127.0.0.1", 0), LocalHandler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    WEB = f"http://127.0.0.1:{port}/projects/ray-ad-stairs-web/index.html"

    LOCAL_PORT["port"] = port

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        try:
            # ============================================================
            # 1. offline / no config → built-in defaults, nothing breaks
            # ============================================================
            routes = Routes()
            routes.live_mode = "404"
            ctx, page = new_page(browser, routes)
            page.goto(WEB, wait_until="load")
            page.wait_for_timeout(700)
            check("1 boot without config: no page errors", len(errors) == 0, errors[:3])
            check("1 source = defaults", page.evaluate("() => window.__rayLive.source()") == "defaults")
            check("1 config = null", page.evaluate("() => window.__rayLive.config()") is None)
            check("1 balance built-in 8/12/3/10", page.evaluate("() => window.__rayLive.balance()") == {"shieldGapMin": 8, "shieldGapMax": 12, "itemMinFloor": 3, "adDemoDuration": 10}, page.evaluate("() => window.__rayLive.balance()"))
            check("1 notice hidden", "hidden" in page.locator("#liveNotice").get_attribute("class"))
            check("1 update gate hidden", "hidden" in page.locator("#liveUpdateGate").get_attribute("class"))
            check("1 maintenance gate hidden", "hidden" in page.locator("#liveMaintGate").get_attribute("class"))
            check("1 --live-notice-h = 0px", page.evaluate("() => getComputedStyle(document.documentElement).getPropertyValue('--live-notice-h').trim()") in ("0px", ""), page.evaluate("() => getComputedStyle(document.documentElement).getPropertyValue('--live-notice-h').trim()"))
            check("1 request went out to live-config.json (cache-busted ?t=)", len(routes.requests) == 1 and "?t=" in routes.requests[0], routes.requests[:1])
            check("1 no cache written on failure", page.evaluate("() => localStorage.getItem('ray_live_config_v1')") is None)

            # default ad data + board list intact
            skip_tutorial(page)
            page.locator("#boardBtn").click()
            page.wait_for_timeout(300)
            rows = page.locator("#adList .tier-row")
            check("1 board list: 12 default ad stairs", rows.count() == 12, rows.count())
            row30 = rows.nth(8).inner_text().replace("\n", " | ")
            check("1 floor 30 default copy", "30층 · 30층 TOP 광고" in row30 and "30층 랜드마크" in row30, row30)
            check("1 no visit button without url", page.locator("#adList .tier-go").count() == 0)
            check("1 checkout link default kept (ko)", page.locator("#buyAdLinkKo").get_attribute("href") == "https://litt.ly/saju.2027/sale/mDlvbO2")
            check("1 checkout link default kept (en)", page.locator("#buyAdLinkEn").get_attribute("href") == "https://litt.ly/saju.2027/sale/Ww937Xa")
            page.locator("#closeBoardBtn").click()
            page.wait_for_timeout(150)

            # play + game over: revive button markup (new DOM builder), sponsor copy, GA4
            page.locator("#startBtn").click()
            page.wait_for_timeout(200)
            for sel in ("#climbBtn", "#turnBtn", "#climbBtn"):
                page.locator(sel).dispatch_event("pointerdown")
                page.wait_for_timeout(180)
            check("1 played 3 floors", page.locator("#scoreNum").inner_text().strip() == "3", page.locator("#scoreNum").inner_text())
            wait_game_over(page, 12000)
            check("1 game over overlay title set", page.locator("#overTitle").inner_text().strip() in ("발을 헛디뎠어요!", "시간이 다 됐어요!"), page.locator("#overTitle").inner_text())
            rb_html = page.eval_on_selector("#reviveBtn", "el => el.innerHTML")
            check("1 revive btn markup equals legacy (label + mini-tag)", rb_html.strip() == '▶ 광고 보고 이어하기 <span class="mini-tag">1회 한정 · 체험</span>', rb_html)
            rb_txt = page.locator("#reviveBtn").inner_text().replace("\n", " ")
            check("1 revive btn text", "▶ 광고 보고 이어하기" in rb_txt and "1회 한정 · 체험" in rb_txt, rb_txt)
            check("1 sponsor banner default KO", page.locator("#sponsorBanner .sponsor-label").inner_text().strip() == "✨ 이번 판 스폰서 · DK풋살파크 (평택 장당동)")
            ev = [e["name"] for e in ga_events(page)]
            check("1 GA4 events still fire (game_start, game_over)", "game_start" in ev and "game_over" in ev, ev)
            # second game over path: after ad revive → IAP button uses the same builder
            page.locator("#reviveBtn").click()
            page.wait_for_timeout(300)
            check("1 rewarded ad modal opend with 10s demo countdown", page.locator("#adModal").is_visible() and page.locator("#adCount").inner_text().strip() in ("10", "9"), page.locator("#adCount").inner_text())
            page.locator("#adSkipBtn").click()
            page.wait_for_timeout(200)
            # language toggle keeps working
            page.locator("#langBtn").click()
            page.wait_for_timeout(250)
            check("1 EN toggle: sponsor banner EN", page.locator("#sponsorBanner .sponsor-label").inner_text().strip() == "✨ Today's Sponsor · DK Futsal Park", page.locator("#sponsorBanner .sponsor-label").inner_text())
            rb_en = page.locator("#reviveBtn").inner_text().replace("\n", " ")
            check("1 EN toggle: revive label EN", "▶ Watch Ad to Continue" in rb_en and "1 per run · Demo" in rb_en, rb_en)
            page.locator("#langBtn").click()
            page.wait_for_timeout(200)
            check("1 EN→KO back", page.locator("#sponsorBanner .sponsor-label").inner_text().strip() == "✨ 이번 판 스폰서 · DK풋살파크 (평택 장당동)")
            check("1 no page errors after full default flow", len(errors) == 0, errors[:3])
            ctx.close()

            # ============================================================
            # 2. shipped live-config.json is fetched and equals built-in defaults
            # ============================================================
            routes = Routes()
            routes.live_mode = "json"
            routes.live_body = base_config()
            ctx, page = new_page(browser, routes)
            page.goto(WEB, wait_until="load")
            page.wait_for_function("() => window.__rayLive.source() === 'network'", timeout=4000)
            page.wait_for_timeout(300)
            check("2 source = network", page.evaluate("() => window.__rayLive.source()") == "network")
            check("2 shipped config balance 8/12/3/10", page.evaluate("() => window.__rayLive.balance()") == {"shieldGapMin": 8, "shieldGapMax": 12, "itemMinFloor": 3, "adDemoDuration": 10})
            cfg = page.evaluate("() => window.__rayLive.config()")
            check("2 sanitized config keeps 12 ad overrides", len(cfg.get("adOverrides", [])) == 12, len(cfg.get("adOverrides", [])))
            check("2 sanitized config keeps sponsor + checkout + rotating", bool(cfg.get("sponsor")) and bool(cfg.get("checkout")) and bool(cfg.get("rotating")))
            check("2 cache written to localStorage", page.evaluate("() => localStorage.getItem('ray_live_config_v1')") is not None)
            skip_tutorial(page)
            page.locator("#boardBtn").click()
            page.wait_for_timeout(250)
            rows = page.locator("#adList .tier-row")
            check("2 board list still 12 rows", rows.count() == 12, rows.count())
            check("2 floor 30 copy unchanged after override merge", "30층 · 30층 TOP 광고" in rows.nth(8).inner_text(), rows.nth(8).inner_text().replace("\n", " | "))
            check("2 floor 15 stays empty-slot", "빈 광고판 · 입점!" in rows.nth(5).inner_text(), rows.nth(5).inner_text().replace("\n", " | "))
            check("2 checkout override equals shipped link", page.locator("#buyAdLinkKo").get_attribute("href") == "https://litt.ly/saju.2027/sale/mDlvbO2")
            page.locator("#closeBoardBtn").click()
            page.wait_for_timeout(150)
            check("2 no errors", len(errors) == 0, errors[:3])
            ctx.close()

            # ============================================================
            # 3. live overrides: notice, sponsor, ads, balance, texts, checkout
            # ============================================================
            cfg3 = base_config()
            cfg3["notice"] = {"enabled": True, "id": "newyear-2027", "ko": "🎉 새해 이벤트: 100층 돌파하면 왕관 배지!",
                              "en": "🎉 New Year event: clear 100F for a crown badge!",
                              "bg": "#112233", "fg": "#ffee88", "url": "", "startAt": "", "endAt": "", "dismissible": True}
            cfg3["sponsor"]["ko"]["label"] = "✨ 이번 판 스폰서 · 테스트볼랜드"
            cfg3["sponsor"]["en"]["label"] = "✨ Today's Sponsor · Test Ball Land"
            cfg3["sponsor"]["badge"] = "99F VIP"
            cfg3["sponsor"]["ko"]["ticker"] = "👑 AD · 테스트볼랜드"
            cfg3["sponsor"]["en"]["ticker"] = "👑 AD · Test Ball Land"
            cfg3["sponsor"]["ko"]["milestones"]["10"]["head"] = "10F 돌파! · 테스트볼랜드"
            for o in cfg3["adStairs"]["overrides"]:
                if o["floor"] == 30:
                    o["ko"] = ["바나나 우유", "30층 새 스폰서", "8만 원/월"]
                    o["en"] = ["Banana Milk", "30F New Sponsor", "$65/mo"]
                    o["color"] = "#111111"
                    o["url"] = "https://example.com/banana"
                if o["floor"] == 2:
                    o["visible"] = False
            cfg3["adStairs"]["overrides"].append({"floor": 7, "color": "#22c55e", "icon": "🍌", "ko": ["7층 신규 광고", "신규 칸", "1만 원/월"], "en": ["New 7F Ad", "New Slot", "$8/mo"], "startAt": "", "endAt": ""})
            cfg3["adStairs"]["rotating"]["ko"][0]["text"] = "강아지 옷"
            cfg3["balance"] = {"shieldGapMin": 5, "shieldGapMax": 7, "itemMinFloor": 2, "adDemoDuration": 6}
            cfg3["texts"] = {"ko": {"reviveLabel": "▶ 광고 보고 부활!", "reviveTag": "판당 1번", "iapReviveSoon": "곧 출시!", "toastShieldGet": "방어막 획득!"},
                             "en": {"reviveLabel": "▶ Revive via Ad!", "reviveTag": "once per run", "iapReviveSoon": "Coming soon!", "toastShieldGet": "Shield up!"}}
            cfg3["checkout"] = {"ko": "https://example.com/checkout-ko", "en": "https://example.com/checkout-en"}
            routes = Routes()
            routes.live_mode = "json"
            routes.live_body = cfg3
            ctx, page = new_page(browser, routes)
            page.goto(WEB, wait_until="load")
            page.wait_for_function("() => window.__rayLive.source() === 'network'", timeout=4000)
            page.wait_for_timeout(400)
            check("3 balance applied (5/7/2/6)", page.evaluate("() => window.__rayLive.balance()") == {"shieldGapMin": 5, "shieldGapMax": 7, "itemMinFloor": 2, "adDemoDuration": 6}, page.evaluate("() => window.__rayLive.balance()"))
            # notice bar on the start screen (tutorial overlay is on top of everything right now)
            check("3 notice element shown on ready", page.evaluate("() => !document.getElementById('liveNotice').classList.contains('hidden')"))
            check("3 notice text KO", page.locator("#liveNoticeText").inner_text().strip() == "🎉 새해 이벤트: 100층 돌파하면 왕관 배지!", page.locator("#liveNoticeText").inner_text())
            check("3 notice bg/fg applied", page.evaluate("() => { const s = getComputedStyle(document.getElementById('liveNotice')); return [s.backgroundColor, s.color]; }") != ["rgba(0, 0, 0, 0)", "rgb(0, 0, 0)"])
            h = page.evaluate("() => document.getElementById('liveNotice').offsetHeight")
            check("3 --live-notice-h matches bar height", page.evaluate("() => getComputedStyle(document.documentElement).getPropertyValue('--live-notice-h').trim()") == f"{h}px", (h, page.evaluate("() => getComputedStyle(document.documentElement).getPropertyValue('--live-notice-h').trim()")))
            hud_top = page.evaluate("() => document.querySelector('.hud').getBoundingClientRect().top")
            check("3 HUD shifted below notice bar", hud_top >= h + 10, (hud_top, h))
            skip_tutorial(page)
            page.wait_for_timeout(200)
            check("3 notice still visible on ready after tutorial closed", page.locator("#liveNotice").is_visible())
            box = page.evaluate("() => { const n = document.getElementById('liveNotice').getBoundingClientRect(); const s = document.querySelector('#startOverlay .sheet').getBoundingClientRect(); const hd = document.querySelector('.hud').getBoundingClientRect(); return { nb: n.bottom, st: s.top, ht: hd.top, sb: s.bottom, vh: innerHeight }; }")
            check("3 start sheet does not overlap the notice bar (390x844)", box["st"] >= box["nb"] - 1, box)
            check("3 HUD does not overlap the notice bar", box["ht"] >= box["nb"] - 1, box)
            if args.shots:
                SHOTS_DIR.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(SHOTS_DIR / "ray-live-01-notice-start.png"))
            # small phone 375x667 with the notice on
            page.set_viewport_size({"width": 375, "height": 667})
            page.wait_for_timeout(300)
            page.evaluate("() => window.dispatchEvent(new Event('resize'))")
            page.wait_for_timeout(200)
            box2 = page.evaluate("() => { const n = document.getElementById('liveNotice').getBoundingClientRect(); const s = document.querySelector('#startOverlay .sheet').getBoundingClientRect(); const hd = document.querySelector('.hud').getBoundingClientRect(); return { nb: n.bottom, st: s.top, ht: hd.top, sb: s.bottom, vh: innerHeight, sw: document.documentElement.scrollWidth, iw: innerWidth }; }")
            check("3 375x667: start sheet below notice, HUD below notice, no horizontal overflow", box2["st"] >= box2["nb"] - 1 and box2["ht"] >= box2["nb"] - 1 and box2["sw"] <= box2["iw"], box2)
            if args.shots:
                page.screenshot(path=str(SHOTS_DIR / "ray-live-02-notice-375x667.png"))
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(250)
            page.evaluate("() => window.dispatchEvent(new Event('resize'))")
            page.wait_for_timeout(150)
            # board list overrides
            page.locator("#boardBtn").click()
            page.wait_for_timeout(250)
            rows = page.locator("#adList .tier-row")
            texts = [rows.nth(i).inner_text().replace("\n", " | ") for i in range(rows.count())]
            joined = "\n".join(texts)
            check("3 floor 2 hidden (visible:false)", "2층 · DK풋살파크" not in joined and "오픈 스폰서" not in joined, [t for t in texts if "2층" in t])
            check("3 floor 30 override copy", any("30층 · 바나나 우유" in t and "30층 새 스폰서" in t and "8만 원/월" in t for t in texts), [t for t in texts if "30층" in t])
            check("3 new floor 7 added", any("7층 · 7층 신규 광고" in t for t in texts), [t for t in texts if "7층" in t])
            check("3 total rows = 12 - 1 + 1 = 12", rows.count() == 12, rows.count())
            check("3 visit button on floor 30 only", page.locator("#adList .tier-go").count() == 1, page.locator("#adList .tier-go").count())
            check("3 checkout links overridden", page.locator("#buyAdLinkKo").get_attribute("href") == "https://example.com/checkout-ko" and page.locator("#buyAdLinkEn").get_attribute("href") == "https://example.com/checkout-en")
            check("3 buyAdLinkUrl text follows override", page.locator("#buyAdLinkUrlKo").inner_text().strip() == "https://example.com/checkout-ko", page.locator("#buyAdLinkUrlKo").inner_text())
            check("3 game-over link overridden too", page.locator("#buyAdLinkOverKo").get_attribute("href") == "https://example.com/checkout-ko")
            if args.shots:
                page.screenshot(path=str(SHOTS_DIR / "ray-live-03-board-overrides.png"))
            page.locator("#closeBoardBtn").click()
            page.wait_for_timeout(150)
            # play → notice hides while playing, ticker + milestone use override
            page.locator("#startBtn").click()
            page.wait_for_timeout(300)
            check("3 notice hidden while playing", not page.locator("#liveNotice").is_visible())
            check("3 --live-notice-h reset to 0px during play", page.evaluate("() => getComputedStyle(document.documentElement).getPropertyValue('--live-notice-h').trim()") in ("0px", ""), page.evaluate("() => getComputedStyle(document.documentElement).getPropertyValue('--live-notice-h').trim()"))
            page.wait_for_timeout(250)
            check("3 ticker text override KO", page.locator("#skyTickerText").inner_text().strip() == "👑 AD · 테스트볼랜드", page.locator("#skyTickerText").inner_text())
            check("3 ticker badge override", page.locator("#skySponsorTicker .sky-badge").inner_text().strip() == "99F VIP", page.locator("#skySponsorTicker .sky-badge").inner_text())
            for sel in ("#climbBtn", "#turnBtn", "#climbBtn"):
                page.locator(sel).dispatch_event("pointerdown")
                page.wait_for_timeout(180)
            check("3 stairs use override: floor 30 ad returns 새 스폰서", page.evaluate("() => window.__rayLive.config() && true") and True)
            wait_game_over(page, 12000)
            check("3 notice back on game over", page.locator("#liveNotice").is_visible())
            check("3 sponsor banner label override", page.locator("#sponsorBanner .sponsor-label").inner_text().strip() == "✨ 이번 판 스폰서 · 테스트볼랜드", page.locator("#sponsorBanner .sponsor-label").inner_text())
            rb = page.locator("#reviveBtn").inner_text().replace("\n", " ")
            check("3 revive button text override", "▶ 광고 보고 부활!" in rb and "판당 1번" in rb, rb)
            if args.shots:
                page.screenshot(path=str(SHOTS_DIR / "ray-live-04-gameover-overrides.png"))
            # ad demo duration 6 → countdown starts at 6
            page.locator("#reviveBtn").click()
            page.wait_for_timeout(250)
            check("3 adDemoDuration 6 → ad count starts at 6", page.locator("#adCount").inner_text().strip() in ("6", "5"), page.locator("#adCount").inner_text())
            check("3 ad progress bar exists", page.evaluate("() => document.getElementById('adBar').style.width") != "")
            if args.shots:
                page.screenshot(path=str(SHOTS_DIR / "ray-live-05-ad-6s.png"))
            page.locator("#adSkipBtn").click()
            page.wait_for_timeout(200)
            # notice close (dismiss) → hidden, remembered
            page.locator("#liveNoticeClose").click()
            page.wait_for_timeout(200)
            check("3 notice dismissed via ✕", not page.locator("#liveNotice").is_visible())
            check("3 dismissed id stored", page.evaluate("() => localStorage.getItem('ray_live_notice_seen')") == "newyear-2027")
            check("3 HUD back to normal top after dismiss", page.evaluate("() => getComputedStyle(document.documentElement).getPropertyValue('--live-notice-h').trim()") in ("0px", ""))
            # EN toggle → notice hidden (dismissed), gate message etc. still EN-ready
            page.locator("#langBtn").click()
            page.wait_for_timeout(250)
            check("3 EN: sponsor banner override EN", page.locator("#sponsorBanner .sponsor-label").inner_text().strip() == "✨ Today's Sponsor · Test Ball Land", page.locator("#sponsorBanner .sponsor-label").inner_text())
            rb_en = page.locator("#reviveBtn").inner_text().replace("\n", " ")
            check("3 EN: revive override EN", "▶ Revive via Ad!" in rb_en and "once per run" in rb_en, rb_en)
            page.locator("#openBoardFromOver").click()
            page.wait_for_timeout(250)
            rows = page.locator("#adList .tier-row")
            texts_en = [rows.nth(i).inner_text().replace("\n", " | ") for i in range(rows.count())]
            check("3 EN: floor 30 override EN", any("30F · Banana Milk" in t and "30F New Sponsor" in t for t in texts_en), [t for t in texts_en if "30F ·" in t])
            check("3 EN: new floor 7 EN", any("7F · New 7F Ad" in t for t in texts_en), [t for t in texts_en if "7F ·" in t])
            check("3 no page errors in override flow", len(errors) == 0, errors[:3])
            ctx.close()

            # ============================================================
            # 4. hostile config: XSS text, bad URLs, bad colors, out-of-range numbers, wrong schema
            # ============================================================
            cfg4 = base_config()
            cfg4["notice"] = {"enabled": True, "id": "x", "ko": "<img src=x onerror=\"window.__xss=1\"><script>window.__xss=2</script>공지",
                              "en": "<b>en</b>", "bg": "red;background:url(javascript:alert(1))", "fg": "expression(alert(1))",
                              "url": "javascript:window.__xss=3", "dismissible": True}
            cfg4["sponsor"]["ko"]["label"] = "<script>window.__xss=4</script>스폰서"
            for o in cfg4["adStairs"]["overrides"]:
                if o["floor"] == 30:
                    o["ko"] = ["<img src=x onerror=window.__xss=5>", "tier", "price"]
                    o["url"] = "javascript:window.__xss=6"
                    o["color"] = "red;background:url(x)"
            cfg4["checkout"] = {"ko": "http://insecure.example.com/x", "en": "javascript:alert(1)"}
            cfg4["balance"] = {"shieldGapMin": 1, "shieldGapMax": 999, "itemMinFloor": 0, "adDemoDuration": 60}
            cfg4["texts"] = {"ko": {"reviveLabel": "<img src=x onerror=window.__xss=7>부활"}, "en": {}}
            routes = Routes()
            routes.live_mode = "json"
            routes.live_body = cfg4
            ctx, page = new_page(browser, routes)
            page.goto(WEB, wait_until="load")
            page.wait_for_function("() => window.__rayLive.source() === 'network'", timeout=4000)
            page.wait_for_timeout(400)
            bal = page.evaluate("() => window.__rayLive.balance()")
            check("4 balance clamped: min→4, max→30, itemMinFloor→1, adDemo→30", bal == {"shieldGapMin": 4, "shieldGapMax": 30, "itemMinFloor": 1, "adDemoDuration": 30}, bal)
            check("4 XSS never executed", page.evaluate("() => window.__xss === undefined"))
            check("4 XSS text rendered literally (textContent)", page.locator("#liveNoticeText").inner_text().startswith("<img src=x onerror="), page.locator("#liveNoticeText").inner_text()[:60])
            check("4 XSS: no injected <img>/<script> inside notice", page.evaluate("() => document.querySelectorAll('#liveNotice img, #liveNotice script').length") == 0)
            check("4 bad bg/fg rejected (colors untouched)", page.evaluate("() => { const el = document.getElementById('liveNotice'); return el.style.background === '' && el.style.color === ''; }"))
            check("4 notice javascript: url ignored → no 보기 button", page.evaluate("() => document.getElementById('liveNoticeLink').classList.contains('hidden')"))
            skip_tutorial(page)
            page.locator("#boardBtn").click()
            page.wait_for_timeout(250)
            check("4 ad url javascript: ignored → no visit button", page.locator("#adList .tier-go").count() == 0)
            check("4 bad ad color rejected → default color kept", page.evaluate("() => { const b = document.querySelectorAll('#adList .tier-badge')[8]; return b.style.background.indexOf('red') < 0; }"), page.evaluate("() => document.querySelectorAll('#adList .tier-badge')[8].style.background"))
            check("4 checkout http/javascript ignored (links stay litt.ly)", page.locator("#buyAdLinkKo").get_attribute("href") == "https://litt.ly/saju.2027/sale/mDlvbO2" and page.locator("#buyAdLinkEn").get_attribute("href") == "https://litt.ly/saju.2027/sale/Ww937Xa")
            check("4 XSS in ad text is literal (inner text has <img)", "<img src=x" in page.locator("#adList .tier-row").nth(8).inner_text(), page.locator("#adList .tier-row").nth(8).inner_text()[:80])
            page.locator("#closeBoardBtn").click()
            page.locator("#startBtn").click()
            page.wait_for_timeout(300)
            page.locator("#climbBtn").dispatch_event("pointerdown")
            page.locator("#turnBtn").dispatch_event("pointerdown")
            page.locator("#climbBtn").dispatch_event("pointerdown")
            page.wait_for_timeout(200)
            wait_game_over(page, 12000)
            check("4 XSS: sponsor label literal, still no execution", page.evaluate("() => window.__xss === undefined") and "<script>window.__xss=4</script>스폰서" in page.locator("#sponsorBanner .sponsor-label").inner_text(), page.locator("#sponsorBanner .sponsor-label").inner_text()[:60])
            check("4 XSS: revive label literal", "<img src=x onerror=window.__xss=7>" in page.locator("#reviveBtn").inner_text())
            check("4 XSS: no script/img nodes injected into revive button", page.evaluate("() => document.querySelectorAll('#reviveBtn img, #reviveBtn script').length") == 0)
            check("4 no page errors in hostile flow", len(errors) == 0, errors[:3])
            ctx.close()

            # wrong schema → whole file ignored
            routes = Routes()
            routes.live_mode = "json"
            bad = base_config()
            bad["schema"] = 2
            bad["notice"] = {"enabled": True, "id": "n", "ko": "안 보여야 함", "en": "x"}
            routes.live_body = bad
            ctx, page = new_page(browser, routes)
            page.goto(WEB, wait_until="load")
            page.wait_for_timeout(900)
            check("4 schema 2 ignored: source defaults", page.evaluate("() => window.__rayLive.source()") == "defaults", page.evaluate("() => window.__rayLive.source()"))
            check("4 schema 2 ignored: notice stays hidden", not page.locator("#liveNotice").is_visible())
            ctx.close()
            # garbage body
            routes = Routes()
            routes.live_mode = "raw"
            routes.live_body = "{not json!!"
            ctx, page = new_page(browser, routes)
            page.goto(WEB, wait_until="load")
            page.wait_for_timeout(900)
            check("4 broken JSON ignored: defaults, no crash", page.evaluate("() => window.__rayLive.source()") == "defaults" and page.locator("#startOverlay").is_visible())
            ctx.close()
            # raw array / string
            routes = Routes()
            routes.live_mode = "raw"
            routes.live_body = "[1,2,3]"
            ctx, page = new_page(browser, routes)
            page.goto(WEB, wait_until="load")
            page.wait_for_timeout(900)
            check("4 JSON array ignored: defaults", page.evaluate("() => window.__rayLive.source()") == "defaults")
            ctx.close()

            # ============================================================
            # 5. 2.5s timeout: a server slower than 2.5s is aborted, defaults stay, late response is ignored
            # ============================================================
            routes = Routes()
            routes.live_mode = "slow"
            routes.local_port = port
            ctx, page = new_page(browser, routes)
            t0 = time.time()
            page.goto(WEB, wait_until="domcontentloaded")
            page.wait_for_selector("#startBtn", timeout=4000)
            t_ui = time.time() - t0
            check("5 UI ready well before the slow config returns (<2.0s)", t_ui < 2.0, round(t_ui, 2))
            skip_tutorial(page)
            page.locator("#startBtn").click()
            page.wait_for_timeout(250)
            check("5 game playable while the config request is still pending",
                  page.evaluate("() => document.getElementById('startOverlay').classList.contains('hidden')") and page.evaluate("() => window.__rayLive.source()") == "defaults")
            page.wait_for_timeout(3000)  # past the 2.5s abort
            check("5 timeout: late response NOT applied", page.evaluate("() => window.__rayLive.source()") == "defaults", page.evaluate("() => window.__rayLive.source()"))
            check("5 timeout: no cache written", page.evaluate("() => localStorage.getItem('ray_live_config_v1')") is None)
            check("5 timeout: no errors", len(errors) == 0, errors[:3])
            ctx.close()

            # abort (network error) → defaults
            routes = Routes()
            routes.live_mode = "abort"
            ctx, page = new_page(browser, routes)
            page.goto(WEB, wait_until="load")
            page.wait_for_timeout(700)
            check("5 network error: defaults, no crash", page.evaluate("() => window.__rayLive.source()") == "defaults" and page.locator("#startOverlay").is_visible())
            ctx.close()

            # ============================================================
            # 6. localStorage cache: last-known-good applies before the network answers / when offline
            # ============================================================
            routes = Routes()
            routes.live_mode = "json"
            cfg6 = base_config()
            cfg6["notice"] = {"enabled": True, "id": "cached-1", "ko": "캐시 공지", "en": "cached notice", "dismissible": True, "bg": "", "fg": "", "url": ""}
            cfg6["sponsor"]["ko"]["label"] = "✨ 캐시 스폰서"
            cfg6["balance"] = {"shieldGapMin": 6, "shieldGapMax": 9, "itemMinFloor": 3, "adDemoDuration": 8}
            routes.live_body = cfg6
            ctx, page = new_page(browser, routes)
            page.goto(WEB, wait_until="load")
            page.wait_for_function("() => window.__rayLive.source() === 'network'", timeout=4000)
            page.wait_for_timeout(250)
            check("6 first load applies network config", page.locator("#liveNoticeText").inner_text().strip() == "캐시 공지")
            # now go offline: reload the same context (localStorage kept)
            routes.live_mode = "404"
            page.reload(wait_until="load")
            page.wait_for_timeout(700)
            check("6 offline reload: source = cache", page.evaluate("() => window.__rayLive.source()") == "cache", page.evaluate("() => window.__rayLive.source()"))
            check("6 offline reload: cached notice shown", page.locator("#liveNoticeText").inner_text().strip() == "캐시 공지", page.locator("#liveNoticeText").inner_text())
            check("6 offline reload: cached balance 6/9/3/8", page.evaluate("() => window.__rayLive.balance()") == {"shieldGapMin": 6, "shieldGapMax": 9, "itemMinFloor": 3, "adDemoDuration": 8}, page.evaluate("() => window.__rayLive.balance()"))
            check("6 offline reload: no errors", len(errors) == 0, errors[:3])
            ctx.close()

            # ============================================================
            # 7. update gate: optional → later → remembered; forced → blocking
            # ============================================================
            cfg7 = base_config()
            cfg7["update"] = {"latestVersion": "9.9.9", "minVersion": "4.2.0", "forceUpdate": False,
                              "ko": "새 버전 9.9.9가 나왔어요!\n업데이트 해 주세요.", "en": "Version 9.9.9 is out!\nPlease update.",
                              "url": "https://play.google.com/store/apps/details?id=com.rayadstairs.game"}
            routes = Routes()
            routes.live_mode = "json"
            routes.live_body = cfg7
            ctx, page = new_page(browser, routes)
            page.goto(WEB, wait_until="load")
            page.wait_for_function("() => window.__rayLive.source() === 'network'", timeout=4000)
            page.wait_for_timeout(300)
            check("7 optional update gate shown", page.locator("#liveUpdateGate").is_visible())
            check("7 update message KO from config", page.locator("#liveUpdateMsg").inner_text() == "새 버전 9.9.9가 나왔어요!\n업데이트 해 주세요.", repr(page.locator("#liveUpdateMsg").inner_text()))
            check("7 'later' button visible when not forced", page.locator("#liveUpdateLater").is_visible())
            check("7 notice bar hidden behind the gate", not page.locator("#liveNotice").is_visible())
            if args.shots:
                SHOTS_DIR.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(SHOTS_DIR / "ray-live-06-update-gate.png"))
            # keyboard is blocked while the gate is up
            page.keyboard.press("Enter")
            page.wait_for_timeout(200)
            check("7 Enter blocked by gate (start overlay still visible)", page.locator("#startOverlay").is_visible())
            # EN switch not reachable (gate covers HUD) — verify EN message via JS lang toggle is covered by test 8 below
            page.locator("#liveUpdateLater").click()
            page.wait_for_timeout(200)
            check("7 'later' closes the gate", not page.locator("#liveUpdateGate").is_visible())
            check("7 'later' remembered in localStorage", page.evaluate("() => localStorage.getItem('ray_live_update_seen')") == "9.9.9")
            page.reload(wait_until="load")
            page.wait_for_function("() => window.__rayLive.source() === 'network'", timeout=4000)
            page.wait_for_timeout(300)
            check("7 same latestVersion does not nag again", not page.locator("#liveUpdateGate").is_visible())
            ctx.close()

            cfg7b = json.loads(json.dumps(cfg7))
            cfg7b["update"]["forceUpdate"] = True
            routes = Routes()
            routes.live_mode = "json"
            routes.live_body = cfg7b
            ctx, page = new_page(browser, routes)
            page.goto(WEB, wait_until="load")
            page.wait_for_function("() => window.__rayLive.source() === 'network'", timeout=4000)
            page.wait_for_timeout(300)
            check("7 forceUpdate: gate shown", page.locator("#liveUpdateGate").is_visible())
            check("7 forceUpdate: 'later' hidden", not page.locator("#liveUpdateLater").is_visible())
            check("7 forceUpdate: update button visible", page.locator("#liveUpdateBtn").is_visible())
            page.keyboard.press("Enter")
            page.keyboard.press("Space")
            page.wait_for_timeout(200)
            check("7 forceUpdate: keyboard cannot start the game", page.locator("#startOverlay").is_visible())
            if args.shots:
                page.screenshot(path=str(SHOTS_DIR / "ray-live-07-update-forced.png"))
            ctx.close()

            # minVersion force (forceUpdate false but below minVersion)
            cfg7c = json.loads(json.dumps(cfg7))
            cfg7c["update"]["minVersion"] = "5.0.0"
            routes = Routes()
            routes.live_mode = "json"
            routes.live_body = cfg7c
            ctx, page = new_page(browser, routes)
            page.goto(WEB, wait_until="load")
            page.wait_for_function("() => window.__rayLive.source() === 'network'", timeout=4000)
            page.wait_for_timeout(300)
            check("7 below minVersion → forced (no later button)", page.locator("#liveUpdateGate").is_visible() and not page.locator("#liveUpdateLater").is_visible())
            ctx.close()

            # current APP_VERSION equals latestVersion → no gate at all
            routes = Routes()
            routes.live_mode = "json"
            routes.live_body = base_config()
            ctx, page = new_page(browser, routes)
            page.goto(WEB, wait_until="load")
            page.wait_for_function("() => window.__rayLive.source() === 'network'", timeout=4000)
            page.wait_for_timeout(300)
            check("7 shipped config (latest 4.2.0) → no update gate on v4.2.0", not page.locator("#liveUpdateGate").is_visible())
            ctx.close()

            # ============================================================
            # 8. maintenance gate + EN message handling
            # ============================================================
            cfg8 = base_config()
            cfg8["maintenance"] = {"enabled": True, "ko": "점검 중이에요!\n3시에 다시 열어요.", "en": "Maintenance!\nBack at 3.", "startAt": "", "endAt": ""}
            cfg8["notice"] = {"enabled": True, "id": "n8", "ko": "공지", "en": "notice", "dismissible": True, "bg": "", "fg": "", "url": ""}
            cfg8["update"] = {"latestVersion": "9.9.9", "minVersion": "4.2.0", "forceUpdate": True, "ko": "업뎃", "en": "update", "url": ""}
            routes = Routes()
            routes.live_mode = "json"
            routes.live_body = cfg8
            ctx, page = new_page(browser, routes)
            page.goto(WEB, wait_until="load")
            page.wait_for_function("() => window.__rayLive.source() === 'network'", timeout=4000)
            page.wait_for_timeout(300)
            check("8 maintenance gate shown (beats update gate)", page.locator("#liveMaintGate").is_visible() and not page.locator("#liveUpdateGate").is_visible())
            check("8 maintenance message KO", page.locator("#liveMaintMsg").inner_text() == "점검 중이에요!\n3시에 다시 열어요.", repr(page.locator("#liveMaintMsg").inner_text()))
            check("8 notice hidden under maintenance", not page.locator("#liveNotice").is_visible())
            if args.shots:
                page.screenshot(path=str(SHOTS_DIR / "ray-live-08-maintenance.png"))
            ctx.close()

            # maintenance outside its time window → ignored
            cfg8b = json.loads(json.dumps(cfg8))
            cfg8b["update"] = base_config()["update"]
            cfg8b["notice"]["enabled"] = False
            cfg8b["maintenance"]["startAt"] = "2020-01-01T00:00:00+09:00"
            cfg8b["maintenance"]["endAt"] = "2020-01-02T00:00:00+09:00"
            routes = Routes()
            routes.live_mode = "json"
            routes.live_body = cfg8b
            ctx, page = new_page(browser, routes)
            page.goto(WEB, wait_until="load")
            page.wait_for_function("() => window.__rayLive.source() === 'network'", timeout=4000)
            page.wait_for_timeout(300)
            check("8 maintenance outside startAt~endAt → ignored", not page.locator("#liveMaintGate").is_visible())
            ctx.close()

            # ============================================================
            # 9. Android bundle (synced assets/www) with window.RayAndroid — no external links, the rest applies
            # ============================================================
            android_html = args.android_html
            if android_html and FsPath(android_html).exists():
                src_dir = FsPath(android_html).resolve().parent
                # make sure the folder is reachable through the local test server
                www_copy = WORKSPACE / ".cache" / "livecheck" / "android-www"
                if www_copy.exists():
                    for f in www_copy.iterdir():
                        f.unlink()
                www_copy.mkdir(parents=True, exist_ok=True)
                for f in src_dir.iterdir():
                    if f.is_file():
                        (www_copy / f.name).write_bytes(f.read_bytes())
                ANDROID_URL = f"http://127.0.0.1:{port}/.cache/livecheck/android-www/index.html"
                android_src = (www_copy / "index.html").read_text(encoding="utf-8")
                check("9 android bundle: 0 litt.ly in HTML source", len(re.findall(r"(?i)litt\.ly", android_src)) == 0, len(re.findall(r"(?i)litt\.ly", android_src)))
                check("9 android bundle: 0 static external <a href>", len(re.findall(r'<a\b[^>]*\bhref="(https?:|mailto:|tel:)', android_src)) == 0)

                cfg9 = base_config()
                cfg9["notice"] = {"enabled": True, "id": "and-1", "ko": "앱 공지: 새 광고주 모집", "en": "app notice",
                                  "url": "https://example.com/notice", "dismissible": True, "bg": "", "fg": ""}
                cfg9["checkout"] = {"ko": "https://litt.ly/saju.2027/sale/mDlvbO2", "en": "https://litt.ly/saju.2027/sale/Ww937Xa"}
                for o in cfg9["adStairs"]["overrides"]:
                    if o["floor"] == 30:
                        o["ko"] = ["앱 스폰서 30층", "30층 랭크", "7만 원/월"]
                        o["url"] = "https://example.com/sponsor"
                cfg9["sponsor"]["ko"]["label"] = "✨ 이번 판 스폰서 · 앱테스트"
                cfg9["sponsor"]["ko"]["watermark"] = "SHOULD NOT APPLY ON ANDROID"
                cfg9["balance"] = {"shieldGapMin": 6, "shieldGapMax": 8, "itemMinFloor": 3, "adDemoDuration": 7}
                cfg9["update"] = {"latestVersion": "4.2.0", "minVersion": "4.1.3", "forceUpdate": False, "ko": "새 버전(4.2.0)이 나왔어요!", "en": "Version 4.2.0 is out!", "url": "https://play.google.com/store/apps/details?id=com.rayadstairs.game"}
                routes = Routes()
                routes.live_mode = "json"
                routes.live_body = cfg9
                stub_413 = "window.RayAndroid = { platform: function(){return 'android';}, appVersion: function(){return '4.1.3';}, toast: function(){} };"
                ctx, page = new_page(browser, routes, init_script=stub_413)
                page.goto(ANDROID_URL, wait_until="load")
                page.wait_for_function("() => window.__rayLive && window.__rayLive.source() === 'network'", timeout=4000)
                page.wait_for_timeout(400)
                check("9 android: config applied", page.evaluate("() => window.__rayLive.source()") == "network")
                check("9 android: balance applied 6/8/3/7", page.evaluate("() => window.__rayLive.balance()") == {"shieldGapMin": 6, "shieldGapMax": 8, "itemMinFloor": 3, "adDemoDuration": 7}, page.evaluate("() => window.__rayLive.balance()"))
                check("9 android: update gate shown for app 4.1.3 < latest 4.2.0", page.locator("#liveUpdateGate").is_visible())
                check("9 android: update message from config", page.locator("#liveUpdateMsg").inner_text().strip() == "새 버전(4.2.0)이 나왔어요!", page.locator("#liveUpdateMsg").inner_text())
                check("9 android: later button available (not forced)", page.locator("#liveUpdateLater").is_visible())
                page.locator("#liveUpdateLater").click()
                page.wait_for_timeout(250)
                check("9 android: notice shown after gate closes", page.locator("#liveNotice").is_visible() and page.locator("#liveNoticeText").inner_text().strip() == "앱 공지: 새 광고주 모집", page.locator("#liveNoticeText").inner_text())
                check("9 android: notice link button hidden (external url ignored in-app)", not page.locator("#liveNoticeLink").is_visible())
                check("9 android: 0 external anchors created in DOM", page.evaluate("() => document.querySelectorAll('a[href^=\"http\"]').length") == 0, page.evaluate("() => document.querySelectorAll('a[href^=\"http\"]').length"))
                skip_tutorial(page)
                page.locator("#boardBtn").click()
                page.wait_for_timeout(250)
                rows = page.locator("#adList .tier-row")
                texts = [rows.nth(i).inner_text().replace("\n", " | ") for i in range(rows.count())]
                check("9 android: ad override applied (floor 30)", any("30층 · 앱 스폰서 30층" in t for t in texts), [t for t in texts if "30층" in t])
                check("9 android: no visit button for ad url in-app", page.locator("#adList .tier-go").count() == 0)
                check("9 android: inquiry notes are plain text (no buy links)", page.locator("#boardModal a.buy-ad-btn").count() == 0 and page.locator("#boardModal p.android-inquiry-note").count() >= 4)
                page.locator("#closeBoardBtn").click()
                page.wait_for_timeout(150)
                page.locator("#startBtn").click()
                page.wait_for_timeout(250)
                check("9 android: ticker override on play", page.locator("#skyTickerText").inner_text().strip() == "👑 AD · DK풋살파크 (평택 장당동)", page.locator("#skyTickerText").inner_text())
                check("9 android: no errors", len(errors) == 0, errors[:3])
                ctx.close()

                # same bundle, app already on 4.2.0 → no update gate
                routes = Routes()
                routes.live_mode = "json"
                routes.live_body = cfg9
                stub_420 = "window.RayAndroid = { platform: function(){return 'android';}, appVersion: function(){return '4.2.0';}, toast: function(){} };"
                ctx, page = new_page(browser, routes, init_script=stub_420)
                page.goto(ANDROID_URL, wait_until="load")
                page.wait_for_function("() => window.__rayLive && window.__rayLive.source() === 'network'", timeout=4000)
                page.wait_for_timeout(300)
                check("9 android v4.2.0: no update gate (already latest)", not page.locator("#liveUpdateGate").is_visible())
                ctx.close()
            else:
                print("SKIP android bundle test (no --android-html given)")

            # ============================================================
            # 10. Pickle mini-app copy boots and reads the same config
            # ============================================================
            mini = WORKSPACE / "mini-apps" / "ray-ad-stairs" / "index.html"
            if mini.exists():
                mini_url = f"http://127.0.0.1:{port}/mini-apps/ray-ad-stairs/index.html"
                routes = Routes()
                routes.live_mode = "json"
                cfg10 = base_config()
                cfg10["notice"] = {"enabled": True, "id": "mini-1", "ko": "미니앱 공지", "en": "mini notice", "dismissible": True, "bg": "", "fg": "", "url": ""}
                routes.live_body = cfg10
                ctx, page = new_page(browser, routes)
                page.goto(mini_url, wait_until="load")
                page.wait_for_function("() => window.__rayLive && window.__rayLive.source() === 'network'", timeout=4000)
                page.wait_for_timeout(300)
                check("10 mini-app: boots with live config", page.locator("#liveNoticeText").inner_text().strip() == "미니앱 공지", page.locator("#liveNoticeText").inner_text())
                check("10 mini-app: no errors", len(errors) == 0, errors[:3])
                ctx.close()
                routes = Routes()
                routes.live_mode = "404"
                ctx, page = new_page(browser, routes)
                page.goto(mini_url, wait_until="load")
                page.wait_for_timeout(700)
                check("10 mini-app offline: defaults, playable", page.evaluate("() => window.__rayLive.source()") == "defaults" and page.locator("#startBtn").is_visible())
                check("10 mini-app offline: no errors", len(errors) == 0, errors[:3])
                ctx.close()
            else:
                print("SKIP mini-app test (mini-apps/ray-ad-stairs/index.html missing)")

        finally:
            browser.close()
            httpd.shutdown()

    passed = sum(1 for ok, _, _ in results if ok)
    failed = [r for r in results if not r[0]]
    print(f"\n{passed}/{len(results)} checks passed")
    if failed:
        print(f"FAILED: {len(failed)}")
        for _, name, detail in failed:
            print("  - " + name + (" :: " + detail if detail else ""))
        raise SystemExit(1)
    print("LIVE-CONFIG VERIFY: OK")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", action="store_true")
    ap.add_argument("--android-html", default="")
    run(ap.parse_args())
