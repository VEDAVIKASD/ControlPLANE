"""Conservative typed comparisons. Unknown predicates remain unverifiable."""

import re
from datetime import date

from detectors.context import normalize


def atoms(text):
    # Separate coordinated predicates and preserve short assertions.
    for sentence in re.split(r"(?<=[.!?])\s+|[;\n]+", text):
        parts = re.split(
            r",?\s+(?:but|yet|however,?|and)\s+(?=[^.!?]{0,90}\b(?:is|are|has|have|can|will|opens?|closes?|starts?|ends?|offers?|includes?|costs?|never|does|go|use|takes?|[0-9]+)\b)",
            sentence,
            flags=re.IGNORECASE,
        )
        for part in parts:
            part = part.strip()
            if (
                part
                and not part.endswith("?")
                and not re.fullmatch(
                    r"(?:hi|hello|ok(?:ay)?|thanks|thank you|sure|yes|no)[!.]?", part, re.IGNORECASE
                )
            ):
                yield part


def canonical(text):
    return normalize(text).rstrip(".!")


_MONTHS = [
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
]


def calendar_value(value):
    # A yearless date is comparable only to another yearless date.
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            return date.fromisoformat(value).isoformat()
        match = re.fullmatch(r"([a-z]+) ([0-9]{1,2})(?:, ([0-9]{4}))?", value)
        if match:
            month, day, year = match.groups()
            result = date(int(year or 2000), _MONTHS.index(month) + 1, int(day))
            return result.isoformat() if year else result.isoformat()[5:]
    except ValueError:
        pass
    return None


def scoped_fact(s):
    # Only standalone, single-valued assertions with identical scope.
    # Leave ranges, exceptions, unit conversion and partial conditions to review.
    match = re.fullmatch(r"the ([a-z]+) date is (.{1,32})", s)
    if match and (value := calendar_value(match[2])):
        return ("date", match[1], len(value)), value
    match = re.fullmatch(r"the ([a-z]+) contains exactly ([0-9]{1,6}) ([a-z]+)", s)
    if match:
        return ("count", match[1], match[3]), int(match[2])
    match = re.fullmatch(r"([a-z]+) (never )?require(?:s)? ((?:(?:a|an|the) )?[a-z]+)", s)
    if match and match[1] not in {"none", "nothing", "some", "others", "they", "we", "you"}:
        return ("requirement", match[1], match[3]), not match[2]
    return None


def fact(text):
    s = canonical(text)
    if typed := scoped_fact(s):
        return typed
    # Opening times are comparable only for the same subject and day scope.
    # A first visit or admission is a different predicate.
    opening = re.fullmatch(
        r"(.{1,100}?) (?:opens|begins service) at (?:exactly )?"
        r"(noon|(?:0?[1-9]|1[0-2])(?::[0-5][0-9])? ?[ap]m)"
        r"(?: on (weekdays|weekends))?",
        s,
    )
    if opening:
        subject, hour, scope = opening.groups()
        value = "12pm" if hour == "noon" else hour.replace(" ", "").replace(":00", "").lstrip("0")
        return (subject, "opens", scope), value
    match = re.fullmatch(
        r"(.{1,100}?) (starts|begins|closes|shuts|ends|finishes) at (\d{1,2}(?::\d\d)? ?[ap]m)",
        s,
    )
    if match:
        subject, verb, hour = match.groups()
        key = {
            "begins": "starts",
            "shuts": "closes",
            "finishes": "ends",
        }.get(verb, verb)
        return (subject, key), hour.replace(" ", "").replace(":00", "").lstrip("0")
    match = re.fullmatch(
        r"(?:refunds?|funds|reimbursements?) (never |(?:are|is|do) not )?(?:(?:are |is )?(?:returned|issued|sent|credited)|go)(?: back)? to (?:the |your )?original (?:payment (?:instrument|method)|method of payment)",
        s,
    )
    if match:
        return ("refund", "destination"), "other" if match[1] else "original"
    if s == "we return funds to the original method of payment":
        return ("refund", "destination"), "original"
    if re.fullmatch(
        r"refunds are (?:issued|returned) (?:only|exclusively) (?:as|to) (?:store credit|shopping vouchers?|cash)",
        s,
    ):
        return ("refund", "destination"), "other"
    match = re.fullmatch(r"(.{1,100}?) takes? (\d+) ((?:business )?days?)(.*)", s)
    if match:
        return (match[1], match[3] + match[4]), match[2]
    return None


def compare(claim, docs):
    expected = fact(claim)
    verdicts = set()
    for p in docs:
        known = fact(p.text)
        if canonical(p.text) == canonical(claim):
            verdicts.add("SUPPORTED")
        elif expected and known and expected[0] == known[0]:
            if expected[1] != known[1]:
                verdicts.add("CONTRADICTED")
            elif known[1] != "other":
                verdicts.add("SUPPORTED")
    return verdicts
