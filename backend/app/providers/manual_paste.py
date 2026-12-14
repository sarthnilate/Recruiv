import json
import re
from typing import Optional

from app.providers.base import (
    AcquireInput,
    AcquiredContent,
    Comment,
    ContentProvider,
    build_access_report,
)

LINKEDIN_PROFILE_RE = re.compile(
    r"https?://(?:[a-z0-9-]+\.)?linkedin\.com/(?:in|company)/[A-Za-z0-9\-_%]+/?",
    re.IGNORECASE,
)


def parse_comments_text(raw_text: str) -> list[Comment]:
    text = (raw_text or "").strip()
    if not text:
        return []

    if text.startswith("[") or text.startswith("{"):
        try:
            parsed = json.loads(text)
            items = parsed if isinstance(parsed, list) else parsed.get("comments", [])
            if isinstance(items, list) and items:
                result: list[Comment] = []
                idx = 0
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    body = str(
                        item.get("text")
                        or item.get("comment")
                        or item.get("message")
                        or ""
                    ).strip()
                    if not body:
                        continue
                    idx += 1
                    result.append(
                        Comment(
                            index=idx,
                            author_name=item.get("author_name") or item.get("name"),
                            author_profile_url=item.get("author_profile_url")
                            or item.get("linkedin_profile_url")
                            or item.get("profile_url"),
                            headline=item.get("headline") or item.get("author_headline"),
                            company_name=item.get("company_name") or item.get("company"),
                            email=item.get("email"),
                            contact_number=item.get("contact_number")
                            or item.get("phone"),
                            text=body,
                        )
                    )
                if result:
                    return result
        except json.JSONDecodeError:
            pass

    blocks = re.split(r"\n\s*(?:---+|\n)\s*", text)
    blocks = [b.strip() for b in blocks if b.strip()]

    if len(blocks) == 1 and "\n" in blocks[0]:
        lines = [ln.strip() for ln in blocks[0].splitlines() if ln.strip()]
        colon_lines = sum(
            1
            for ln in lines
            if re.match(r"^[A-Z][A-Za-z .'-]{1,50}(?:\([^)]+\))?\s*[:\-|]\s+.+", ln)
        )
        if colon_lines >= max(2, len(lines) // 2):
            blocks = lines

    return [_parse_comment_block(block, idx) for idx, block in enumerate(blocks, start=1)]


def _parse_comment_block(block: str, index: int) -> Comment:
    lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
    author_name: Optional[str] = None
    headline: Optional[str] = None
    author_profile_url: Optional[str] = None
    company_name: Optional[str] = None
    body_lines: list[str] = []

    url_match = LINKEDIN_PROFILE_RE.search(block)
    if url_match:
        author_profile_url = url_match.group(0)

    if len(lines) >= 2:
        first = lines[0]
        cleaned_first = re.sub(
            r"\s*[•·|]\s*(?:1st|2nd|3rd\+?|\d+[hdwmo]+).*$", "", first
        ).strip()
        if (
            1 <= len(cleaned_first.split()) <= 5
            and len(cleaned_first) <= 60
            and "@" not in cleaned_first
            and not cleaned_first.lower().startswith(
                ("http", "hi ", "hello", "interested", "we ")
            )
        ):
            author_name = cleaned_first
            rest_start = 1
            if len(lines) >= 3 and len(lines[1]) <= 120 and "@" not in lines[1]:
                second = lines[1]
                if not re.match(r"^\d+[hdwmo]$", second, re.IGNORECASE):
                    headline = second
                    rest_start = 2
            while rest_start < len(lines) and re.match(
                r"^(?:\d+[hdwmo]|like|reply|\d+\s+likes?)$",
                lines[rest_start],
                re.IGNORECASE,
            ):
                rest_start += 1
            body_lines = lines[rest_start:] or lines[1:]
        else:
            body_lines = lines
    else:
        single = lines[0]
        m = re.match(
            r"^([A-Z][A-Za-z .'-]{1,45})(?:\s*\(([^)]{2,60})\)|\s*\|\s*([^:]{2,70}))?\s*:\s+(.+)$",
            single,
        )
        if m and not single.lower().startswith(("email:", "phone:", "contact:", "http")):
            author_name = m.group(1).strip()
            meta = (m.group(2) or m.group(3) or "").strip()
            if meta:
                headline = meta
            body_lines = [m.group(4).strip()]
        else:
            body_lines = [single]

    if headline:
        comp_match = re.search(
            r"(?:at|@)\s+([A-Z][A-Za-z0-9 &.,'-]{1,60})", headline
        )
        if comp_match:
            company_name = comp_match.group(1).strip(" .,-")

    return Comment(
        index=index,
        author_name=author_name,
        author_profile_url=author_profile_url,
        headline=headline,
        company_name=company_name,
        text="\n".join(body_lines).strip() or block,
    )


class ManualPasteProvider(ContentProvider):
    """Acquires post and comment content pasted directly by the user."""

    mode = "paste"

    async def acquire(self, data: AcquireInput) -> AcquiredContent:
        post_text = (data.post_text or "").strip()
        comments = list(data.comments) if data.comments else []
        if not comments and (data.comments_text or "").strip():
            comments = parse_comments_text(data.comments_text or "")

        author_contact = (data.author_contact_info or "").strip() or None
        access = build_access_report(
            post_text=post_text,
            comments=comments,
            author_contact_info=author_contact,
            mode=self.mode,
        )
        return AcquiredContent(
            post_url=data.post_url,
            post_text=post_text,
            author_name=(data.author_name or "").strip() or None,
            author_profile_url=(data.author_profile_url or "").strip() or None,
            author_company=(data.author_company or "").strip() or None,
            author_contact_info=author_contact,
            comments=comments,
            access=access,
        )
