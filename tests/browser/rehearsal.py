"""Run against the disposable Linux demo. The local app creates its own test key."""

import os
import secrets
import signal
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import Error as BrowserError
from playwright.sync_api import sync_playwright

from demo.rehearsal import EMAIL

BASE = "http://127.0.0.1:3145"


def check(page, password):
    page.set_default_timeout(45000)
    requests = []
    page.on("request", lambda req: requests.append(req.url) if "/api/" in req.url else None)
    page.goto(BASE + "/login")
    page.get_by_role("link", name="View synthetic demo without signing in").click()
    page.get_by_text("Governance overview", exact=True).wait_for()
    for width in [390, 1320]:
        page.set_viewport_size({"width": width, "height": 850})
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        assert page.locator(".cp-brand").bounding_box()["x"] >= 0
        assert not requests
    page.get_by_role("link", name="Gateway demo").click()
    page.get_by_text("Run synthetic request", exact=True).wait_for()
    for name, expected in [
        ("Customer support", "ALLOW"),
        ("Retrieved document", "BLOCK"),
        ("Password reset", "MODIFY"),
        ("Refund conflict", "ESCALATE"),
    ]:
        page.get_by_role("button", name=name, exact=True).last.click()
        with page.expect_response("**/api/gateway/chat") as response:
            page.get_by_text("Run synthetic request", exact=True).click()
        meta = response.value.json()["controlplane"]
        print(name, meta["decision"], meta["provider_calls"], meta["handler_ms"], flush=True)
        assert meta["decision"] == expected
        page.get_by_text("Record persisted. The hash chain", exact=False).wait_for()
        if expected == "ESCALATE":
            assert "90 days" not in page.locator("#gateway-demo").inner_text()
    page.get_by_text("View audit receipt", exact=True).click()
    page.get_by_text("Verified", exact=True).wait_for()
    page.reload()
    page.get_by_text("Verified", exact=True).wait_for()
    page.goto(BASE + "/console")
    page.wait_for_url("**/login?**")
    page.get_by_label("Work email").fill(EMAIL)
    page.get_by_label("Password", exact=True).fill(password)
    page.keyboard.press("Enter")
    page.get_by_text("Recent events").wait_for()
    page.goto(BASE + "/console/events?request=synthetic-0000")
    page.get_by_text("Valid", exact=True).first.wait_for()
    page.goto(BASE + "/console/integrations")
    page.get_by_text("Provider connections are disabled", exact=False).wait_for()
    assert not page.locator("input[name=api_key]").count()
    page.goto(BASE + "/console/playground")
    page.get_by_text("Synthetic example", exact=True).wait_for()
    assert not page.get_by_text("Live request", exact=True).count()
    print("Receipt refresh, sign-in, local verification and offline boundaries passed")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        secret = secrets.token_urlsafe(24)
        proc = subprocess.Popen(
            [
                sys.executable,
                "-c",
                "from demo.rehearsal import run;import sys;from pathlib import Path;run(Path(sys.argv[1]),input())",
                str(Path(tmp) / "demo.db"),
            ],
            stdin=subprocess.PIPE,
            start_new_session=True,
            text=True,
        )
        try:
            proc.stdin.write(secret + "\n")
            proc.stdin.close()
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
                page = browser.new_page(reduced_motion="reduce")
                for _ in range(60):
                    assert proc.poll() is None
                    try:
                        if page.request.get(BASE + "/login").ok:
                            break
                    except BrowserError:
                        time.sleep(0.5)
                else:
                    raise RuntimeError("Demo did not start")
                check(page, secret)
                browser.close()
        finally:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=15)
