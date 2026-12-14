from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.core.url_normalizer import normalize_linkedin_post_url


CANT_FIND = "Can't Find"

ContentMode = Literal["paste", "file", "screenshot", "api"]
PostStatus = Literal["pending", "completed", "partial", "failed"]
ReviewState = Literal["accepted", "needs_review", "rejected"]
OwnerType = Literal["employer", "recruitment_partner"]
ContactKind = Literal["email", "phone", "url", "company"]
SourceType = Literal["post", "comment", "author_profile", "user_provided"]


class CommentInput(BaseModel):
    author_name: Optional[str] = None
    author_profile_url: Optional[str] = None
    author_headline: Optional[str] = None
    company_name: Optional[str] = None
    email: Optional[str] = None
    contact_number: Optional[str] = None
    text: str = ""


class AnalysePostRequest(BaseModel):
    post_url: str
    post_content: Optional[str] = None
    author_name: Optional[str] = None
    author_profile_url: Optional[str] = None
    author_company: Optional[str] = None
    author_contact_info: Optional[str] = None
    comments_text: Optional[str] = None
    comments: Optional[list[CommentInput]] = None
    content_mode: ContentMode = "paste"
    replace_existing: bool = False
    data_source_mode: Literal[
        "auto",
        "official_api",
        "user_provided",
        "file_import",
        "ocr",
    ] = "auto"

    @field_validator("post_url")
    @classmethod
    def check_post_url(cls, value: str) -> str:
        return normalize_linkedin_post_url(value)


class ParsedCommentInput(BaseModel):
    index: int
    author_name: Optional[str] = None
    headline: Optional[str] = None
    text: str = ""
    author_profile_url: Optional[str] = None


class ContactMatchSchema(BaseModel):
    kind: Literal["email", "phone", "url"]
    value: str
    normalised: str
    original_text: str
    start: int
    end: int
    source: str


class ParsePostRequest(BaseModel):
    raw_blob: Optional[str] = None
    post_body: Optional[str] = None
    author_name: Optional[str] = None
    author_headline: Optional[str] = None
    author_company: Optional[str] = None
    comments: Optional[list[ParsedCommentInput]] = None


class ParsePostResponse(BaseModel):
    author_name: Optional[str] = None
    author_headline: Optional[str] = None
    author_company: Optional[str] = None
    post_body: str
    comments: list[ParsedCommentInput] = Field(default_factory=list)
    parse_confidence: float
    warnings: list[str] = Field(default_factory=list)
    needs_review: bool
    contacts: list[ContactMatchSchema] = Field(default_factory=list)


class PostCreateRequest(BaseModel):
    url: str
    author_name: str = CANT_FIND
    author_profile_url: str = CANT_FIND
    post_content: str = ""
    content_mode: ContentMode = "paste"
    comments_count: int = 0
    status: PostStatus = "completed"
    access_note: Optional[str] = None

    @field_validator("url")
    @classmethod
    def normalize_url(cls, value: str) -> str:
        return normalize_linkedin_post_url(value)


class ExtractionSourceSchema(BaseModel):
    id: str
    post_id: str
    owner_type: OwnerType
    owner_id: str
    field: str
    source_type: SourceType
    comment_index: Optional[int] = None
    snippet: str
    full_text: str = ""
    start_offset: Optional[int] = None
    end_offset: Optional[int] = None

    model_config = {"from_attributes": True}


class EmployerSchema(BaseModel):
    id: str
    post_id: str
    name: str = CANT_FIND
    email: str = CANT_FIND
    contact_number: str = CANT_FIND
    company_name: str = CANT_FIND
    linkedin_profile_url: str = CANT_FIND
    post_url: str
    remark: Literal["EMPLOYERS"] = "EMPLOYERS"
    seen_in_posts_count: int = 1
    sources: list[ExtractionSourceSchema] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class RecruitmentPartnerSchema(BaseModel):
    id: str
    post_id: str
    name: str = CANT_FIND
    email: str = CANT_FIND
    contact_number: str = CANT_FIND
    company_name: str = CANT_FIND
    linkedin_profile_url: str = CANT_FIND
    post_url: str
    remark: Literal["RECRUITMENT PARTNERS"] = "RECRUITMENT PARTNERS"
    confidence: float = 1.0
    signals_json: str = "[]"
    review_state: ReviewState = "accepted"
    seen_in_posts_count: int = 1
    sources: list[ExtractionSourceSchema] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ExtractedContactSchema(BaseModel):
    id: str
    post_id: str
    owner_type: OwnerType
    owner_id: str
    kind: ContactKind
    value: str
    original_text: str

    model_config = {"from_attributes": True}


class BulkDeleteRequest(BaseModel):
    ids: list[str] = Field(default_factory=list)


