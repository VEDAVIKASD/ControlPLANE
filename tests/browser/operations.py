"""Run the production Next build on loopback port 3145. Use disposable local PG only."""

import os
import secrets
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import httpx
import pyotp
import pytest
from playwright.sync_api import sync_playwright

from tests.ops_lab import ADMIN, ORIGIN, lab

with (
    TemporaryDirectory() as tmp,
    pytest.MonkeyPatch.context() as mp,
    contextmanager(lab)(Path(tmp), mp) as env,
):
    invitation = env.issue()
    password = secrets.token_urlsafe(24)
    with sync_playwright() as playwright, httpx.Client(trust_env=False) as web:
        browser = playwright.chromium.launch(
            executable_path=os.environ.get("CHROMIUM"),
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        p = browser.new_page()
        p.set_default_timeout(7000)
        errors = []
        p.on("pageerror", lambda error: errors.append(type(error).__name__))

        def route(r):
            req = r.request
            if not req.url.startswith(ORIGIN + "/"):
                return r.abort()
            path = req.url[len(ORIGIN) :]
            if urlsplit(req.url).path.startswith("/api/ops/"):
                env.client.cookies.clear()
                resp = env.client.request(
                    req.method, path, headers=req.all_headers(), content=req.post_data_buffer
                )
            elif path == "/ops" or path.startswith("/_next/"):
                resp = web.get("http://127.0.0.1:3145" + path)
            else:
                return r.abort()
            headers = {
                k: v
                for k, v in resp.headers.items()
                if k not in {"transfer-encoding", "content-length", "content-encoding"}
            }
            return r.fulfill(status=resp.status_code, headers=headers, body=resp.content)

        p.route("**/*", route)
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

        p.add_script_tag(path=os.environ["AXE_JS"])
        check("Staff sign-in")
        button("Use activation or recovery code").focus()
        p.keyboard.press("Enter")
        check("Activate staff access")

        def activate(ticket):
            p.get_by_label("Private activation").fill(ticket)
            p.get_by_label("New password").fill(password)
            button("Set up MFA").click()
            check("Set up MFA")
            secret = p.locator(".ops-secret").inner_text()
            p.get_by_label("Authenticator code").fill(pyotp.TOTP(secret).at(env.clock[0]))
            button("Verify and sign in").click()
            check("Overview")
            assert not p.locator(".ops-secret").count()
            return secret

        secret = activate(invitation)
        button("Staff access").click()
        check("Staff access")
        p.get_by_label("Work email").fill("viewer@example.test")
        button("Review invitation").click()
        dialog = p.get_by_role("dialog")
        dialog.wait_for()
        p.keyboard.press("Escape")
        dialog.wait_for(state="hidden")
        button("Review invitation").click()
        p.get_by_label("Reason").select_option("approved_hire")
        p.get_by_label("Approval reference").fill("SEC-123")
        button("Confirm change").click()
        ticket = p.locator(".ops-secret").inner_text()
        button("Done").click()
        button("viewer@example.test").wait_for()
        p.get_by_label("Search staff").fill("viewer")
        assert not button(ADMIN).count()
        button("viewer@example.test").click()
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
        button("Use activation or recovery code").click()
        activate(ticket)
        assert not button("Staff access").count() and not button("Audit explorer").count()
        button("Sign out").click()
        button("Sign in").wait_for()
        assert not errors
        browser.close()
