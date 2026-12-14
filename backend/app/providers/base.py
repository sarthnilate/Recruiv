from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal, Optional


UNABLE_TO_ACCESS_POST_MSG = (
    "Unable to access this LinkedIn post. Please provide the accessible post content."
)
COMMENTS_NOT_ACCESSIBLE_MSG = (
    "Comments are not accessible. You can paste or upload the comments to continue."
)


class NotAuthorisedError(Exception):
    """Raised when an external LinkedIn API integration is not authorised."""


@dataclass
class Comment:
    index: int
    author_name: Optional[str] = None
    author_profile_url: Optional[str] = None
    headline: Optional[str] = None
    text: str = ""
    company_name: Optional[str] = None
    email: Optional[str] = None
    contact_number: Optional[str] = None


@dataclass
class AccessReport:
    post: Literal["ok", "missing"]
    comments: str  # "ok(n)" or "missing"
    author_contact_info: Literal["provided", "not_provided"]
    mode: Literal["paste", "file", "screenshot", "api"]
    notes: list[str] = field(default_factory=list)
    requires_review: bool = False
    comments_count: int = 0

    def summary_text(self) -> str:
        post_part = "Post ✔" if self.post == "ok" else "Post ✕"
        if self.comments.startswith("ok("):
            verb = "pasted" if self.mode == "paste" else "imported"
            comments_part = f"Comments: {self.comments_count} {verb}"
        else:
            comments_part = "Comments: missing"
        profile_part = (
            "Profile contact info: provided"
            if self.author_contact_info == "provided"
            else "Profile contact info: not provided"
        )
        return f"{post_part} · {comments_part} · {profile_part}"


@dataclass
class AcquiredContent:
    post_url: str
    post_text: str
    author_name: Optional[str] = None
    author_profile_url: Optional[str] = None
    author_company: Optional[str] = None
    author_contact_info: Optional[str] = None
    comments: list[Comment] = field(default_factory=list)
    access: AccessReport = field(
        default_factory=lambda: AccessReport(
            post="missing",
            comments="missing",
            author_contact_info="not_provided",
            mode="paste",
        )
    )


@dataclass
class AcquireInput:
    post_url: str
    mode: Literal["paste", "file", "screenshot", "api"] = "paste"
    post_text: Optional[str] = None
    comments_text: Optional[str] = None
    author_name: Optional[str] = None
    author_profile_url: Optional[str] = None
    author_company: Optional[str] = None
    author_contact_info: Optional[str] = None
    comments: list[Comment] = field(default_factory=list)
    file_name: Optional[str] = None
    file_bytes: Optional[bytes] = None
    ocr_reviewed_text: Optional[str] = None


# Backwards-compatible aliases used by extraction engine
NormalizedComment = Comment


@dataclass
class RawSourceRecord:
    source_ref: str
    source_label: str
    raw_excerpt: str


@dataclass
class ContentAccessResult:
    post_url: str
    post_accessible: bool
    comments_accessible: bool
    data_source: str
    post_content: str = ""
    author_name: Optional[str] = None
    author_profile_url: Optional[str] = None
    author_company: Optional[str] = None
    author_contact_info: Optional[str] = None
    comments: list[Comment] = field(default_factory=list)
    sources: list[RawSourceRecord] = field(default_factory=list)
    error_message: Optional[str] = None
    comments_notice: Optional[str] = None


class ContentProvider(ABC):
    """Abstract data-access interface decoupled from AI extraction."""

    mode: Literal["paste", "file", "screenshot", "api"]

    @abstractmethod
    async def acquire(self, data: AcquireInput) -> AcquiredContent:
        """Acquire content and return AcquiredContent with an AccessReport."""


def build_access_report(
    *,
    post_text: str,
    comments: list[Comment],
    author_contact_info: Optional[str],
    mode: Literal["paste", "file", "screenshot", "api"],
    extra_notes: Optional[list[str]] = None,
    requires_review: bool = False,
) -> AccessReport:
    has_post = bool((post_text or "").strip())
    has_comments = len(comments) > 0
    has_profile_contact = bool((author_contact_info or "").strip())

    notes: list[str] = []
    if not has_post:
        notes.append(UNABLE_TO_ACCESS_POST_MSG)
    if has_post and not has_comments:
        notes.append(COMMENTS_NOT_ACCESSIBLE_MSG)
    if extra_notes:
        notes.extend(extra_notes)

    return AccessReport(
        post="ok" if has_post else "missing",
        comments=f"ok({len(comments)})" if has_comments else "missing",
        author_contact_info="provided" if has_profile_contact else "not_provided",
        mode=mode,
        notes=notes,
        requires_review=requires_review,
        comments_count=len(comments),
    )
