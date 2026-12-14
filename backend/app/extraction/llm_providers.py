from abc import ABC, abstractmethod
import json
import re
from typing import Optional

import httpx
from pydantic import BaseModel, Field

from app.core.config import settings
from app.providers.base import Comment


class ClassificationCommentInput(BaseModel):
    index: int
    author_name: Optional[str] = None
    headline: Optional[str] = None
    text: str
    regex_emails: list[str] = Field(default_factory=list)
    regex_phones: list[str] = Field(default_factory=list)
    regex_urls: list[str] = Field(default_factory=list)


class ClassificationInput(BaseModel):
    post_text: str
    author_name: Optional[str] = None
    author_headline: Optional[str] = None
    post_regex_emails: list[str] = Field(default_factory=list)
    post_regex_phones: list[str] = Field(default_factory=list)
    comments: list[ClassificationCommentInput] = Field(default_factory=list)


class PartnerClassificationItem(BaseModel):
    index: int
    is_recruitment_partner: bool
    confidence: float = Field(ge=0.0, le=1.0)
    signals: list[str] = Field(default_factory=list)
    company_name: Optional[str] = None
    evidence_snippet: str = ""
    chosen_email: Optional[str] = None
    chosen_phone: Optional[str] = None
    chosen_profile_url: Optional[str] = None


class LLMClassificationOutput(BaseModel):
    employer_name: Optional[str] = None
    employer_company: Optional[str] = None
    employer_chosen_email: Optional[str] = None
    employer_chosen_phone: Optional[str] = None
    partners: list[PartnerClassificationItem] = Field(default_factory=list)


class LLMProvider(ABC):
    """Abstract interface for AI classification providers."""

    provider_label: str

    @abstractmethod
    async def classify(self, data: ClassificationInput) -> LLMClassificationOutput:
        """Return structured JSON classification validated via Pydantic."""


# --- Rule-based fallback signals ---
STRONG_PARTNER_PATTERNS = [
    r"\brecruitment\s+agenc(?:y|ies)\b",
    r"\bstaffing\s+agenc(?:y|ies)\b",
    r"\brecruitment\s+consultant(?:s)?\b",
    r"\brecruiting\s+consultant(?:s)?\b",
    r"\btalent\s+acquisition\s+vendor(?:s)?\b",
    r"\btalent\s+acquisition\s+partner(?:s)?\b",
    r"\btalent\s+partner(?:s)?\b",
    r"\bbench\s+sales\b",
    r"\bit\s+staffing\b",
    r"\bstaffing\s+partner(?:s)?\b",
    r"\bstaffing\s+firm(?:s)?\b",
    r"\bstaffing\s+solutions?\b",
    r"\bstaffing\s+services\b",
    r"\brecruitment\s+services\b",
    r"\brecruitment\s+firm\b",
    r"\brecruiting\s+firm\b",
    r"\bc2c\b",
    r"\bcorp[\s\-]*to[\s\-]*corp\b",
    r"\brecruitment\s+partner(?:s)?\b",
    r"\bhiring\s+partner(?:s)?\b",
    r"\brpo\b",
    r"\bexecutive\s+search\b",
    r"\bheadhunt(?:er|ing)\b",
    r"\bour\s+consultants\b",
    r"\bwe\s+have\s+(?:pre-?vetted\s+)?(?:candidates|consultants|bench|profiles|talent)\b",
    r"\bwe\s+(?:can\s+)?(?:provide|supply|share|offer)\s+(?:pre-?vetted\s+|qualified\s+)?(?:candidates|profiles|talent|resources|developers|consultants)\b",
    r"\bhotlist\b",
    r"\bplacement\s+(?:agency|services|firm)\b",
    r"\bmanpower\s+(?:agency|consultancy|services|solutions)\b",
]

MODERATE_PARTNER_PATTERNS = [
    r"\bstaffing\b",
    r"\brecruitment\b",
    r"\bconsultancy\b",
    r"\bbench\b",
    r"\bw2\b",
    r"\btechnical\s+recruiter\b",
    r"\bsourcing\s+partner\b",
]

JOB_SEEKER_ONLY_RE = re.compile(
    r"\b(?:i\s+am\s+interested|interested\s+in\s+(?:this|the)\s+(?:role|job|position)|"
    r"looking\s+for\s+(?:a\s+)?(?:job|role|opportunity|position)|"
    r"open\s+to\s+work|here\s+is\s+my\s+resume|please\s+find\s+my\s+(?:cv|resume)|"
    r"check\s+my\s+(?:cv|resume|profile)|dm\s+me|cfbr|commenting\s+for\s+better\s+reach)\b",
    re.IGNORECASE,
)


def _extract_company_literal_from_comment(c: ClassificationCommentInput) -> Optional[str]:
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


