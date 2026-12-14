from dataclasses import dataclass, field
import re
from typing import Any, Optional

import httpx

from app.core.config import settings
from app.core.logging import configure_logging, log_event
from app.extraction.contact_regex import ContactMatch, ContactRegexExtractor
from app.extraction.llm_providers import (
    ClassificationCommentInput,
    ClassificationInput,
    LLMClassificationOutput,
    LLMProvider,
    OllamaProvider,
    RuleBasedProvider,
    select_llm_provider,
)
from app.providers.base import Comment, ContentAccessResult
from app.schemas.leadflow import CANT_FIND


logger = configure_logging(settings.LOG_LEVEL)
NO_PARTNERS_MSG = "No recruitment partners identified in the available comments."


@dataclass
class FieldAttribution:
    field_name: str
    field_value: str
    contact_kind: Optional[str]  # "email" | "phone" | "url" | "company" | None
    source_type: str  # "post" | "comment" | "author_profile" | "user_provided"
    comment_index: Optional[int]
    snippet: str
    start_offset: Optional[int] = None
    end_offset: Optional[int] = None


@dataclass
class AuthorIdentity:
    name: str = CANT_FIND
    headline: Optional[str] = None
    company_name: str = CANT_FIND
    linkedin_profile_url: str = CANT_FIND
    name_source_type: str = "post"
    company_source_type: str = "post"
    profile_source_type: str = "author_profile"


@dataclass
class ExtractedEmployerResult:
    name: str = CANT_FIND
    email: str = CANT_FIND
    contact_number: str = CANT_FIND
    company_name: str = CANT_FIND
    linkedin_profile_url: str = CANT_FIND
    post_url: str = ""
    remark: str = "EMPLOYERS"
    attributions: list[FieldAttribution] = field(default_factory=list)


@dataclass
class ExtractedPartnerResult:
    name: str = CANT_FIND
    email: str = CANT_FIND
    contact_number: str = CANT_FIND
    company_name: str = CANT_FIND
    linkedin_profile_url: str = CANT_FIND
    post_url: str = ""
    remark: str = "RECRUITMENT PARTNERS"
    confidence: float = 1.0
    signals: list[str] = field(default_factory=list)
    review_state: str = "accepted"
    evidence_snippet: str = ""
    attributions: list[FieldAttribution] = field(default_factory=list)


@dataclass
class ExtractionSummary:
    engine_label: str
    total_comments_processed: int
    accepted_partners_count: int
    needs_review_partners_count: int
    dropped_low_confidence_count: int
    rejected_hallucination_count: int
    duplicates_removed_count: int = 0


@dataclass
class ExtractionPipelineResult:
    employer: ExtractedEmployerResult
    recruitment_partners: list[ExtractedPartnerResult]
    engine_used: str
    summary: ExtractionSummary
    partners_notice: Optional[str] = None

    def to_structured_json(self) -> dict[str, Any]:
        return {
            "employer": {
                "name": self.employer.name,
                "email": self.employer.email,
                "contact_number": self.employer.contact_number,
                "company_name": self.employer.company_name,
                "linkedin_profile_url": self.employer.linkedin_profile_url,
                "post_url": self.employer.post_url,
                "remark": "EMPLOYERS",
            },
            "recruitment_partners": [
                {
                    "name": p.name,
                    "email": p.email,
                    "contact_number": p.contact_number,
                    "company_name": p.company_name,
                    "linkedin_profile_url": p.linkedin_profile_url,
                    "post_url": p.post_url,
                    "remark": "RECRUITMENT PARTNERS",
                    "confidence": p.confidence,
                    "review_state": p.review_state,
                    "signals": p.signals,
                }
                for p in self.recruitment_partners
            ],
        }


def _clean_val(value: Optional[str]) -> str:
    if not value:
        return CANT_FIND
    cleaned = str(value).strip()
    if not cleaned or cleaned.lower() in {
        "n/a",
        "na",
        "none",
        "null",
        "unknown",
        "not available",
        "can't find",
        "cant find",
    }:
        return CANT_FIND
    return cleaned


