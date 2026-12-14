"""Two independent browser contexts, real local staff and customer APIs."""

import secrets
from urllib.parse import urlsplit


def exercise(browser, staff, button, check, service):
    origin = "http://127.0.0.1:3145"
    email = "owner@example.test"
    customer = browser.new_page()
    customer.set_default_timeout(10000)
    calls = []

    def handle(route):
        req = route.request
        if not req.url.startswith(origin + "/"):
            return route.abort()
        path = urlsplit(req.url).path
        if path.startswith("/v1/"):
            raise AssertionError("Unexpected inference")
        if not path.startswith("/api/"):
            return route.continue_()
        calls.append(path)
        service.customer.cookies.clear()
        res = service.customer.request(
            req.method, path, headers=req.all_headers(), content=req.post_data_buffer
        )
        route.fulfill(status=res.status_code, headers=dict(res.headers), body=res.content)

    customer.route("**/*", handle)

    def generate():
        customer.goto(origin + "/activate", wait_until="domcontentloaded")
        count = len(calls)
        customer.get_by_role("button", name="Generate private setup digest").click()
        digest = customer.locator("main code").inner_text()
        assert len(digest) == 64 and count == len(calls)
        return digest

    def redeem():
        customer.get_by_label("Work email").fill(email)
        customer.get_by_label("New password").fill(secrets.token_urlsafe(24))
        customer.get_by_role("button", name="Activate account").click()
        customer.get_by_role("heading", name="Save your recovery code").wait_for()
        button("Refresh").click()
        row("active").wait_for()

    def row(state):
        return staff.locator(".customer-row").filter(has_text=email).filter(has_text=state)

    def confirm(action, status, digest=None):
        if digest:
            staff.get_by_label("Customer digest").fill(digest)
            staff.get_by_label("I verified").check()
        staff.get_by_label("Approval reference").fill("OPS-100")
        staff.get_by_label("I confirm").check()
        button("Confirm " + action).click()
        staff.get_by_text("Recorded " + action, exact=False).wait_for()
        row(status).wait_for()

    button("Customers").click()
    check("Customers")
    digest = generate()
    button("New customer").click()
    staff.get_by_label("Customer email").fill(email)
    staff.get_by_label("Organization name").fill("North")
    staff.get_by_label("Workspace name").fill("Core")
    check("Provision customer")
    confirm("provision customer", "pending", digest)
    redeem()
    row("active").click()
    button("Add organization").click()
    staff.get_by_label("Organization name").fill("East")
    staff.get_by_label("Workspace name").fill("Second")
    confirm("add organization", "active")
    row("active").click()
    button("Add workspace").click()
    staff.get_by_label("Workspace name").fill("Third")
    confirm("add workspace", "active")
    row("active").click()
    staff.get_by_label("Workspace monitoring").select_option(index=1)
    staff.get_by_role("heading", name="Workspace operations").wait_for()
    check(email)
    button("Suspend access").click()
    confirm("suspend access", "suspended")
    row("suspended").click()
    button("Reactivate").click()
    confirm("reactivate", "active")
    row("active").click()
    button("Start recovery").click()
    confirm("start recovery", "recovering", generate())
    redeem()
    row("active").click()
    button("Offboard permanently").click()
    confirm("offboard permanently", "offboarded")
    row("offboarded").click()
    assert not button("Reactivate").count()
    button("Action history").click()
    staff.get_by_text("customer.offboard", exact=True).first.wait_for()
    assert calls == ["/api/platform/activate"] * 2
    customer.close()
    print("Customer lifecycle, private recovery and audit passed", flush=True)
