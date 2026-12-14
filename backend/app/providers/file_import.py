import csv
from html.parser import HTMLParser
import io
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
from app.providers.manual_paste import parse_comments_text


class _SavedHtmlTextExtractor(HTMLParser):
    """Extracts visible text from user-saved HTML without executing scripts or fetching URLs."""

    SKIP_TAGS = {"script", "style", "noscript", "svg", "head"}
    BLOCK_TAGS = {"p", "div", "section", "article", "li", "br", "h1", "h2", "h3", "tr"}

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        lower = tag.lower()
        if lower in self.SKIP_TAGS:
            self._skip_depth += 1
        elif lower in self.BLOCK_TAGS and self._skip_depth == 0:
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in self.SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif lower in self.BLOCK_TAGS and self._skip_depth == 0:
            self._chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0 and data:
            self._chunks.append(data)

    def get_text(self) -> str:
        raw = "".join(self._chunks)
        lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw.splitlines()]
        cleaned: list[str] = []
        for ln in lines:
            if ln:
                cleaned.append(ln)
            elif cleaned and cleaned[-1] != "":
                cleaned.append("")
        return "\n".join(cleaned).strip()


def _extract_sections_from_plain_text(text: str) -> tuple[str, str]:
    """
    Split plain text / Markdown / extracted HTML into (post_text, comments_text)
    if a clear 'Comments' heading/divider is present.
    """
    marker = re.search(
        r"(?:^|\n)\s*(?:#{1,3}\s*)?comments\s*:?\s*(?:\n|$)",
        text,
        re.IGNORECASE,
    )
    if marker:
        post_part = text[: marker.start()].strip()
        comments_part = text[marker.end() :].strip()
        return post_part, comments_part
    return text.strip(), ""


class FileImportProvider(ContentProvider):
    """
    Extracts text content from user-provided files:
    .txt, .md, .json, .csv, and saved-by-user .html (text extraction only).
    """

    mode = "file"
    SUPPORTED_EXTENSIONS = (".txt", ".md", ".json", ".csv", ".html", ".htm")

    @staticmethod
    def parse_file(filename: str, content_bytes: bytes) -> dict:
        lower = (filename or "upload.txt").lower()
        text = content_bytes.decode("utf-8", errors="replace").strip()

        if lower.endswith(".json"):
            data = json.loads(text)
            if isinstance(data, list):
                return {"comments_text": json.dumps(data)}
            if isinstance(data, dict):
                return {
                    "post_text": data.get("post_text")
                    or data.get("post_content")
                    or data.get("post")
                    or data.get("text")
                    or "",
                    "author_name": data.get("author_name") or data.get("author") or "",
                    "author_profile_url": data.get("author_profile_url") or "",
                    "author_company": data.get("author_company")
                    or data.get("company")
                    or "",
                    "author_contact_info": data.get("author_contact_info") or "",
                    "comments_text": json.dumps(data.get("comments", []))
                    if isinstance(data.get("comments"), list)
                    else (data.get("comments_text") or ""),
                }

        if lower.endswith(".csv"):
            reader = csv.DictReader(io.StringIO(text))
            comments = []
            for row in reader:
                norm = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
                body = (
                    norm.get("comment") or norm.get("text") or norm.get("message") or ""
                )
                if not body:
                    continue
                comments.append(
                    {
                        "author_name": norm.get("author_name")
                        or norm.get("name")
                        or "",
                        "author_profile_url": norm.get("linkedin_profile_url")
                        or norm.get("profile_url")
                        or "",
                        "headline": norm.get("headline") or "",
                        "company_name": norm.get("company")
                        or norm.get("company_name")
                        or "",
                        "email": norm.get("email") or "",
                        "contact_number": norm.get("phone")
                        or norm.get("contact_number")
                        or "",
                        "text": body,
                    }
                )
            return {"comments_text": json.dumps(comments)}

        if lower.endswith((".html", ".htm")):
            parser = _SavedHtmlTextExtractor()
            parser.feed(text)
            parser.close()
            extracted = parser.get_text()
            post_part, comments_part = _extract_sections_from_plain_text(extracted)
            return {
                "post_text": post_part,
                "comments_text": comments_part,
            }

        # .txt / .md
        post_part, comments_part = _extract_sections_from_plain_text(text)
        return {
            "post_text": post_part,
            "comments_text": comments_part,
        }

    async def acquire(self, data: AcquireInput) -> AcquiredContent:
        notes: list[str] = []
        post_text = (data.post_text or "").strip()
        comments_raw = (data.comments_text or "").strip()
        author_name = (data.author_name or "").strip() or None
        author_profile_url = (data.author_profile_url or "").strip() or None
        author_company = (data.author_company or "").strip() or None
        author_contact = (data.author_contact_info or "").strip() or None

        if data.file_bytes is not None:
            fname = data.file_name or "import.txt"
            if not fname.lower().endswith(self.SUPPORTED_EXTENSIONS):
                notes.append(
                    f"Unsupported file type '{fname}'. Supported: .txt, .md, .json, .csv, .html"
                )
            else:
                try:
                    parsed = self.parse_file(fname, data.file_bytes)
                    if not post_text and parsed.get("post_text"):
                        post_text = str(parsed["post_text"]).strip()
                    if not comments_raw and parsed.get("comments_text"):
                        comments_raw = str(parsed["comments_text"]).strip()
                    author_name = author_name or (parsed.get("author_name") or "").strip() or None
                    author_profile_url = (
                        author_profile_url
                        or (parsed.get("author_profile_url") or "").strip()
                        or None
                    )
                    author_company = (
                        author_company
                        or (parsed.get("author_company") or "").strip()
                        or None
                    )
                    author_contact = (
                        author_contact
                        or (parsed.get("author_contact_info") or "").strip()
                        or None
                    )
                except (json.JSONDecodeError, csv.Error, UnicodeDecodeError) as exc:
                    notes.append(f"Could not parse '{fname}': {exc}")

        comments: list[Comment] = list(data.comments) if data.comments else []
        if not comments and comments_raw:
            comments = parse_comments_text(comments_raw)

        access = build_access_report(
            post_text=post_text,
            comments=comments,
            author_contact_info=author_contact,
            mode=self.mode,
            extra_notes=notes,
        )
        return AcquiredContent(
            post_url=data.post_url,
            post_text=post_text,
            author_name=author_name,
            author_profile_url=author_profile_url,
            author_company=author_company,
            author_contact_info=author_contact,
            comments=comments,
            access=access,
        )
