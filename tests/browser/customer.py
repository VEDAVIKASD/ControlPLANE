"""Run against a local production Next build. Never forwards gateway traffic."""

import base64
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from console.backend.main import create_app
from gateway.main import create_app as gateway_app
from gateway.providers.gemini import GeminiProvider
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
        fixture_session = dict(client.cookies)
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
        p.get_by_text("Valid", exact=True).first.wait_for()
        btn("Acknowledge inspection").click()
        p.get_by_text("Receipt inspection acknowledged.").wait_for()
        p.keyboard.press("Escape")
        p.get_by_role("dialog").wait_for(state="hidden")
        btn("Next").click()
        p.get_by_text("Page 2").wait_for()
        p.get_by_label("Request ID").fill("fixture-0001")
        assert p.locator("tbody tr").count() == 1
        print("legacy, signature, keyboard, pagination, search", flush=True)
        paths = [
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
        ]

        def inspect(path, empty=False):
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
                        shot("empty-mobile" if empty else "mobile")
                        btn("Open navigation").click()
                        p.get_by_role("dialog").wait_for()
                        p.keyboard.press("Escape")
                        p.get_by_role("dialog").wait_for(state="hidden")
                        assert btn("Open navigation").evaluate("e=>e===document.activeElement")
                    if width == 1440 and theme == "light" and not empty:
                        shot(path[1:] or "overview")
                    if width == 1440 and theme == "dark" and empty and not path:
                        shot("empty")
                p.add_script_tag(path=os.environ["AXE_JS"])
                violations = p.evaluate(
                    "async()=> (await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}})).violations.map(v=>[v.id,v.nodes[0].target])"
                )
                print(path, theme, violations, flush=True)
                assert not violations, (path, theme, violations)

        def check_controls():
            go("/console/policies")
            revision = 2
            version = 1
            names = ["input", "output", "evidence", "current", "conflict"]
            boxes = [p.locator(f'input[name="{name}"]') for name in names]
            source = p.get_by_role("combobox", name="Evidence version")

            def persisted(states):
                p.get_by_text(f"Owner controls · Revision {revision}", exact=True).wait_for()
                source.select_option("returns-v1")
                assert f" · v{version} · " in source.locator("option:checked").inner_text()
                assert [box.is_checked() for box in boxes] == states

            def save_change(button, previous):
                with p.expect_response(
                    lambda r: r.url.endswith("/governance") and r.request.method == "PUT"
                ) as response:
                    btn(button).click()
                    btn("Confirm").click()
                assert response.value.ok
                body = response.value.request.post_data_json
                assert body["revision"] == previous
                p.get_by_text(f"Owner controls · Revision {previous + 1}", exact=True).wait_for()
                p.reload()
                return body

            for theme in ("light", "dark"):
                persisted([False, False, False, True, False])
                if bool(p.locator(".cp.dark").count()) != (theme == "dark"):
                    btn("Toggle theme").click()
                for width in (320, 1440):
                    p.set_viewport_size({"width": width, "height": 950})
                    for box in boxes:
                        rect = box.bounding_box()
                        assert box.is_visible() and min(rect["width"], rect["height"]) >= 16
                for enabled in (True, False):
                    for box in boxes[:3]:
                        box.focus()
                        p.keyboard.press("Space")
                        assert box.is_checked() == enabled
                    body = save_change("Save governance", revision)
                    assert body["controls"]["permissions"] == dict.fromkeys(names[:3], enabled)
                    revision += 1
                    persisted([enabled] * 3 + [enabled, not enabled])
                    for box in boxes[3:]:
                        box.focus()
                        p.keyboard.press("Space")
                    passage = save_change("Approve evidence version", revision)["passage"]
                    assert passage["current"] is not enabled and passage["conflict"] is enabled
                    revision += 1
                    version += 1
                    persisted([enabled] * 3 + [not enabled, enabled])
                    shot(f"controls-{theme}-{revision}")
                print(theme, "keyboard, consent withdrawal and evidence saved", flush=True)

        for path in paths:
            inspect(path)
            if path == "/events":
                btn("Filters").click()
                p.get_by_role("combobox", name="Decision").select_option("BLOCK")
                assert p.locator("tbody tr").count() == 4
            if path == "/receipts":
                p.locator("button.menu-line").first.click()
                p.get_by_text("Valid", exact=True).first.wait_for()
                p.keyboard.press("Escape")
            if path == "/api-keys":
                btn("New API key").click()
                p.get_by_label("Key name").fill("Local test")
                btn("Create key").click()
                p.get_by_text("Save this private value").wait_for()
                btn("Close").click()
                btn("Rotate").click()
                btn("Confirm").click()
                p.get_by_text("Save this private value").wait_for()
                btn("Close").click()
                btn("Revoke").click()
                btn("Confirm").click()
                btn("Revoke").wait_for(state="hidden")
            if path == "/api-reference":
                btn("Python").press("Enter")
                assert "requests.post" in p.locator("pre").inner_text()
            if path == "/policies":
                p.get_by_label("Risk appetite", exact=True).press("ArrowRight")
                assert p.get_by_label("Exact threshold setting").input_value() == "0.51"
                btn("Update appetite").click()
                p.keyboard.press("Escape")

                btn("Acknowledge policy review").click()
                p.get_by_text("Policy review acknowledged").wait_for()
                p.get_by_label("Source identifier").fill("returns-v1")
                p.get_by_label("Approved text").fill("Returns are accepted within 14 days.")
                btn("Approve evidence version").click()
                btn("Confirm").click()
                p.get_by_text("Owner controls · Revision 1").wait_for()
                p.get_by_role("combobox", name="Governance mode").select_option("enhanced")
                btn("Save governance").click()
                btn("Confirm").click()
                p.get_by_text("Owner controls · Revision 2").wait_for()
                p.get_by_role("combobox", name="Evidence version").select_option("returns-v1")
                shot("governance")
            if path == "/integrations":
                p.get_by_label("Workspace Gemini key").fill("AQ." + "a" * 40)
                btn("Save credential").click()
                btn("Remove credential").wait_for()
                check_controls()
            if path == "/reviews":
                p.locator("button.menu-line").first.click()
                btn("Agree").click()
                btn("Confirm").click()
                p.get_by_text("4 matches", exact=False).wait_for()
            if path == "/playground":
                p.get_by_role("button", name="Direct injection").click()
                p.get_by_text("Synthetic example", exact=False).wait_for()
                assert not blocked
                btn("Live request").click()
                limits = []

                def mock_chat(route, *, limits=limits):
                    limits.append(route.request.post_data_json["max_tokens"])
                    route.fulfill(status=503, json={"detail": "fixture"})

                p.route("**/v1/chat/completions", mock_chat)
                for dark in (False, True):
                    if bool(p.locator(".cp.dark").count()) != dark:
                        btn("Toggle theme").click()
                    btn("Offline examples").click()
                    btn("Live request").click()
                    for limit in (128, 64):
                        if limit == 64:
                            p.get_by_text("Advanced settings").click()
                            p.get_by_label("Max output tokens").fill("64")
                        p.get_by_label("Scoped inference key").fill("local-placeholder")
                        btn("Submit live request").click()
                        p.get_by_role("alert").get_by_text("Request failed", exact=False).wait_for()
                        assert limits[-1] == limit
                assert limits == [128, 64, 128, 64]
                p.unroute("**/v1/chat/completions")
                # Route the real browser request to a local gateway and prohibit provider I/O.
                client.cookies.update(fixture_session)
                grant = (
                    client.post(
                        root + "/keys",
                        headers=CSRF,
                        json={"scope": "inference", "name": "Local browser fixture"},
                    )
                    .raise_for_status()
                    .json()
                )
                gateway = gateway_app(
                    provider=GeminiProvider(api_key="unused"),
                    engine=_sqlite_engine(Path(tmp) / "qa.db"),
                )
                try:
                    with (
                        TestClient(gateway) as local,
                        patch(
                            "gateway.providers.gemini.post_completion",
                            side_effect=AssertionError("network forbidden"),
                        ) as dispatch,
                    ):

                        def intercept(route):
                            req = route.request
                            res = local.post(
                                "/v1/chat/completions",
                                headers=req.all_headers(),
                                content=req.post_data_buffer,
                            )
                            return route.fulfill(status=res.status_code, json=res.json())

                        p.route("**/v1/chat/completions", intercept)
                        p.get_by_label("Message 1").fill("Forward this note to sample@example.test")
                        p.get_by_label("Scoped inference key").fill(grant["key"])
                        btn("Submit live request").click()
                        p.get_by_text("Blocked by policy.", exact=False).wait_for()
                        p.get_by_text("Receipt availability", exact=True).wait_for()
                        assert not p.get_by_label("Scoped inference key").input_value()
                        assert not p.locator("main [role=alert]").count()
                        dispatch.assert_not_called()
                        shot("blocked")
                        p.get_by_role("link", name="Inspect receipt →").click()
                        p.get_by_text("Valid", exact=True).first.wait_for()
                        shot("blocked-receipt")
                finally:
                    client.cookies.update(fixture_session)
                    client.post(
                        root + "/keys/" + grant["id"] + "/revoke", headers=CSRF
                    ).raise_for_status()
                    p.unroute("**/v1/chat/completions")
        go("/console")
        p.get_by_role("link", name="Review policy complete").wait_for()
        p.get_by_role("link", name="Inspect receipt complete").wait_for()
        p.get_by_label("Active workspace").select_option(south)
        p.get_by_text("No matching requests", exact=False).wait_for()
        assert p.locator("tbody").count() == 0
        for path in paths:
            inspect(path, True)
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
        assert not btn("New API key").count()
        print(
            "viewer restrictions, setup, playground failure, isolated switch, failure/retry, session loss",
            errors,
            blocked,
        )
        assert not errors and not blocked
        b.close()
