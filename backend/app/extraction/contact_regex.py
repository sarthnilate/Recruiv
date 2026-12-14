from dataclasses import dataclass
import re
from typing import Literal
from urllib.parse import urlparse, urlunparse


ContactKind = Literal["email", "phone", "url"]


@dataclass
class ContactMatch:
    kind: ContactKind
    value: str
    normalised: str
    original_text: str
    start: int
    end: int
    source: str


# Standard email regex
STANDARD_EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"
)

# Obfuscated email regex:
# Supports:
#   user [at] domain [dot] com
#   user (at) domain (dot) com
#   user at domain dot co dot in
#   user[at]domain.com
AT_SEP = r"(?:\s*(?:\[at\]|\(at\))\s*|\s+at\s+)"
DOT_SEP = r"(?:\s*(?:\[dot\]|\(dot\))\s*|\s+dot\s+|\.(?=[A-Za-z0-9\-]))"
OBFUSCATED_EMAIL_RE = re.compile(
    rf"\b([A-Za-z0-9._%+\-]+){AT_SEP}([A-Za-z0-9\-]+(?:{DOT_SEP}[A-Za-z0-9\-]+)+)\b",
    re.IGNORECASE,
)

# LinkedIn profile URLs in text (matches /in/<slug> with optional query params)
LINKEDIN_PROFILE_URL_RE = re.compile(
    r"https?://(?:[a-z0-9-]+\.)?linkedin\.com/in/[A-Za-z0-9\-_%]+(?:/|\?[^\s)>\"']*)?",
    re.IGNORECASE,
)

# Candidate phone spans (strictly filtered below against dates/versions/IDs/currency)
PHONE_CANDIDATE_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:\+?\d{1,3}[\s.\-]?)?(?:\(\d{2,5}\)[\s.\-]?|\d{2,5}[\s.\-])(?:\d{2,5}[\s.\-]?){1,4}\d{2,5}(?![A-Za-z0-9_])"
    r"|(?<![A-Za-z0-9_])\+\d{8,15}(?![A-Za-z0-9_])"
    r"|(?<![A-Za-z0-9_])0?[6-9]\d{9}(?![A-Za-z0-9_])"
)

# Trap patterns immediately preceding a numeric token
ID_PREFIX_RE = re.compile(
    r"(?:order|ord|inv|invoice|ticket|ref|id|case|req|job|urn:li:activity:|activity-|ver|version|v)\s*[:#\-]?\s*$",
    re.IGNORECASE,
)
CURRENCY_PREFIX_RE = re.compile(r"[$€£₹]\s*$")
DATE_LIKE_RE = re.compile(
    r"^(?:\d{4}[\-./]\d{1,2}[\-./]\d{1,2}|\d{1,2}[\-./]\d{1,2}[\-./]\d{2,4})$"
)
VERSION_LIKE_RE = re.compile(r"^\d+\.\d+(?:\.\d+)+$")


def _normalise_obfuscated_email(local: str, domain_part: str) -> str:
    dom = re.sub(
        r"\s*(?:\[dot\]|\(dot\))\s*|\s+dot\s+",
        ".",
        domain_part.strip(),
        flags=re.IGNORECASE,
    )
    dom = re.sub(r"\s*\.\s*", ".", dom).lower()
    return f"{local.strip()}@{dom}"


def _is_valid_domain_tld(normalised_email: str) -> bool:
    if "@" not in normalised_email:
        return False
    _, domain = normalised_email.split("@", 1)
    parts = [p for p in domain.split(".") if p]
    if len(parts) < 2:
        return False
    tld = parts[-1]
    return bool(re.match(r"^[a-z]{2,12}$", tld))


