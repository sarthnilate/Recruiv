from dataclasses import dataclass, field
import re
from typing import Optional


@dataclass
class ParsedComment:
    index: int
    author_name: Optional[str] = None
    headline: Optional[str] = None
    text: str = ""
    author_profile_url: Optional[str] = None


@dataclass
class ParseResult:
    author_name: Optional[str] = None
    author_headline: Optional[str] = None
    author_company: Optional[str] = None
    post_body: str = ""
    comments: list[ParsedComment] = field(default_factory=list)
    parse_confidence: float = 1.0
    warnings: list[str] = field(default_factory=list)
    needs_review: bool = False


DEGREE_RE = re.compile(
    r"^(?P<name>.+?)\s*[•·|]\s*(?:1st|2nd|3rd\+?)\b.*$", re.IGNORECASE
)
STANDALONE_DEGREE_RE = re.compile(
    r"^(?:•\s*)?(?:1st|2nd|3rd\+?)(?:\s*•.*)?$", re.IGNORECASE
)
TIMESTAMP_RE = re.compile(
    r"^(?:\d+\s*(?:m|min|mins|h|hr|hrs|d|w|mo|mos|y|yr|yrs)|just now)(?:\s*[•·]\s*(?:edited|visible to anyone.*))?$",
    re.IGNORECASE,
)
FOLLOWER_RE = re.compile(r"^\d[\d,.]*\s+followers?$", re.IGNORECASE)
UI_NOISE_RE = re.compile(
    r"^(?:like|comment|repost|send|share|reply|follow|following|connect|author|"
    r"load more comments|see more comments|view more comments|show more|"
    r"most relevant|most recent|add a comment\.{0,3}|see translation|"
    r"\d+\s+(?:likes?|reactions?|comments?|reposts?|impressions?)|"
    r".+\s+and\s+\d+\s+others?)$",
    re.IGNORECASE,
)
COMMENT_SECTION_HEADER_RE = re.compile(
    r"^(?:most relevant|most recent|comments(?:\s*\(\d+\))?:?|all comments:?)$",
    re.IGNORECASE,
)
PROFILE_URL_RE = re.compile(
    r"https?://(?:[a-z0-9-]+\.)?linkedin\.com/in/[A-Za-z0-9\-_%]+/?",
    re.IGNORECASE,
)


def _extract_company_from_headline(headline: Optional[str]) -> Optional[str]:
    if not headline:
        return None
    m = re.search(r"(?:\bat\b|@)\s+([A-Z][A-Za-z0-9 &.,'-]{1,50})", headline)
    if not m:
        return None
    return re.split(r"\s*[|•·]\s*", m.group(1), maxsplit=1)[0].strip(" .,-")


def _looks_like_person_name(line: str) -> bool:
    cleaned = re.sub(r"\s*[•·|]\s*(?:1st|2nd|3rd\+?).*$", "", line).strip()
    if not cleaned or len(cleaned) > 55 or "@" in cleaned or "http" in cleaned.lower():
        return False
    if UI_NOISE_RE.match(cleaned) or TIMESTAMP_RE.match(cleaned) or FOLLOWER_RE.match(cleaned):
        return False
    words = cleaned.split()
    if not (1 <= len(words) <= 5):
        return False
    if cleaned.lower().startswith(
        ("we ", "we're", "hiring", "looking ", "hi ", "hello", "interested", "please", "#")
    ):
        return False
    return bool(re.match(r"^[A-Z][A-Za-z .'-]+$", cleaned))


def _is_comment_start(lines: list[str], idx: int) -> bool:
    """
    Detect whether `lines[idx]` starts a new LinkedIn comment block based on
    degree markers, timestamps, or 'Name -> Headline -> Body/Like/Reply' layout.
    """
    line = lines[idx]
    if DEGREE_RE.match(line):
        return True
    if not _looks_like_person_name(line):
        return False

    lookahead = lines[idx + 1 : idx + 5]
    if not lookahead:
        return False
    if any(
        STANDALONE_DEGREE_RE.match(la) or TIMESTAMP_RE.match(la)
        for la in lookahead[:2]
    ):
        return True
    if len(lookahead) >= 2 and any(
        re.match(r"^(?:like|reply|\d+\s+likes?)$", la, re.IGNORECASE)
        for la in lookahead[1:]
    ):
        return True
    return False


