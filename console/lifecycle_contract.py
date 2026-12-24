"""Private v1 wire format shared by two independently packaged processes."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

PATH = "/internal/v1/lifecycle"
Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]
Digest = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
Reference = Annotated[str, Field(pattern="^[A-Z]{2,10}-[0-9]{1,10}$")]
Action = Literal[
    "provision",
    "organization",
    "workspace",
    "reissue",
    "recover",
    "suspend",
    "reactivate",
    "offboard",
]
REASONS = {
    "provision": "onboarding",
    "organization": "onboarding",
    "workspace": "onboarding",
    "reissue": "verified_activation",
    "recover": "verified_recovery",
    "suspend": "access_review",
    "reactivate": "access_review",
    "offboard": "offboarding",
}


def permitted(role, action):
    if action in {"overview", "workspace_metrics"}:
        return role in {"support", "security_admin", "provisioning_admin"} or (
            role == "viewer" and action == "overview"
        )
    return (
        role == "security_admin"
        or (
            role == "provisioning_admin"
            and action in {"directory", "provision", "organization", "workspace"}
        )
        or (role == "support" and action == "directory")
    )


class Wire(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Directory(Wire):
    action: Literal["directory"]
    after: UUID | None = None
    search: str = Field(default="", max_length=100)


class Change(Wire):
    action: Action
    operation: UUID
    reference: Reference
    confirm: bool
    reason: str
    account: UUID | None = None
    revision: int | None = Field(default=None, ge=1)
    email: str | None = Field(
        default=None, max_length=254, pattern=r"^[a-z0-9._+%-]+@[a-z0-9.-]+[.][a-z]{2,}$"
    )
    organization: Name | None = None
    organization_id: UUID | None = None
    workspace: Name | None = None
    digest: Digest | None = None
    verified: bool = False

    @model_validator(mode="after")
    def scope(self):
        fields = {
            "account",
            "revision",
            "email",
            "organization",
            "organization_id",
            "workspace",
            "digest",
        }
        required = {"account", "revision"} if self.action != "provision" else {"email"}
        if self.action in {"provision", "organization"}:
            required.add("organization")
        if self.action in {"provision", "organization", "workspace"}:
            required.add("workspace")
        if self.action == "workspace":
            required.add("organization_id")
        if self.action in {"provision", "recover", "reissue"}:
            required.add("digest")
        if (
            not self.confirm
            or self.reason != REASONS[self.action]
            or self.verified != ("digest" in required)
            or required != {k for k in fields if getattr(self, k) is not None}
        ):
            raise ValueError("Invalid action scope")
        return self


class Monitor(Wire):
    action: Literal["overview", "workspace_metrics"]
    workspace: UUID | None = None
    account: UUID | None = None

    @model_validator(mode="after")
    def check_pair(self):
        detail = self.action == "workspace_metrics"
        if (self.workspace is not None) != detail or (self.account is not None) != detail:
            raise ValueError("Both scope identifiers required for detail")
        return self


class Envelope(Wire):
    audience: Literal["cp.customer.lifecycle.v1"]
    actor: UUID
    role: Literal["viewer", "security_admin", "provisioning_admin", "support"]
    issued: int
    nonce: UUID
    command: Change | Directory | Monitor


class Space(Wire):
    organization_id: UUID
    organization: str
    id: UUID
    name: str


class Customer(Wire):
    id: UUID
    email: str
    state: Literal["active", "pending", "expired", "suspended", "offboarded", "recovering"]
    revision: int
    spaces: list[Space]
    expires: int | None


class Page(Wire):
    customers: list[Customer]
    more: bool


class Result(Wire):
    operation: UUID
    account: UUID
    revision: int
    workspace: UUID


class Timing(Wire):
    samples: int
    p50: float | None
    p95: float | None
    p99: float | None


class Day(Wire):
    day: str = Field(pattern=r"^\d{4}-\d\d-\d\d$")
    requests: int
    interventions: int


class Transition(Wire):
    action: Action
    recorded: int


class Integrity(Wire):
    checked: int
    events: int
    valid_chain: bool
    samples: int
    matched: int


class Snapshot(Wire):
    integrity: Integrity | None
    as_of: int
    workspace: UUID | None
    account: UUID | None
    organizations: int
    workspaces: int
    active: int
    suspended: int
    offboarded: int
    onboarding: int
    connected: int
    active_keys: int
    revoked_keys: int
    requests: int
    allowed: int
    modified: int
    blocked: int
    escalated: int
    errors: int
    unknown: int
    pending: int
    last_request: int | None
    generation: int | None
    generation_failed: int | None
    generation_tokens: int | None
    evaluations: int | None
    eval_failed: int | None
    evaluator_tokens: int | None
    assessment_failed: int
    enforcement_failed: int
    assessed: int
    instrumented: int
    timeouts: int
    limited: int
    provider_errors: int
    signing: int
    unsigned: int
    linked: bool | None
    handler: Timing
    provider: Timing
    governance: Timing
    preledger: int | None = None
    trend: list[Day] = Field(max_length=31)
    history: list[Transition] = Field(max_length=10)

# Only these branch origins are valid for the proposed isolated Preview pair.
BRANCH = "local/mvp-v1-rc"
SERVICE = "https://cp-lifecycle-git-local-mvp-v1-rc-tle-error.vercel.app"
STAFF_BRANCH = "qa/staff-retirement"
STAFF = "https://cp-ops-git-qa-staff-retirement-tle-error.vercel.app"


def signing_input(origin: str, raw: bytes) -> bytes:
    return ("cp.lifecycle.v1\nPOST\n" + origin + PATH + "\n").encode("ascii") + raw


def preview(origin: str):
    import os
    import re

    # Direct uploads may lack a generated branch domain. Require the verified
    # project ID AND its exact, branch-scoped custom alias in that case.
    projects = {
        STAFF: ("prj_E4jx1PJzPvupD8qeqDC56l7BRjRk", "OPS_ORIGIN"),
        SERVICE: ("prj_eSF0zfLs9dgLkyX1Bsqatehw4mKw", "LIFECYCLE_ORIGIN"),
    }
    if origin not in projects:
        raise RuntimeError("Untrusted Preview identity")
    project, setting = projects[origin]
    generated = os.getenv("VERCEL_BRANCH_URL")
    if not (
        os.getenv("VERCEL") == "1"
        and os.getenv("VERCEL_ENV") == "preview"
        and origin in {STAFF, SERVICE}
        and os.getenv("VERCEL_GIT_COMMIT_REF") == (STAFF_BRANCH if origin == STAFF else BRANCH)
        and re.fullmatch("[0-9a-f]{40}", os.getenv("VERCEL_GIT_COMMIT_SHA", ""))
        and os.getenv("VERCEL_PROJECT_ID") == project
        and os.getenv(setting) == origin
        and (generated is None or generated == origin.removeprefix("https://"))
        and "VERCEL_AUTOMATION_BYPASS_SECRET" not in os.environ
    ):
        raise RuntimeError("Untrusted Preview identity")
