import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright
import tempfile
from engine import Engine
from server import start_server
with tempfile.TemporaryDirectory() as d, sync_playwright() as p:
    server=start_server(Engine(d),port=49864)
    b=p.chromium.launch(channel="msedge",headless=True)
    page=b.new_page(viewport=dict(width=1366,height=768))
    page.set_default_timeout(3000)
    errors = []
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.on("console",lambda m:print(m.text[:140]) if m.type=="error" else None)
    page.goto("http://127.0.0.1:49864")
    page.wait_for_timeout(500)
    print(page.locator("body").inner_text()[:330])
    click=page.click
    click("#homePlan")
    page.fill("#taskName","Lunch")
    click("#saveTask")
    page.check("#blockList input")
    click("a[href='#calendar']:visible")
    click(".wday.today")
    click("#dayList button")
    page.fill("#starts","12:30")
    click("#saveTask")
    page.reload()
    page.wait_for_selector("#dayList button")
    assert page.is_checked("#dayList input")
    assert "12:30" in page.inner_text("#dayList")
    page.uncheck("#dayList input")
    page.wait_for_selector("#dayList input:enabled")
    click("#dayList button")
    click("#noTime")
    click("#saveTask")
    page.wait_for_selector("#dayList small:text('Anytime')")
    page.set_viewport_size(dict(width=375,height=812))
    for t in ["calendar","habits","reading","budget","garden","home","today"]:
        page.goto("http://127.0.0.1:49864/#"+t)
        page.wait_for_timeout(200)
        print(t,page.locator("main:visible").inner_text()[:45])
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), t
    assert not errors, errors
    b.close()
    server.shutdown()
    server.server_close()