class PageTextSplitter:
    """
    Deterministic heuristic splitter for a pasted LinkedIn post page blob.
    Separates (a) author block, (b) post body, and (c) comments list.
    """

    def split(self, raw_blob: str) -> ParseResult:
        text = (raw_blob or "").replace("\r\n", "\n").strip()
        if not text:
            return ParseResult(
                post_body="",
                comments=[],
                parse_confidence=0.0,
                warnings=["No text provided to parse."],
                needs_review=True,
            )

        lines = [ln.strip() for ln in text.splitlines()]
        non_empty = [ln for ln in lines if ln]

        warnings: list[str] = []
        confidence = 0.9

        # Step 1: Detect author header at top of page blob
        author_name: Optional[str] = None
        author_headline: Optional[str] = None
        body_start_idx = 0

        if len(non_empty) >= 2:
            first = non_empty[0]
            deg = DEGREE_RE.match(first)
            if deg:
                author_name = deg.group("name").strip()
                body_start_idx = 1
            elif _looks_like_person_name(first) and (
                len(non_empty) >= 3
                and (
                    STANDALONE_DEGREE_RE.match(non_empty[1])
                    or FOLLOWER_RE.match(non_empty[1])
                    or TIMESTAMP_RE.match(non_empty[1])
                    or (
                        len(non_empty[1]) <= 110
                        and "@" not in non_empty[1]
                        and (
                            TIMESTAMP_RE.match(non_empty[2])
                            or FOLLOWER_RE.match(non_empty[2])
                        )
                    )
                )
            ):
                author_name = first
                body_start_idx = 1

            if author_name:
                saw_meta_footer = False
                while body_start_idx < len(non_empty):
                    cur = non_empty[body_start_idx]
                    if (
                        STANDALONE_DEGREE_RE.match(cur)
                        or FOLLOWER_RE.match(cur)
                        or TIMESTAMP_RE.match(cur)
                        or cur.lower() in {"follow", "following", "connect"}
                    ):
                        if FOLLOWER_RE.match(cur) or TIMESTAMP_RE.match(cur):
                            saw_meta_footer = True
                        body_start_idx += 1
                        continue
                    if (
                        not saw_meta_footer
                        and author_headline is None
                        and len(cur) <= 120
                        and "@" not in cur
                        and not cur.lower().startswith(("we ", "we're", "hiring", "http", "synthetic:"))
                    ):
                        author_headline = cur
                        body_start_idx += 1
                        continue
                    break

        if not author_name:
            confidence -= 0.15
            warnings.append("Could not confidently detect author header.")

        remaining_lines = non_empty[body_start_idx:]

        # Step 2: Locate boundary between post body and comments section
        comment_boundary_idx: Optional[int] = None

        # Explicit divider "---" or "Most relevant" / "Add a comment" / "Comments"
        for idx, ln in enumerate(remaining_lines):
            if COMMENT_SECTION_HEADER_RE.match(ln) or re.match(
                r"^add a comment\.{0,3}$", ln, re.IGNORECASE
            ):
                comment_boundary_idx = idx + 1
                break
            if re.match(r"^\d+\s+comments?$", ln, re.IGNORECASE) and idx > 0:
                # Next non-noise line begins comments
                j = idx + 1
                while j < len(remaining_lines) and UI_NOISE_RE.match(remaining_lines[j]):
                    j += 1
                comment_boundary_idx = j
                break

        # Fallback: look for standard reaction bar ("Like", "Comment", "Repost", "Send")
        if comment_boundary_idx is None:
            for idx, ln in enumerate(remaining_lines):
                if ln.lower() == "like" and idx + 1 < len(remaining_lines):
                    tail = [x.lower() for x in remaining_lines[idx : idx + 4]]
                    if "comment" in tail or "repost" in tail:
                        j = idx + 1
                        while j < len(remaining_lines) and (
                            UI_NOISE_RE.match(remaining_lines[j])
                            or COMMENT_SECTION_HEADER_RE.match(remaining_lines[j])
                        ):
                            j += 1
                        comment_boundary_idx = j
                        break

        # Fallback: detect first comment block header pattern
        if comment_boundary_idx is None and len(remaining_lines) >= 3:
            for idx in range(1, len(remaining_lines)):
                if _is_comment_start(remaining_lines, idx):
                    comment_boundary_idx = idx
                    break

        if comment_boundary_idx is not None:
            post_lines = remaining_lines[:comment_boundary_idx]
            comment_lines = remaining_lines[comment_boundary_idx:]
        else:
            post_lines = remaining_lines
            comment_lines = []
            # If the text actually mentions comments or "---", flag warning
            if "---" in text or re.search(r"\bcomment(?:s)?\b", text, re.IGNORECASE):
                confidence -= 0.25
                warnings.append("could not find comment boundaries")

        # Clean post body of trailing UI noise lines
        cleaned_post_lines = [
            ln
            for ln in post_lines
            if not UI_NOISE_RE.match(ln) and not COMMENT_SECTION_HEADER_RE.match(ln)
        ]
        post_body = "\n".join(cleaned_post_lines).strip()

        # Step 3: Split comment_lines into individual ParsedComment items
        comments = self._split_comments(comment_lines)

        if comment_lines and not comments:
            confidence -= 0.25
            warnings.append("could not find comment boundaries")

        if not post_body:
            confidence -= 0.3
            warnings.append("Post body appears empty after splitting.")

        confidence = max(0.0, min(1.0, round(confidence, 2)))
        return ParseResult(
            author_name=author_name,
            author_headline=author_headline,
            author_company=_extract_company_from_headline(author_headline),
            post_body=post_body,
            comments=comments,
            parse_confidence=confidence,
            warnings=warnings,
            needs_review=confidence < 0.75 or len(warnings) > 0,
        )

    def _split_comments(self, comment_lines: list[str]) -> list[ParsedComment]:
        if not comment_lines:
            return []

        # Remove pure footer noise like "Load more comments" or "Most relevant"
        filtered = [
            ln
            for ln in comment_lines
            if not COMMENT_SECTION_HEADER_RE.match(ln)
            and not re.match(
                r"^(?:load more comments|see more comments|view more comments|add a comment\.{0,3})$",
                ln,
                re.IGNORECASE,
            )
        ]
        if not filtered:
            return []

        # Split by explicit "---" separators if present
        if any(re.match(r"^---+$", ln) for ln in filtered):
            groups: list[list[str]] = []
            cur: list[str] = []
            for ln in filtered:
                if re.match(r"^---+$", ln):
                    if cur:
                        groups.append(cur)
                        cur = []
                else:
                    cur.append(ln)
            if cur:
                groups.append(cur)
            return [self._parse_comment_group(g, idx) for idx, g in enumerate(groups, 1)]

        # Otherwise split by comment header boundaries, skipping each comment's own header lines
        groups = []
        current: list[str] = []
        idx = 0
        while idx < len(filtered):
            ln = filtered[idx]
            if idx > 0 and _is_comment_start(filtered, idx) and current:
                groups.append(current)
                current = [ln]
                idx += 1
                # Consume this comment's own degree/headline/timestamp lines so headline isn't misread as a new comment
                if idx < len(filtered) and STANDALONE_DEGREE_RE.match(filtered[idx]):
                    current.append(filtered[idx])
                    idx += 1
                if (
                    idx + 1 < len(filtered)
                    and len(filtered[idx]) <= 115
                    and "@" not in filtered[idx]
                    and not TIMESTAMP_RE.match(filtered[idx])
                    and TIMESTAMP_RE.match(filtered[idx + 1])
                ):
                    current.append(filtered[idx])
                    idx += 1
                if idx < len(filtered) and TIMESTAMP_RE.match(filtered[idx]):
                    current.append(filtered[idx])
                    idx += 1
                continue
            else:
                if idx == 0 and _is_comment_start(filtered, 0):
                    current.append(ln)
                    idx += 1
                    if idx < len(filtered) and STANDALONE_DEGREE_RE.match(filtered[idx]):
                        current.append(filtered[idx])
                        idx += 1
                    if (
                        idx + 1 < len(filtered)
                        and len(filtered[idx]) <= 115
                        and "@" not in filtered[idx]
                        and not TIMESTAMP_RE.match(filtered[idx])
                        and TIMESTAMP_RE.match(filtered[idx + 1])
                    ):
                        current.append(filtered[idx])
                        idx += 1
                    if idx < len(filtered) and TIMESTAMP_RE.match(filtered[idx]):
                        current.append(filtered[idx])
                        idx += 1
                    continue
                current.append(ln)
                idx += 1
        if current:
            groups.append(current)

        return [self._parse_comment_group(g, idx) for idx, g in enumerate(groups, 1)]

    @staticmethod
    def _parse_comment_group(group: list[str], index: int) -> ParsedComment:
        cleaned = [
            ln
            for ln in group
            if not re.match(
                r"^(?:like|reply|\d+\s+(?:likes?|replies?)|author|see translation)$",
                ln,
                re.IGNORECASE,
            )
        ]
        if not cleaned:
            cleaned = group

        raw_block = "\n".join(cleaned)
        url_m = PROFILE_URL_RE.search(raw_block)
        profile_url = url_m.group(0).rstrip("/") if url_m else None

        author_name: Optional[str] = None
        headline: Optional[str] = None
        body_start = 0

        if cleaned:
            deg = DEGREE_RE.match(cleaned[0])
            if deg:
                author_name = deg.group("name").strip()
                body_start = 1
            elif _looks_like_person_name(cleaned[0]) and len(cleaned) >= 2:
                author_name = cleaned[0]
                body_start = 1

            if author_name:
                while body_start < len(cleaned):
                    cur = cleaned[body_start]
                    if STANDALONE_DEGREE_RE.match(cur) or TIMESTAMP_RE.match(cur):
                        body_start += 1
                        continue
                    if (
                        headline is None
                        and body_start + 1 < len(cleaned)
                        and len(cur) <= 115
                        and "@" not in cur
                        and not cur.lower().startswith("http")
                    ):
                        headline = cur
                        body_start += 1
                        continue
                    break

        body_lines = cleaned[body_start:] or cleaned
        return ParsedComment(
            index=index,
            author_name=author_name,
            headline=headline,
            text="\n".join(body_lines).strip(),
            author_profile_url=profile_url,
        )