class EmployerUpdateRequest(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    contact_number: Optional[str] = None
    company_name: Optional[str] = None
    linkedin_profile_url: Optional[str] = None


class RecruitmentPartnerUpdateRequest(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    contact_number: Optional[str] = None
    company_name: Optional[str] = None
    linkedin_profile_url: Optional[str] = None
    review_state: Optional[ReviewState] = None


class AnalysedPostSummarySchema(BaseModel):
    id: str
    url: str
    author_name: str
    author_profile_url: str
    post_content: str
    content_mode: ContentMode
    comments_count: int
    analysed_at: datetime
    status: PostStatus
    access_note: Optional[str] = None
    employer_count: int = 0
    partner_count: int = 0

    model_config = {"from_attributes": True}


class AnalysedPostDetailSchema(AnalysedPostSummarySchema):
    employers: list[EmployerSchema] = Field(default_factory=list)
    recruitment_partners: list[RecruitmentPartnerSchema] = Field(default_factory=list)
    extracted_contacts: list[ExtractedContactSchema] = Field(default_factory=list)
    extraction_sources: list[ExtractionSourceSchema] = Field(default_factory=list)


class ExtractionSummarySchema(BaseModel):
    engine_label: str
    total_comments_processed: int
    accepted_partners_count: int
    needs_review_partners_count: int
    dropped_low_confidence_count: int
    rejected_hallucination_count: int
    duplicates_removed_count: int = 0


class AnalysePostResponse(BaseModel):
    status: Literal[
        "completed",
        "needs_post_content",
        "partial_no_comments",
        "already_analysed",
    ]
    message: Optional[str] = None
    existing_post_id: Optional[str] = None
    existing_analysed_at: Optional[datetime] = None
    comments_notice: Optional[str] = None
    partners_notice: Optional[str] = None
    extraction_summary: Optional[ExtractionSummarySchema] = None
    post: Optional[AnalysedPostDetailSchema] = None
    structured_json: Optional[dict] = None


class DashboardStatsSchema(BaseModel):
    total_posts_analysed: int
    total_employers: int
    total_recruitment_partners: int
    total_records: int


class SettingsSchema(BaseModel):
    ai_provider: str
    ollama_base_url: str
    ollama_model: str
    openai_base_url: str
    openai_model: str
    openai_consent_granted: bool = False
    openai_api_key_configured: bool
    linkedin_api_configured: bool
    linkedin_api_status: str = "Not connected / untested"
    enable_tesseract_ocr: bool = False
    ollama_reachable: bool = False


class AcquiredCommentSchema(BaseModel):
    index: int
    author_name: Optional[str] = None
    author_profile_url: Optional[str] = None
    headline: Optional[str] = None
    text: str


class AccessReportSchema(BaseModel):
    post: Literal["ok", "missing"]
    comments: str
    author_contact_info: Literal["provided", "not_provided"]
    mode: ContentMode
    notes: list[str] = Field(default_factory=list)
    requires_review: bool = False
    comments_count: int = 0
    summary_text: str


class AcquiredContentSchema(BaseModel):
    post_url: str
    post_text: str
    author_name: Optional[str] = None
    author_profile_url: Optional[str] = None
    author_company: Optional[str] = None
    author_contact_info: Optional[str] = None
    comments: list[AcquiredCommentSchema] = Field(default_factory=list)
    access: AccessReportSchema


class AcquirePostRequest(BaseModel):
    post_url: str
    mode: ContentMode = "paste"
    post_text: Optional[str] = None
    comments_text: Optional[str] = None
    author_name: Optional[str] = None
    author_profile_url: Optional[str] = None
    author_company: Optional[str] = None
    author_contact_info: Optional[str] = None
    ocr_reviewed_text: Optional[str] = None

    @field_validator("post_url")
    @classmethod
    def check_post_url(cls, value: str) -> str:
        return normalize_linkedin_post_url(value)


class ParsedCommentInput(BaseModel):
    index: int
    author_name: Optional[str] = None
    headline: Optional[str] = None
    text: str = ""
    author_profile_url: Optional[str] = None


class ContactMatchSchema(BaseModel):
    kind: Literal["email", "phone", "url"]
    value: str
    normalised: str
    original_text: str
    start: int
    end: int
    source: str


class ParsePostRequest(BaseModel):
    raw_blob: Optional[str] = None
    post_body: Optional[str] = None
    author_name: Optional[str] = None
    author_headline: Optional[str] = None
    author_company: Optional[str] = None
    comments: Optional[list[ParsedCommentInput]] = None


class ParsePostResponse(BaseModel):
    author_name: Optional[str] = None
    author_headline: Optional[str] = None
    author_company: Optional[str] = None
    post_body: str
    comments: list[ParsedCommentInput] = Field(default_factory=list)
    parse_confidence: float
    warnings: list[str] = Field(default_factory=list)
    needs_review: bool
    contacts: list[ContactMatchSchema] = Field(default_factory=list)


class SettingsUpdateRequest(BaseModel):
    ai_provider: Optional[
        Literal["auto", "ollama", "rule_based", "deterministic", "openai_compatible"]
    ] = None
    ollama_base_url: Optional[str] = None
    ollama_model: Optional[str] = None
    openai_base_url: Optional[str] = None
    openai_model: Optional[str] = None
    openai_consent_granted: Optional[bool] = None
