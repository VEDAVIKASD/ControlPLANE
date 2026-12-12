"""Run against a local production Next build. Never forwards gateway traffic."""

import base64
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from console.backend.main import create_app
from ledger.db import init_models
from tests.integration.test_customer import seed
from tests.integration.test_gateway_roundtrip import _sqlite_engine
from tests.integration.test_platform import CSRF, PASSWORD, onboard

origin = "http://127.0.0.1:3145"
out = Path(os.environ.get("QA_OUTPUT", "/tmp/customer-shots"))
out.mkdir(exist_ok=True, parents=True)
os.environ.update(
    CONTROLPLANE_PROVIDER_ENCRYPTION_KEY=Fernet.generate_key().decode(),
    CONTROLPLANE_PLATFORM_ENABLED="1",
    CONTROLPLANE_RECEIPT_SIGNING_KEY=base64.b64encode(os.urandom(32)).decode(),
)
with TemporaryDirectory() as tmp, sync_playwright() as browser:
    app = create_app(engine=_sqlite_engine(Path(tmp) / "qa.db"))
    with TestClient(app) as client:
        client.portal.call(init_models, app.state.engine)
        tenant, _ = onboard(client, "owner@example.test", "North · Fixture")
        client.portal.call(seed, app, tenant, 21)
        south = client.post(
            "/api/platform/workspaces", headers=CSRF, json={"name": "South"}
        ).json()["id"]
        root = "/api/platform/workspaces/" + tenant
        invite = client.post(root + "/invitations", headers=CSRF, json={"role": "viewer"}).json()
        client.cookies.clear()
        onboard(client, "viewer@example.test", "Viewer")
        client.post(
            "/api/platform/invitations/redeem",
            headers=CSRF,
            json={"code": invite["invitation_code"]},
        ).raise_for_status()
        client.cookies.clear()
        b = browser.chromium.launch(
            executable_path=os.environ.get("CHROMIUM") or None,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        p = b.new_page()
        p.set_default_timeout(6000)
        blocked = []
        errors = []
        p.on("pageerror", lambda e: errors.append(type(e).__name__))

        def route(r):
            req = r.request
            if not req.url.startswith(origin + "/"):
                return r.abort()
            url = urlsplit(req.url)
            if url.path.startswith("/v1/"):
                blocked.append(url.path)
                return r.abort()
            if not url.path.startswith("/api/"):
                return r.continue_()
            client.cookies.clear()
            resp = client.request(
                req.method,
                url.path + ("?" + url.query if url.query else ""),
                headers=req.all_headers(),
                content=req.post_data_buffer,
            )
            return r.fulfill(status=resp.status_code, headers=dict(resp.headers), body=resp.content)

        p.route("**/*", route)

        def go(path):
            p.goto(origin + path, wait_until="domcontentloaded")

        def btn(name):
            return p.get_by_role("button", name=name, exact=True)

        def shot(name):
            p.screenshot(path=str(out / (name + ".png")), full_page=True)

        for status, code, expected in [
            (500, "unexpected", "temporarily unavailable"),
            (503, "preview_database_unconfigured", "needs a database connection"),
        ]:
            p.route(
                "**/api/platform/me",
                lambda r, *, status=status, code=code: r.fulfill(
                    status=status, json={"detail": "unsafe-fixture", "code": code}
                ),
            )
            go("/console")
            p.get_by_role("alert").get_by_text(expected, exact=False).wait_for()
            assert "unsafe-fixture" not in p.locator("body").inner_text()
            p.unroute("**/api/platform/me")
            btn("Retry").click()
            p.wait_for_url("**/login?**")
        go("/developer")
        p.wait_for_url("**/login?**")
        p.get_by_label("Work email").fill("owner@example.test")
        p.get_by_label("Password", exact=True).fill(PASSWORD)
        p.keyboard.press("Enter")
        p.wait_for_url("**/console*")
        p.get_by_label("Active workspace").select_option(tenant)
        p.get_by_text("Recent events").wait_for()
        print("sign in", flush=True)
        go("/app?request=fixture-0000")
        p.get_by_text("Ed25519 signature", exact=False).wait_for()
        p.get_by_text("Valid", exact=True).wait_for()
        btn("Acknowledge inspection").click()
        p.get_by_text("Receipt inspection acknowledged.").wait_for()
        p.keyboard.press("Escape")
        p.get_by_role("dialog").wait_for(state="hidden")
        btn("Next").click()
        p.get_by_text("Page 2").wait_for()
        p.get_by_label("Request ID").fill("fixture-0001")
        assert p.locator("tbody tr").count() == 1
        print("legacy, signature, keyboard, pagination, search", flush=True)
        for path in [
            "",
            "/events",
            "/receipts",
            "/policies",
            "/reviews",
            "/usage",
            "/team",
            "/settings",
            "/api-keys",
            "/integrations",
            "/playground",
            "/api-reference",
        ]:
            go("/console" + path)
            p.locator("main section").first.wait_for()
            p.locator(".skel").first.wait_for(state="hidden")
            for theme in ["light", "dark"]:
                if bool(p.locator(".cp.dark").count()) != (theme == "dark"):
                    btn("Toggle theme").click()
                for width in [320, 390, 768, 1024, 1440]:
                    p.set_viewport_size({"width": width, "height": 950})
                    assert p.evaluate(
                        "document.documentElement.scrollWidth<=innerWidth && document.querySelector('main').scrollWidth<=document.querySelector('main').clientWidth"
                    ), (path, width, theme)
                    if width == 390 and path == "" and theme == "dark":
                        shot("mobile")
                        btn("Open navigation").click()
                        p.get_by_role("dialog").wait_for()
                        p.keyboard.press("Escape")
                        p.get_by_role("dialog").wait_for(state="hidden")
                        assert btn("Open navigation").evaluate("e=>e===document.activeElement")
                    if width == 1440 and (path, theme) in [
                        ("", "light"),
                        ("/events", "dark"),
                        ("/reviews", "light"),
                        ("/integrations", "light"),
                        ("/playground", "dark"),
                        ("/policies", "light"),
                        ("/usage", "dark"),
                    ]:
                        shot(path[1:] or "overview")
                p.add_script_tag(path=os.environ["AXE_JS"])
                print(
                    path,
                    theme,
                    p.evaluate(
                        "async()=> (await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}})).violations.map(v=>[v.id,v.nodes[0].target])"
                    ),
                    flush=True,
                )
            if path == "/policies":
                btn("Acknowledge policy review").click()
                p.get_by_text("Policy review acknowledged").wait_for()
            if path == "/integrations":
                p.get_by_label("Workspace Gemini key").fill("AQ." + "a" * 40)
                btn("Save credential").click()
                btn("Remove credential").wait_for()
            if path == "/reviews":
                p.locator("tbody button").first.click()
                btn("Agree").click()
                btn("Confirm").click()
                p.get_by_text("4 matches", exact=False).wait_for()
            if path == "/playground":
                btn("View offline example").click()
                p.get_by_text("Synthetic example", exact=False).wait_for()
                p.route(
                    "**/v1/chat/completions",
                    lambda r: r.fulfill(status=503, json={"detail": "fixture"}),
                )
                p.get_by_label("Scoped inference key").fill("local-placeholder")
                btn("Submit live request").click()
                p.get_by_role("alert").get_by_text("Request failed", exact=False).wait_for()
                p.unroute("**/v1/chat/completions")
        go("/console")
        p.get_by_role("link", name="Review policy complete").wait_for()
        p.get_by_role("link", name="Inspect receipt complete").wait_for()
        p.get_by_label("Active workspace").select_option(south)
        p.get_by_text("No matching requests", exact=False).wait_for()
        assert p.locator("tbody").count() == 0
        p.route("**/activity", lambda r: r.abort())
        go("/console/events")
        btn("Retry").wait_for()
        p.unroute("**/activity")
        btn("Retry").click()
        p.get_by_text("No matching requests", exact=False).wait_for()
        p.context.clear_cookies()
        btn("Refresh").click()
        p.wait_for_url("**/login?**")
        go("/login?next=/console/api-keys")
        p.get_by_label("Work email").fill("viewer@example.test")
        p.get_by_label("Password", exact=True).fill(PASSWORD)
        p.keyboard.press("Enter")
        p.get_by_label("Active workspace").select_option(tenant)
        go("/console/api-keys")
        p.get_by_text("Read-only access").wait_for()
        assert not btn("Create key").count()
        print(
            "viewer restrictions, setup, playground failure, isolated switch, failure/retry, session loss",
            errors,
            blocked,
        )
        assert not errors and not blocked
        b.close()