class RuleBasedProvider(LLMProvider):
    """Deterministic keyword-signal fallback classifier."""

    def __init__(self, label: str = "Rule-based (LLM unavailable)") -> None:
        self.provider_label = label

    async def classify(self, data: ClassificationInput) -> LLMClassificationOutput:
        partners: list[PartnerClassificationItem] = []

        for c in data.comments:
            combined = "\n".join(p for p in [c.headline or "", c.text] if p)
            strong_hits = [
                m.group(0).strip()
                for pat in STRONG_PARTNER_PATTERNS
                for m in re.finditer(pat, combined, re.IGNORECASE)
            ]
            moderate_hits = [
                m.group(0).strip()
                for pat in MODERATE_PARTNER_PATTERNS
                for m in re.finditer(pat, combined, re.IGNORECASE)
            ]

            all_signals = list(dict.fromkeys(strong_hits + moderate_hits))
            if not all_signals:
                # Plain job seekers / irrelevant comments -> not a partner
                if JOB_SEEKER_ONLY_RE.search(combined):
                    partners.append(
                        PartnerClassificationItem(
                            index=c.index,
                            is_recruitment_partner=False,
                            confidence=0.1,
                            signals=[],
                            evidence_snippet=c.text[:140],
                        )
                    )
                continue

            unique_strong = {h.lower() for h in strong_hits}
            unique_moderate = {h.lower() for h in moderate_hits}

            if len(unique_strong) >= 2:
                conf = 0.92
            elif len(unique_strong) == 1:
                conf = 0.84
            elif len(unique_moderate) >= 2:
                conf = 0.78
            else:
                # Single moderate keyword (e.g. just "consultancy" or "W2") -> needs_review (0.4-0.75)
                conf = 0.62 if not JOB_SEEKER_ONLY_RE.search(combined) else 0.35

            partners.append(
                PartnerClassificationItem(
                    index=c.index,
                    is_recruitment_partner=conf >= 0.4,
                    confidence=conf,
                    signals=all_signals,
                    company_name=_extract_company_literal_from_comment(c),
                    evidence_snippet=c.text[:180],
                    chosen_email=c.regex_emails[0] if c.regex_emails else None,
                    chosen_phone=c.regex_phones[0] if c.regex_phones else None,
                    chosen_profile_url=c.regex_urls[0] if c.regex_urls else None,
                )
            )

        return LLMClassificationOutput(
            employer_name=data.author_name,
            employer_chosen_email=(
                data.post_regex_emails[0] if data.post_regex_emails else None
            ),
            employer_chosen_phone=(
                data.post_regex_phones[0] if data.post_regex_phones else None
            ),
            partners=partners,
        )


def _build_classification_prompts(data: ClassificationInput) -> list[dict[str, str]]:
    system_prompt = (
        "You are LeadFlow's strict classifier. Return ONLY JSON matching the schema.\n"
        "Rules:\n"
        "1. Employer is always the post author. Only output employer_company if literally stated in post_text or author_headline. NEVER infer company from an email domain.\n"
        "2. For each comment, set is_recruitment_partner=true ONLY if the commenter explicitly identifies as a recruitment agency, staffing agency, recruitment consultant, TA vendor, bench sales recruiter, IT staffing partner, or C2C recruiter.\n"
        "3. Plain job seekers ('interested', 'DM me', 'looking for a job') are NOT recruitment partners (is_recruitment_partner=false, confidence < 0.4).\n"
        "4. You may ONLY pick emails/phones/urls from the provided regex lists; never invent new ones."
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": data.model_dump_json()},
    ]


class OllamaProvider(LLMProvider):
    """Local Ollama provider using JSON-schema constrained output."""

    def __init__(self, base_url: str, model: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.provider_label = f"Ollama ({model})"

    async def is_reachable(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=1.5) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                return resp.status_code == 200
        except httpx.HTTPError:
            return False

    async def classify(self, data: ClassificationInput) -> LLMClassificationOutput:
        schema = LLMClassificationOutput.model_json_schema()
        payload = {
            "model": self.model,
            "messages": _build_classification_prompts(data),
            "format": schema,
            "stream": False,
            "options": {"temperature": 0},
        }
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(f"{self.base_url}/api/chat", json=payload)
            resp.raise_for_status()
            raw = (resp.json().get("message") or {}).get("content") or "{}"
            return LLMClassificationOutput.model_validate_json(raw)


class OpenAICompatibleProvider(LLMProvider):
    """
    Optional external OpenAI-compatible provider.
    Off by default; requires both explicit user consent flag and OPENAI_API_KEY.
    """

    def __init__(
        self, base_url: str, model: str, api_key: str, consent_granted: bool
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.consent_granted = consent_granted
        self.provider_label = f"OpenAI-compatible ({model})"

    async def classify(self, data: ClassificationInput) -> LLMClassificationOutput:
        if not self.consent_granted:
            raise PermissionError(
                "External OpenAI-compatible provider requires explicit user consent in Settings."
            )
        if not self.api_key.strip():
            raise ValueError("OPENAI_API_KEY is not configured.")

        payload = {
            "model": self.model,
            "messages": _build_classification_prompts(data),
            "response_format": {"type": "json_object"},
            "temperature": 0,
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(
                f"{self.base_url}/chat/completions", headers=headers, json=payload
            )
            resp.raise_for_status()
            raw = resp.json()["choices"][0]["message"]["content"]
            return LLMClassificationOutput.model_validate_json(raw)


def select_llm_provider(
    *,
    mode: str,
    ollama_base_url: str,
    ollama_model: str,
    openai_base_url: str,
    openai_model: str,
    openai_consent_granted: bool,
) -> tuple[LLMProvider, bool]:
    """
    Selects the active LLMProvider without performing network I/O yet;
    returns (provider, is_auto_ollama).
    """
    normalized = (mode or "auto").lower()
    if normalized in ("rule_based", "deterministic"):
        return RuleBasedProvider(label="Rule-based"), False
    if normalized == "openai_compatible":
        if openai_consent_granted and (settings.OPENAI_API_KEY or "").strip():
            return (
                OpenAICompatibleProvider(
                    base_url=openai_base_url,
                    model=openai_model,
                    api_key=settings.OPENAI_API_KEY,
                    consent_granted=True,
                ),
                False,
            )
        return RuleBasedProvider(label="Rule-based (LLM unavailable)"), False
    if normalized == "ollama":
        return OllamaProvider(base_url=ollama_base_url, model=ollama_model), False
    # "auto": try Ollama first, fall back cleanly to RuleBasedProvider
    return OllamaProvider(base_url=ollama_base_url, model=ollama_model), True