def _is_valid_phone_candidate(text: str, start: int, end: int, candidate: str) -> bool:
    stripped = candidate.strip()
    if not stripped:
        return False

    # Reject dot-separated version numbers like 1.2.3.4 or 10.0.2.15
    if VERSION_LIKE_RE.match(stripped):
        return False

    # Reject date formats like 2026-12-14, 14/12/2026, 2026.12.14
    if DATE_LIKE_RE.match(stripped):
        return False

    # Check immediate prefix for version/order/currency/URN traps
    prefix_window = text[max(0, start - 24) : start]
    if ID_PREFIX_RE.search(prefix_window) or CURRENCY_PREFIX_RE.search(prefix_window):
        return False

    # Reject comma-grouped currency or large numbers like 120,000-150,000
    if "," in stripped:
        return False

    # Reject if immediately followed by a decimal/version continuation (.digit) or %/k
    after = text[end : end + 3]
    if re.match(r"^\.\d", after) or after.startswith(("k", "K", "%")):
        return False

    digits = re.sub(r"\D", "", stripped)
    has_plus = stripped.startswith("+")

    # International + prefix: allow 8-15 digits
    if has_plus:
        return 8 <= len(digits) <= 15

    # Without '+': require 10-13 digits (covers India 10-digit / 0+10, US 10-digit / (415) 555-0188)
    if not (10 <= len(digits) <= 13):
        return False

    # If plain 10 digits with no separators, accept Indian mobile (6-9xxxxxxxxx) or explicit phone cue nearby
    if stripped.isdigit():
        if len(digits) == 10 and digits[0] in "6789":
            return True
        return bool(
            re.search(
                r"(?:phone|ph|tel|call|mob|mobile|whatsapp|contact)\s*[:#\-]?\s*$",
                prefix_window,
                re.IGNORECASE,
            )
        )

    # Reject date-range or salary-range like 2024-2026-1234
    if re.match(r"^(?:19|20)\d{2}[\-.\s](?:19|20)\d{2}", stripped):
        return False

    # Reject 2-part long dash numbers that look like order/reference IDs unless preceded by phone cue or bracketed
    parts = [p for p in re.split(r"[\s.\-()]+", stripped) if p]
    if len(parts) == 2 and "(" not in stripped:
        # Allow Indian 5+5 split (e.g. 98200 12345) or 0xxxx-xxxxxx
        if not (
            (len(parts[0]) == 5 and len(parts[1]) == 5 and parts[0][0] in "6789")
            or parts[0].startswith("0")
        ):
            if not re.search(
                r"(?:phone|ph|tel|call|mob|mobile|whatsapp|contact)\s*[:#\-]?\s*$",
                prefix_window,
                re.IGNORECASE,
            ):
                return False

    return True


def _normalise_phone(candidate: str) -> str:
    stripped = candidate.strip()
    digits = re.sub(r"\D", "", stripped)
    if stripped.startswith("+"):
        return f"+{digits}"
    return digits


def _normalise_linkedin_profile_url(raw_url: str) -> str:
    parsed = urlparse(raw_url.strip())
    host = (parsed.hostname or "www.linkedin.com").lower()
    path = parsed.path.rstrip("/")
    return urlunparse(("https", host, path, "", "", ""))


class ContactRegexExtractor:
    """
    Deterministic regex extractor for emails (including obfuscated [at]/(at)/dot forms),
    Indian & international phone numbers (with strict false-positive trap rejection),
    and LinkedIn profile URLs. Never infers or completes missing details.
    """

    def extract(self, text: str, source: str = "post") -> list[ContactMatch]:
        if not text:
            return []

        matches: list[ContactMatch] = []
        occupied_spans: list[tuple[int, int]] = []

        def _overlaps(s: int, e: int) -> bool:
            return any(not (e <= os or s >= oe) for os, oe in occupied_spans)

        # 1. Standard emails
        for m in STANDARD_EMAIL_RE.finditer(text):
            val = m.group(0)
            matches.append(
                ContactMatch(
                    kind="email",
                    value=val,
                    normalised=val.lower(),
                    original_text=val,
                    start=m.start(),
                    end=m.end(),
                    source=source,
                )
            )
            occupied_spans.append((m.start(), m.end()))

        # 2. Obfuscated emails ([at], (at), " at ", [dot], (dot), " dot ")
        for m in OBFUSCATED_EMAIL_RE.finditer(text):
            if _overlaps(m.start(), m.end()):
                continue
            norm = _normalise_obfuscated_email(m.group(1), m.group(2))
            if not _is_valid_domain_tld(norm):
                continue
            orig = text[m.start() : m.end()]
            matches.append(
                ContactMatch(
                    kind="email",
                    value=norm,
                    normalised=norm,
                    original_text=orig,
                    start=m.start(),
                    end=m.end(),
                    source=source,
                )
            )
            occupied_spans.append((m.start(), m.end()))

        # 3. LinkedIn profile URLs
        for m in LINKEDIN_PROFILE_URL_RE.finditer(text):
            if _overlaps(m.start(), m.end()):
                continue
            orig = m.group(0)
            norm = _normalise_linkedin_profile_url(orig)
            matches.append(
                ContactMatch(
                    kind="url",
                    value=norm,
                    normalised=norm,
                    original_text=orig,
                    start=m.start(),
                    end=m.end(),
                    source=source,
                )
            )
            occupied_spans.append((m.start(), m.end()))

        # 4. Phone numbers (strictly guarded against version/date/ID traps)
        for m in PHONE_CANDIDATE_RE.finditer(text):
            if _overlaps(m.start(), m.end()):
                continue
            orig = m.group(0).strip(" .,-")
            start = text.find(orig, m.start())
            if start == -1:
                start = m.start()
            end = start + len(orig)
            if not _is_valid_phone_candidate(text, start, end, orig):
                continue
            matches.append(
                ContactMatch(
                    kind="phone",
                    value=orig,
                    normalised=_normalise_phone(orig),
                    original_text=orig,
                    start=start,
                    end=end,
                    source=source,
                )
            )
            occupied_spans.append((start, end))

        matches.sort(key=lambda item: item.start)
        return matches