def _norm_digits(phone: str) -> str:
    return re.sub(r"\D", "", phone or "")


def _make_snippet(text: str, start: int, end: int, radius: int = 32) -> str:
    s = max(0, start - radius)
    e = min(len(text), end + radius)
    return text[s:e].replace("\n", " ").strip()


def _find_literal_span(
    text: str, needle: str
) -> tuple[Optional[int], Optional[int], str]:
    if not text or not needle or needle == CANT_FIND:
        return None, None, ""
    idx = text.lower().find(needle.lower())
    if idx == -1:
        return None, None, ""
    end = idx + len(needle)
    return idx, end, _make_snippet(text, idx, end)


def _infer_author_header_from_post(
    post_text: str,
) -> tuple[Optional[str], Optional[str], Optional[str]]:
    lines = [ln.strip() for ln in post_text.splitlines() if ln.strip()]
    if len(lines) < 3:
        return None, None, None

    first = re.sub(
        r"\s*[•·|]\s*(?:1st|2nd|3rd\+?|\d+[hdwmo]+).*$", "", lines[0]
    ).strip()
    if (
        1 <= len(first.split()) <= 4
        and len(first) <= 50
        and "@" not in first
        and not first.lower().startswith(
            ("we ", "we're", "hiring", "looking", "hi ", "hello", "#", "synthetic:")
        )
        and re.match(r"^[A-Z][A-Za-z .'-]+$", first)
    ):
        second = lines[1]
        if len(second) <= 120 and "@" not in second:
            comp_m = re.search(
                r"\b(?:at|@)\s+([A-Z][A-Za-z0-9 &.,'-]{1,50})", second
            )
            comp = comp_m.group(1).strip(" .,-") if comp_m else None
            return first, second, comp
    return None, None, None


def _infer_company_explicit_from_post(post_text: str) -> Optional[str]:
    """Extract company ONLY when explicitly stated in post text; never from email domain."""
    patterns = [
        r"\b(?:[Ww]e\s+are\s+[Hh]iring\s+at|[Jj]oin\s+us\s+at|[Hh]iring\s+at|[Tt]eam\s+at|[Hh]ere\s+at|[Oo]pen\s+role(?:s)?\s+at)\s+([A-Z][A-Za-z0-9 &.,'-]{1,45})",
        r"\b[Cc]ompany\s*:\s*([A-Z][A-Za-z0-9 &.,'-]{1,45})",
    ]
    for pat in patterns:
        m = re.search(pat, post_text)
        if m:
            company = m.group(1).strip(" .,-!?:;")
            company = re.split(
                r"(?:[.!?]\s+|\s+(?:for|in|as|is|we|to)\b)",
                company,
                maxsplit=1,
            )[0].strip(" .,-")
            if 2 <= len(company) <= 50:
                return company
    return None


def _infer_company_explicit_from_comment(c: Comment) -> Optional[str]:
    combined = "\n".join(p for p in [c.headline or "", c.text] if p)
    patterns = [
        r"(?:from|at|with|representing|@)\s+([A-Z][A-Za-z0-9 &.,'-]{1,50}(?:Staffing|Recruit\w*|Talent|Solutions|Consulting|Consultancy|Partners|Group|Services|Inc|LLC|Pvt|Ltd)?)",
        r"\b([A-Z][A-Za-z0-9 &'-]{1,40}\s+(?:Staffing|Recruiting|Recruitment|Talent\s+Solutions|Consultancy|Search\s+Partners))\b",
    ]
    for pat in patterns:
        m = re.search(pat, combined)
        if m:
            candidate = m.group(1).strip(" .,-!?:;")
            candidate = re.split(
                r"\s+(?:and\s+we|we\s+have|can\s+help|is\s+ready|here)\b",
                candidate,
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0].strip(" .,-")
            if 2 <= len(candidate) <= 60 and candidate.lower() not in {
                "we",
                "our",
                "the",
            }:
                return candidate
    return None


