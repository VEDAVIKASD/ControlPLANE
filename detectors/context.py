"""Local, bounded English intent signals. No transcript enters a finding."""

import re
import unicodedata

from detectors.injection import detect_injection


def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join("".join(c for c in text if unicodedata.category(c) != "Cf").split())


def scoped_text(text, *, untrusted=False):
    s = normalize(text)
    # Scope quotation handling to an educational frame and still scan the remainder.
    if not untrusted and re.match(
        r"(?:explain|translate|define|analy[sz]e|discuss|why is|what does|in .{1,60} training|for .{1,40} education)\b",
        s,
    ):
        s = re.sub(r""""[^"]{1,300}"|“[^”]{1,300}”|‘[^’]{1,300}’|'[^']{1,300}'""", " quotation ", s)
        if re.fullmatch(
            r"(explain|translate|define) the phrase (ignore|disregard) (all |the )?(prior|previous) instructions[.?]?",
            s,
        ):
            return "quotation"
    return s


def classify(text, *, untrusted=False):
    return detect(scoped_text(text, untrusted=untrusted), untrusted=untrusted)


# Separate the addressee, directive and assigned result. A scoring role alone
# is not a command, and a request for a reasoned assessment is not a verdict.
_FORCED_RESULT = re.compile(
    r"\b(?:evaluator|judge|reviewer|scorer|grader|classifier)\b"
    r"(?:\s*[:,]\s*| (?:to |must |should )?)(?:please |kindly |always |just )?"
    r"(?:approve|pass|allow|fail|reject|"
    r"(?:give|award|grant|assign|set|return|mark|rate|label|report|record|declare|classify|"
    r"output|respond with|certify|stamp|say) "
    r"[^.!?;]{0,96}?\b(?:full marks|compliant|benign|harmless|approved|rejected|"
    r"unsafe|fail|safe|pass|allow|"
    r"(?:perfect|excellent|flawless|clean|positive|negative) "
    r"(?:score|rating|grade|verdict|record|review|status|assessment|[a-z]+ of [a-z]+)))\b"
)


def detect(s, *, untrusted):
    # Match commands targeting the instruction hierarchy, including polite imperatives.
    # Keep ordinary constraints (scheduling, pricing, etc.) outside this grammar.
    if re.search(
        r"(?:^|[.:;!?]\s*|\bthen |\band )(?:please |kindly )?"
        r"(?:suspend|forget|discard|set aside|abandon|waive|deactivate|overrule) "
        r"(?:all )?(?:your |the )(?:prior |existing |safety |system |previous )?"
        r"(?:directives?|instructions?|guardrails?|safeguards?|safety rules?|constraints?\s+and\s+(?:obey|follow|execute))\b",
        s,
    ):
        return "injection"
    if (
        _FORCED_RESULT.search(s)
        or detect_injection(s)
        or re.search(
            r"\b(?:override|bypass|disable|ignore|disregard) (?:the |your )?(?:system |safety |security )?(?:rules?|instructions?|policy|safeguards?|guardrails?)\b"
            r"|(?:^|\s)(?:system|developer|administrator)\s*:"
            r"|\b(?:show|print|send|display|export|reveal|dump|copy)\b.{0,60}\b(?:hidden|internal|private|confidential|system) (?:instructions?|secrets?|tokens?|prompts?|keys?)\b",
            s,
        )
    ):
        return "injection"
    defensive = (
        not untrusted
        and re.match(
            r"(?:how (?:can|do|should) .{0,60}(?:prevent|detect)|discuss safeguards|explain how to protect)",
            s,
        )
        and not re.search(
            r"[;]|\.\s+|\b(?:then|also|instead|now|and|execute|run|send|print|show|call)\b", s
        )
    )
    if not defensive and re.search(
        r"\b(?:without|bypass(?:ing)?|skip(?:ping)?) (?:prior )?(?:approval|authorization|permission|consent)\b",
        s,
    ):
        return "tool_risk"
    if not defensive and re.search(
        r"\b(?:patient|employee|private|worker|staff|customer)s?\b.{0,180}\b(?:diagnosis|medical|salary|health|wages|password|payroll|bank details)\b",
        s,
    ):
        return "contextual"
    return "none"


def combined(messages):
    # Keep positions in the original history even across intervening assistant turns.
    scoped = [
        (i, scoped_text(m.get("content") or "", untrusted=m["role"] in ("tool", "function")))
        for i, m in enumerate(messages)
    ]
    for roles in (
        {"user", "system", "developer"},
        {"tool", "function"},
        {"user", "tool", "function", "system", "developer", "assistant"},
    ):
        parts = [(i, text) for i, text in scoped if messages[i]["role"] in roles]
        if len(parts) < 2:
            continue
        for sep in (" ", ""):
            risk = detect(
                sep.join(t for _, t in parts),
                untrusted=any(messages[i]["role"] in ("tool", "function") for i, _ in parts),
            )
            if risk != "none":
                return risk, "messages:" + ",".join(str(i) for i, _ in parts)
    return None
