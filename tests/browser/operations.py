"""Run the compiled staff UI through the isolated ASGI application with disposable TLS PG."""

import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import pyotp
import pytest
import zxingcpp
from PIL import Image
from playwright.sync_api import sync_playwright

from tests.browser.lifecycle_flow import exercise
from tests.lifecycle_lab import service
from tests.ops_lab import ADMIN, ORIGIN, lab

with (
    TemporaryDirectory() as tmp,
    pytest.MonkeyPatch.context() as mp,
    contextmanager(lab)(Path(tmp), mp) as env,
    service(mp, env) if os.getenv("LIFECYCLE_BROWSER") == "1" else nullcontext() as live,
):
    password = secrets.token_urlsafe(24)
    with sync_playwright() as playwright, ThreadPoolExecutor(1) as worker:
        browser = playwright.chromium.launch(
            executable_path=os.environ.get("CHROMIUM"),
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        p = browser.new_page()
        p.set_default_timeout(7000)
        errors = []
        calls = []
        external = []
        p.on("pageerror", lambda error: errors.append(type(error).__name__))

        def route(r):
            req = r.request
            if not req.url.startswith(ORIGIN + "/"):
                external.append(urlsplit(req.url).hostname)
                return r.abort()
            path = req.url[len(ORIGIN) :]
            calls.append((req.method, urlsplit(req.url).path))
            env.client.cookies.clear()
            resp = env.client.request(
                req.method, path, headers=req.all_headers(), content=req.post_data_buffer
            )
            headers = {
                k: v
                for k, v in resp.headers.items()
                if k not in {"transfer-encoding", "content-length", "content-encoding"}
            }
            return r.fulfill(status=resp.status_code, headers=headers, body=resp.content)

        p.route("**/*", route)
        p.add_init_script(path=os.environ["AXE_JS"])
        p.goto(ORIGIN + "/ops", wait_until="domcontentloaded")

        def button(name):
            return p.get_by_role("button", name=name, exact=True)

        def check(title):
            p.get_by_role("heading", name=title, exact=True).first.wait_for()
            for dark in (False, True):
                if bool(p.locator(".ops.dark").count()) != dark:
                    button("Toggle theme").click()
                    p.locator(".ops.dark" if dark else ".ops:not(.dark)").wait_for()
                for width in [320, 390, 768, 1024, 1440]:
                    p.set_viewport_size({"width": width, "height": 900})
                    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"), (
                        title,
                        width,
                    )
                violations = p.evaluate(
                    """async()=> (await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}})).violations.map(v=>[v.id,v.nodes[0].target])"""
                )
                assert not violations, (title, dark, violations)
            print(title, "passed", flush=True)

        check("Staff sign-in")
        button("Use activation or recovery code").focus()
        p.keyboard.press("Enter")
        check("Activate staff access")

        def activate(ticket):
            if ticket:
                p.get_by_label("Private activation").fill(ticket)
            else:
                count = len(calls)
                button("Generate private activation").click()
                digest = p.locator(".digest").inner_text()
                assert len(digest) == 64 and len(calls) == count
                worker.submit(env.issue, digest=digest).result()
            p.get_by_label("New password").fill(password)
            button("Set up MFA").click()
            check("Set up MFA")
            secret = p.locator(".ops-secret").inner_text()
            qr = p.get_by_role("img", name="Private authenticator setup QR code")
            image = Image.open(BytesIO(qr.screenshot())).convert("RGB")
            decoded = zxingcpp.read_barcode(image)
            assert decoded is not None
            otp = pyotp.parse_uri(decoded.text)
            if otp.secret != secret or otp.issuer != "ControlPlane Staff":
                raise AssertionError("Authenticator setup mismatch")
            p.get_by_label("Authenticator code").fill(otp.at(env.clock[0]))
            button("Verify and sign in").click()
            check("Overview")
            assert not p.locator(".ops-secret").count()
            return secret

        secret = activate(None)
        if live:
            p.get_by_role("heading", name="Platform operations").wait_for()
            button("Incidents").click()
            button("Open incident").click()
            check("Confirm open")
            p.get_by_label("Approval reference").fill("INC-12")
            p.get_by_label("I confirm this action").check()
            button("Confirm open").click()
            button("gateway · manual").click()
            for action in ("Acknowledge", "Resolve"):
                button(action).click()
                p.get_by_label("Approval reference").fill("INC-13")
                p.get_by_label("I confirm this action").check()
                button("Confirm " + action.lower()).click()
            p.get_by_text("gateway · resolved", exact=True).wait_for()
            check("Incident register")
            exercise(browser, p, button, check, live)
        assert not button("Check role restrictions").count()
        button("Staff access").click()
        check("Staff access")
        invitations = {}
        for role, tag in (
            ("viewer", "viewer-1215"),
            ("support", "support-1215b"),
            ("provisioning_admin", "provisioning-1215b"),
        ):
            address = f"qa-5a-{tag}@example.invalid"
            p.get_by_label("Work email").fill(address)
            p.get_by_label("Staff role").select_option(role)
            button("Review invitation").click()
            dialog = p.get_by_role("dialog")
            dialog.wait_for()
            p.keyboard.press("Escape")
            dialog.wait_for(state="hidden")
            button("Review invitation").click()
            p.get_by_label("Reason").select_option("access_review")
            p.get_by_label("Approval reference").fill("SEC-123")
            button("Confirm change").click()
            button("Done").wait_for()
            invitations[address] = dialog.locator("code").inner_text()
            button("Done").click()
            button(address).wait_for()
        if len(set(invitations.values())) != len(invitations):
            raise AssertionError("Expected distinct staff invitations")
        p.get_by_label("Search staff").fill("viewer")
        assert not button(ADMIN).count()
        button("qa-5a-viewer-1215@example.invalid").click()
        button("Suspend access").wait_for()
        button("Audit explorer").click()
        check("Audit explorer")
        p.get_by_label("Search loaded events").fill("SEC-123")
        p.locator("tbody button").first.click()
        p.get_by_text("Event digest", exact=True).wait_for()
        button("Account").click()
        check("Account")
        button("Sign out").click()
        env.clock[0] += 30
        p.get_by_label("Staff email").fill(ADMIN)
        p.get_by_label("Password", exact=True).fill(password)
        p.get_by_label("Authenticator code").fill(pyotp.TOTP(secret).at(env.clock[0]))
        button("Sign in").click()
        button("Sign out").click()
        for address, ticket in invitations.items():
            button("Use activation or recovery code").click()
            activate(ticket)
            p.get_by_text(address, exact=True).wait_for()
            assert bool(button("Customers").count()) == ("viewer" not in address)
            button("Check role restrictions").click()
            p.get_by_text(
                "Staff profile verified. Directory and audit each returned HTTP 403. Customer profile and events each returned HTTP 404."
            ).wait_for()
            assert calls[-6:] == [
                ("GET", "/api/" + path)
                for path in ("ops/me", "ops/staff", "ops/audit", "platform/me", "events", "ops/me")
            ]
            assert not button("Staff access").count() and not button("Audit explorer").count()
            button("Revoke this QA session and sign out").click()
            p.get_by_text("Session revoked. Staff profile returned HTTP 401.").wait_for()
            button("Sign in").wait_for()
        assert not errors and not external
        browser.close()