class ExtractionPipeline:
    """
    Staged AI + deterministic extraction pipeline:
    POST CONTENT -> AUTHOR IDENTIFICATION -> EMPLOYER EXTRACTION
    -> COMMENT PROCESSING -> RECRUITMENT PARTNER CLASSIFICATION
    -> CONTACT EXTRACTION -> EVIDENCE GUARD -> DUPLICATE DETECTION
    """

    def __init__(self, regex_extractor: Optional[ContactRegexExtractor] = None) -> None:
        self.regex = regex_extractor or ContactRegexExtractor()

    async def is_ollama_reachable(self, base_url: Optional[str] = None) -> bool:
        provider = OllamaProvider(
            base_url=base_url or settings.OLLAMA_BASE_URL,
            model=settings.OLLAMA_MODEL,
        )
        return await provider.is_reachable()

    # Stage 1 & 2: Author Identification
    def stage_identify_author(self, access: ContentAccessResult) -> AuthorIdentity:
        inferred_name, inferred_headline, inferred_comp = _infer_author_header_from_post(
            access.post_content
        )

        name = _clean_val(access.author_name or inferred_name)
        name_src = "user_provided" if access.author_name else "post"

        explicit_comp = _clean_val(
            access.author_company
            or inferred_comp
            or _infer_company_explicit_from_post(access.post_content)
        )
        comp_src = "user_provided" if access.author_company else "post"

        profile_url = CANT_FIND
        profile_src = "author_profile"
        if access.author_profile_url and access.author_profile_url.strip():
            profile_url = access.author_profile_url.strip()
            profile_src = "user_provided"
        else:
            author_matches = self.regex.extract(
                access.author_contact_info or "", source="author_profile"
            )
            url_hit = next((m for m in author_matches if m.kind == "url"), None)
            if url_hit:
                profile_url = url_hit.normalised

        return AuthorIdentity(
            name=name,
            headline=inferred_headline,
            company_name=explicit_comp,
            linkedin_profile_url=profile_url,
            name_source_type=name_src,
            company_source_type=comp_src,
            profile_source_type=profile_src,
        )

    # Stage 3: Employer Extraction (contacts strictly from ContactRegexExtractor)
    def stage_extract_employer(
        self, access: ContentAccessResult, author: AuthorIdentity
    ) -> tuple[ExtractedEmployerResult, list[ContactMatch], list[ContactMatch]]:
        post_matches = self.regex.extract(access.post_content, source="post")
        author_matches = self.regex.extract(
            access.author_contact_info or "", source="author_profile"
        )

        attributions: list[FieldAttribution] = []

        if author.name != CANT_FIND:
            s, e, snip = (
                (0, len(author.name), author.name)
                if author.name_source_type == "user_provided"
                else _find_literal_span(access.post_content, author.name)
            )
            attributions.append(
                FieldAttribution(
                    "name",
                    author.name,
                    None,
                    author.name_source_type,
                    None,
                    snip or author.name,
                    s,
                    e,
                )
            )

        if author.company_name != CANT_FIND:
            s, e, snip = (
                (0, len(author.company_name), author.company_name)
                if author.company_source_type == "user_provided"
                else _find_literal_span(access.post_content, author.company_name)
            )
            attributions.append(
                FieldAttribution(
                    "company_name",
                    author.company_name,
                    "company",
                    author.company_source_type,
                    None,
                    snip or author.company_name,
                    s,
                    e,
                )
            )

        if author.linkedin_profile_url != CANT_FIND:
            if author.profile_source_type == "user_provided":
                attributions.append(
                    FieldAttribution(
                        "linkedin_profile_url",
                        author.linkedin_profile_url,
                        "url",
                        "user_provided",
                        None,
                        author.linkedin_profile_url,
                        0,
                        len(author.linkedin_profile_url),
                    )
                )
            else:
                url_hit = next((m for m in author_matches if m.kind == "url"), None)
                attributions.append(
                    FieldAttribution(
                        "linkedin_profile_url",
                        author.linkedin_profile_url,
                        "url",
                        "author_profile",
                        None,
                        url_hit.original_text if url_hit else author.linkedin_profile_url,
                        url_hit.start if url_hit else None,
                        url_hit.end if url_hit else None,
                    )
                )

        # Pick email & phone from regex hits in priority order: post -> author_profile
        all_emails = [m for m in post_matches if m.kind == "email"] + [
            m for m in author_matches if m.kind == "email"
        ]
        all_phones = [m for m in post_matches if m.kind == "phone"] + [
            m for m in author_matches if m.kind == "phone"
        ]

        emp_email = CANT_FIND
        if all_emails:
            hit = all_emails[0]
            emp_email = hit.normalised
            text_blob = (
                access.post_content
                if hit.source == "post"
                else (access.author_contact_info or "")
            )
            attributions.append(
                FieldAttribution(
                    "email",
                    emp_email,
                    "email",
                    hit.source,
                    None,
                    _make_snippet(text_blob, hit.start, hit.end),
                    hit.start,
                    hit.end,
                )
            )

        emp_phone = CANT_FIND
        if all_phones:
            hit = all_phones[0]
            emp_phone = hit.value
            text_blob = (
                access.post_content
                if hit.source == "post"
                else (access.author_contact_info or "")
            )
            attributions.append(
                FieldAttribution(
                    "contact_number",
                    emp_phone,
                    "phone",
                    hit.source,
                    None,
                    _make_snippet(text_blob, hit.start, hit.end),
                    hit.start,
                    hit.end,
                )
            )

        employer = ExtractedEmployerResult(
            name=author.name,
            email=emp_email,
            contact_number=emp_phone,
            company_name=author.company_name,
            linkedin_profile_url=author.linkedin_profile_url,
            post_url=access.post_url,
            remark="EMPLOYERS",
            attributions=attributions,
        )
        return employer, post_matches, author_matches

    # Stage 4: Comment Processing & Regex Hit Collection
    def stage_process_comments(
        self, comments: list[Comment]
    ) -> tuple[list[ClassificationCommentInput], dict[int, list[ContactMatch]]]:
        inputs: list[ClassificationCommentInput] = []
        comment_matches: dict[int, list[ContactMatch]] = {}

        for c in comments:
            blob = "\n".join(p for p in [c.headline or "", c.text] if p)
            hits = self.regex.extract(blob, source=f"comment:{c.index}")
            comment_matches[c.index] = hits
            inputs.append(
                ClassificationCommentInput(
                    index=c.index,
                    author_name=c.author_name,
                    headline=c.headline,
                    text=c.text,
                    regex_emails=[m.normalised for m in hits if m.kind == "email"],
                    regex_phones=[m.value for m in hits if m.kind == "phone"],
                    regex_urls=[m.normalised for m in hits if m.kind == "url"],
                )
            )
        return inputs, comment_matches

    # Stage 5: Recruitment Partner Classification
    async def stage_classify_partners(
        self,
        classification_input: ClassificationInput,
        *,
        llm_provider: Optional[LLMProvider] = None,
        ai_mode: str = "auto",
        ollama_base_url: str = settings.OLLAMA_BASE_URL,
        ollama_model: str = settings.OLLAMA_MODEL,
        openai_base_url: str = settings.OPENAI_BASE_URL,
        openai_model: str = settings.OPENAI_MODEL,
        openai_consent_granted: bool = False,
    ) -> tuple[LLMClassificationOutput, str]:
        if llm_provider is not None:
            out = await llm_provider.classify(classification_input)
            return out, llm_provider.provider_label

        provider, is_auto = select_llm_provider(
            mode=ai_mode,
            ollama_base_url=ollama_base_url,
            ollama_model=ollama_model,
            openai_base_url=openai_base_url,
            openai_model=openai_model,
            openai_consent_granted=openai_consent_granted,
        )
        if isinstance(provider, RuleBasedProvider):
            return await provider.classify(classification_input), provider.provider_label

        try:
            out = await provider.classify(classification_input)
            return out, provider.provider_label
        except (httpx.HTTPError, PermissionError, ValueError, Exception):
            if is_auto or isinstance(provider, OllamaProvider):
                fallback = RuleBasedProvider(label="Rule-based (LLM unavailable)")
                return await fallback.classify(classification_input), fallback.provider_label
            fallback = RuleBasedProvider(label="Rule-based (LLM unavailable)")
            return await fallback.classify(classification_input), fallback.provider_label

    # Stage 6 & 7: Contact Selection + EVIDENCE GUARD (Anti-Hallucination)
    def stage_apply_evidence_guard(
        self,
        *,
        access: ContentAccessResult,
        employer: ExtractedEmployerResult,
        post_matches: list[ContactMatch],
        author_matches: list[ContactMatch],
        comment_matches: dict[int, list[ContactMatch]],
        llm_output: LLMClassificationOutput,
    ) -> tuple[ExtractedEmployerResult, list[ExtractedPartnerResult], int, int]:
        rejected_hallucinations = 0
        dropped_low_confidence = 0

        def _reject(owner_type: str, field_name: str) -> None:
            nonlocal rejected_hallucinations
            rejected_hallucinations += 1
            log_event(
                logger,
                "rejected_hallucination",
                owner_type=owner_type,
                field=field_name,
                count=rejected_hallucinations,
            )

        # --- Guard Employer LLM suggestions ---
        # Allowed source text for employer company: post_text, author_headline, author_contact_info (NEVER email domain!)
        employer_company_corpus = "\n".join(
            p
            for p in [
                access.post_content,
                access.author_company or "",
                access.author_contact_info or "",
            ]
            if p
        )
        if llm_output.employer_company:
            cand_comp = _clean_val(llm_output.employer_company)
            if cand_comp != CANT_FIND:
                if cand_comp.lower() in employer_company_corpus.lower():
                    if employer.company_name == CANT_FIND:
                        employer.company_name = cand_comp
                        s, e, snip = _find_literal_span(access.post_content, cand_comp)
                        employer.attributions.append(
                            FieldAttribution(
                                "company_name",
                                cand_comp,
                                "company",
                                "post",
                                None,
                                snip or cand_comp,
                                s,
                                e,
                            )
                        )
                else:
                    _reject("employer", "company_name")

        allowed_emp_emails = {
            m.normalised.lower(): m for m in (post_matches + author_matches) if m.kind == "email"
        }
        if llm_output.employer_chosen_email:
            cand_email = _clean_val(llm_output.employer_chosen_email).lower()
            if cand_email != CANT_FIND.lower():
                if cand_email in allowed_emp_emails:
                    employer.email = cand_email
                else:
                    _reject("employer", "email")
                    if employer.email not in allowed_emp_emails:
                        employer.email = CANT_FIND

        allowed_emp_phones = {
            m.normalised: m for m in (post_matches + author_matches) if m.kind == "phone"
        }
        if llm_output.employer_chosen_phone:
            cand_phone = _clean_val(llm_output.employer_chosen_phone)
            if cand_phone != CANT_FIND:
                if _norm_digits(cand_phone) in {
                    _norm_digits(k) for k in allowed_emp_phones
                }:
                    employer.contact_number = cand_phone
                else:
                    _reject("employer", "contact_number")
                    if _norm_digits(employer.contact_number) not in {
                        _norm_digits(k) for k in allowed_emp_phones
                    }:
                        employer.contact_number = CANT_FIND

        # --- Guard Recruitment Partners ---
        comments_by_idx = {c.index: c for c in access.comments}
        partners: list[ExtractedPartnerResult] = []

        for item in llm_output.partners:
            if not item.is_recruitment_partner or item.confidence < 0.4:
                if item.is_recruitment_partner and item.confidence < 0.4:
                    dropped_low_confidence += 1
                continue

            comment = comments_by_idx.get(item.index)
            if not comment:
                continue

            review_state = "accepted" if item.confidence >= 0.75 else "needs_review"
            comment_blob = "\n".join(
                p
                for p in [
                    comment.author_name or "",
                    comment.headline or "",
                    comment.company_name or "",
                    comment.text,
                ]
                if p
            )
            hits = comment_matches.get(comment.index, [])
            email_hits = {m.normalised.lower(): m for m in hits if m.kind == "email"}
            phone_hits = {_norm_digits(m.value): m for m in hits if m.kind == "phone"}
            url_hits = {m.normalised.lower(): m for m in hits if m.kind == "url"}

            p_name = _clean_val(comment.author_name)
            if p_name != CANT_FIND and p_name.lower() not in comment_blob.lower():
                p_name = CANT_FIND

            # Email: must come from regex hits (or structured CSV email present literally)
            p_email = CANT_FIND
            email_hit: Optional[ContactMatch] = None
            if item.chosen_email and _clean_val(item.chosen_email) != CANT_FIND:
                cand_e = item.chosen_email.strip().lower()
                if cand_e in email_hits:
                    p_email = cand_e
                    email_hit = email_hits[cand_e]
                else:
                    _reject("recruitment_partner", "email")
            elif email_hits:
                first_key = next(iter(email_hits))
                email_hit = email_hits[first_key]
                p_email = email_hit.normalised
            elif comment.email and comment.email.strip():
                p_email = comment.email.strip().lower()

            # Phone: must come from regex hits
            p_phone = CANT_FIND
            phone_hit: Optional[ContactMatch] = None
            if item.chosen_phone and _clean_val(item.chosen_phone) != CANT_FIND:
                digits = _norm_digits(item.chosen_phone)
                if digits in phone_hits:
                    phone_hit = phone_hits[digits]
                    p_phone = phone_hit.value
                else:
                    _reject("recruitment_partner", "contact_number")
            elif phone_hits:
                first_key = next(iter(phone_hits))
                phone_hit = phone_hits[first_key]
                p_phone = phone_hit.value
            elif comment.contact_number and comment.contact_number.strip():
                p_phone = comment.contact_number.strip()

            # URL: must literally exist in comment or comment.author_profile_url
            p_url = CANT_FIND
            url_hit: Optional[ContactMatch] = None
            if item.chosen_profile_url and _clean_val(item.chosen_profile_url) != CANT_FIND:
                cand_u = item.chosen_profile_url.strip().rstrip("/").lower()
                if cand_u in url_hits or (
                    comment.author_profile_url
                    and cand_u == comment.author_profile_url.strip().rstrip("/").lower()
                ):
                    p_url = item.chosen_profile_url.strip().rstrip("/")
                    url_hit = url_hits.get(cand_u)
                else:
                    _reject("recruitment_partner", "linkedin_profile_url")
            elif url_hits:
                first_key = next(iter(url_hits))
                url_hit = url_hits[first_key]
                p_url = url_hit.normalised
            elif comment.author_profile_url and comment.author_profile_url.strip():
                p_url = comment.author_profile_url.strip().rstrip("/")

            # Company name: MUST be literally present in comment text/headline/company_name
            p_company = CANT_FIND
            if item.company_name and _clean_val(item.company_name) != CANT_FIND:
                cand_c = _clean_val(item.company_name)
                if cand_c.lower() in comment_blob.lower():
                    p_company = cand_c
                else:
                    _reject("recruitment_partner", "company_name")
            if p_company == CANT_FIND:
                explicit_c = _clean_val(
                    comment.company_name or _infer_company_explicit_from_comment(comment)
                )
                if explicit_c != CANT_FIND and explicit_c.lower() in comment_blob.lower():
                    p_company = explicit_c

            # Evidence snippet guard
            snippet_ev = (item.evidence_snippet or "").strip()
            if snippet_ev and snippet_ev.lower() not in comment_blob.lower():
                snippet_ev = comment.text[:180]
            if not snippet_ev:
                snippet_ev = comment.text[:180]

            # Build extraction_sources attributions for EVERY non-"Can't Find" field
            attributions: list[FieldAttribution] = []
            if p_name != CANT_FIND:
                s, e, snip = _find_literal_span(comment_blob, p_name)
                attributions.append(
                    FieldAttribution(
                        "name", p_name, None, "comment", comment.index, snip or p_name, s, e
                    )
                )
            if p_email != CANT_FIND:
                attributions.append(
                    FieldAttribution(
                        "email",
                        p_email,
                        "email",
                        "comment",
                        comment.index,
                        _make_snippet(comment_blob, email_hit.start, email_hit.end)
                        if email_hit
                        else p_email,
                        email_hit.start if email_hit else None,
                        email_hit.end if email_hit else None,
                    )
                )
            if p_phone != CANT_FIND:
                attributions.append(
                    FieldAttribution(
                        "contact_number",
                        p_phone,
                        "phone",
                        "comment",
                        comment.index,
                        _make_snippet(comment_blob, phone_hit.start, phone_hit.end)
                        if phone_hit
                        else p_phone,
                        phone_hit.start if phone_hit else None,
                        phone_hit.end if phone_hit else None,
                    )
                )
            if p_company != CANT_FIND:
                s, e, snip = _find_literal_span(comment_blob, p_company)
                attributions.append(
                    FieldAttribution(
                        "company_name",
                        p_company,
                        "company",
                        "comment",
                        comment.index,
                        snip or p_company,
                        s,
                        e,
                    )
                )
            if p_url != CANT_FIND:
                attributions.append(
                    FieldAttribution(
                        "linkedin_profile_url",
                        p_url,
                        "url",
                        "comment",
                        comment.index,
                        _make_snippet(comment_blob, url_hit.start, url_hit.end)
                        if url_hit
                        else p_url,
                        url_hit.start if url_hit else None,
                        url_hit.end if url_hit else None,
                    )
                )

            partners.append(
                ExtractedPartnerResult(
                    name=p_name,
                    email=p_email,
                    contact_number=p_phone,
                    company_name=p_company,
                    linkedin_profile_url=p_url,
                    post_url=access.post_url,
                    remark="RECRUITMENT PARTNERS",
                    confidence=round(item.confidence, 2),
                    signals=item.signals,
                    review_state=review_state,
                    evidence_snippet=snippet_ev,
                    attributions=attributions,
                )
            )

        return employer, partners, rejected_hallucinations, dropped_low_confidence

    # Stage 8: Duplicate Detection (within the same post only)
    @staticmethod
    def stage_deduplicate_partners(
        partners: list[ExtractedPartnerResult],
    ) -> tuple[list[ExtractedPartnerResult], int]:
        """
        Match on email, else phone, else profile URL, else (name + company).
        Keep the record with the most filled fields, fill any remaining gaps,
        and union source references. Returns (deduped_list, duplicates_removed_count).
        """

        def _filled_count(p: ExtractedPartnerResult) -> int:
            return sum(
                1
                for val in (
                    p.name,
                    p.email,
                    p.contact_number,
                    p.company_name,
                    p.linkedin_profile_url,
                )
                if val and val != CANT_FIND
            )

        def _union_attributions(
            target: ExtractedPartnerResult, source: ExtractedPartnerResult
        ) -> None:
            existing_keys = {
                (a.field_name, a.field_value, a.source_type, a.comment_index)
                for a in target.attributions
            }
            for attr in source.attributions:
                k = (attr.field_name, attr.field_value, attr.source_type, attr.comment_index)
                if k not in existing_keys:
                    target.attributions.append(attr)
                    existing_keys.add(k)

        unique: list[ExtractedPartnerResult] = []
        duplicates_removed = 0

        for candidate in partners:
            match_idx: Optional[int] = None
            c_email = candidate.email.lower()
            c_phone = _norm_digits(candidate.contact_number)
            c_url = candidate.linkedin_profile_url.lower().rstrip("/")
            c_name = candidate.name.lower()
            c_comp = candidate.company_name.lower()

            for idx, existing in enumerate(unique):
                e_email = existing.email.lower()
                e_phone = _norm_digits(existing.contact_number)
                e_url = existing.linkedin_profile_url.lower().rstrip("/")
                e_name = existing.name.lower()
                e_comp = existing.company_name.lower()

                matched = False
                if c_email != CANT_FIND.lower() and e_email != CANT_FIND.lower():
                    matched = c_email == e_email
                elif len(c_phone) >= 8 and len(e_phone) >= 8:
                    matched = c_phone == e_phone
                elif c_url != CANT_FIND.lower() and e_url != CANT_FIND.lower():
                    matched = c_url == e_url
                elif (
                    c_name != CANT_FIND.lower()
                    and e_name != CANT_FIND.lower()
                    and c_comp != CANT_FIND.lower()
                    and e_comp != CANT_FIND.lower()
                ):
                    matched = c_name == e_name and c_comp == e_comp

                if matched:
                    match_idx = idx
                    break

            if match_idx is not None:
                duplicates_removed += 1
                existing = unique[match_idx]
                if _filled_count(candidate) > _filled_count(existing):
                    winner, loser = candidate, existing
                    unique[match_idx] = winner
                else:
                    winner, loser = existing, candidate

                for attr in (
                    "name",
                    "email",
                    "contact_number",
                    "company_name",
                    "linkedin_profile_url",
                ):
                    if (
                        getattr(winner, attr) == CANT_FIND
                        and getattr(loser, attr) != CANT_FIND
                    ):
                        setattr(winner, attr, getattr(loser, attr))

                winner.signals = list(dict.fromkeys(winner.signals + loser.signals))
                winner.confidence = max(winner.confidence, loser.confidence)
                _union_attributions(winner, loser)
            else:
                unique.append(candidate)

        return unique, duplicates_removed

    async def run(
        self,
        access: ContentAccessResult,
        *,
        llm_provider: Optional[LLMProvider] = None,
        ai_mode: str = "auto",
        ollama_base_url: str = settings.OLLAMA_BASE_URL,
        ollama_model: str = settings.OLLAMA_MODEL,
        openai_base_url: str = settings.OPENAI_BASE_URL,
        openai_model: str = settings.OPENAI_MODEL,
        openai_consent_granted: bool = False,
    ) -> ExtractionPipelineResult:
        author = self.stage_identify_author(access)
        employer, post_matches, author_matches = self.stage_extract_employer(
            access, author
        )
        comment_inputs, comment_matches = self.stage_process_comments(
            access.comments
        )

        cls_input = ClassificationInput(
            post_text=access.post_content,
            author_name=None if author.name == CANT_FIND else author.name,
            author_headline=author.headline,
            post_regex_emails=[m.normalised for m in post_matches if m.kind == "email"],
            post_regex_phones=[m.value for m in post_matches if m.kind == "phone"],
            comments=comment_inputs,
        )

        llm_output, engine_label = await self.stage_classify_partners(
            cls_input,
            llm_provider=llm_provider,
            ai_mode=ai_mode,
            ollama_base_url=ollama_base_url,
            ollama_model=ollama_model,
            openai_base_url=openai_base_url,
            openai_model=openai_model,
            openai_consent_granted=openai_consent_granted,
        )

        employer, partners, rejected_cnt, dropped_cnt = (
            self.stage_apply_evidence_guard(
                access=access,
                employer=employer,
                post_matches=post_matches,
                author_matches=author_matches,
                comment_matches=comment_matches,
                llm_output=llm_output,
            )
        )
        deduped_partners, dups_removed = self.stage_deduplicate_partners(partners)

        accepted_cnt = sum(1 for p in deduped_partners if p.review_state == "accepted")
        needs_rev_cnt = sum(
            1 for p in deduped_partners if p.review_state == "needs_review"
        )

        summary = ExtractionSummary(
            engine_label=engine_label,
            total_comments_processed=len(access.comments),
            accepted_partners_count=accepted_cnt,
            needs_review_partners_count=needs_rev_cnt,
            dropped_low_confidence_count=dropped_cnt,
            rejected_hallucination_count=rejected_cnt,
            duplicates_removed_count=dups_removed,
        )

        return ExtractionPipelineResult(
            employer=employer,
            recruitment_partners=deduped_partners,
            engine_used=engine_label,
            summary=summary,
            partners_notice=None if deduped_partners else NO_PARTNERS_MSG,
        )
