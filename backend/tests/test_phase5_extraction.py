from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.db.session import get_db
from app.extraction import (
    NO_PARTNERS_MSG,
    ClassificationInput,
    ExtractionPipeline,
    LLMClassificationOutput,
    LLMProvider,
    OpenAICompatibleProvider,
    PartnerClassificationItem,
    RuleBasedProvider,
)
from app.main import app
from app.providers import Comment, ContentAccessResult


class _DeliberatelyHallucinatingMockLLM(LLMProvider):
    provider_label = "MockLLM (Hallucinating)"

    async def classify(self, data: ClassificationInput) -> LLMClassificationOutput:
        return LLMClassificationOutput(
            employer_name="Maya Lin",
            # Hallucinated company inferred from email domain + fake email/phone
            employer_company="NovaPay Invented Domain Corp",
            employer_chosen_email="ceo@invented-hallucination.example",
            employer_chosen_phone="+1-999-000-9999",
            partners=[
                PartnerClassificationItem(
                    index=1,
                    is_recruitment_partner=True,
                    confidence=0.91,
                    signals=["IT staffing partner"],
                    company_name="Fabricated Staffing LLC",
                    evidence_snippet="Totally made up quote",
                    chosen_email="fake.recruiter@hallucinated.example",
                    chosen_phone="+44-7700-900077",
                    chosen_profile_url="https://www.linkedin.com/in/fake-url-not-in-text",
                ),
                PartnerClassificationItem(
                    index=2,
                    is_recruitment_partner=True,
                    confidence=0.62,  # needs_review band (0.4-0.75)
                    signals=["staffing"],
                    company_name="Orbit Staffing",
                    evidence_snippet="Orbit Staffing has candidates",
                ),
                PartnerClassificationItem(
                    index=3,
                    is_recruitment_partner=True,
                    confidence=0.25,  # < 0.4 -> must be dropped and counted
                    signals=["interested"],
                    evidence_snippet="Interested!",
                ),
            ],
        )


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_phase5.db"
    engine = create_engine(
        f"sqlite:///{db_file}", connect_args={"check_same_thread": False}
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_evidence_guard_catches_deliberate_llm_hallucinations():
    pipeline = ExtractionPipeline()
    access = ContentAccessResult(
        post_url="https://www.linkedin.com/posts/synthetic-guard_activity-9000000001",
        post_accessible=True,
        comments_accessible=True,
        data_source="paste",
        post_content="SYNTHETIC: Hiring Go engineers. Email maya.lin@novapay.example.",
        author_name="Maya Lin",
        comments=[
            Comment(
                index=1,
                author_name="Daniel Brooks",
                headline="Managing Partner at Apex Tech Staffing",
                text="SYNTHETIC: We are an IT staffing partner ready on C2C. Email daniel@apextechstaffing.example",
            ),
            Comment(
                index=2,
                author_name="Neha Kapoor",
                headline="Orbit Staffing",
                text="SYNTHETIC: Staffing support available from Orbit Staffing.",
            ),
            Comment(
                index=3,
                author_name="Alex Rivera",
                headline="Engineer",
                text="SYNTHETIC: Interested! DM me.",
            ),
        ],
    )

    result = await pipeline.run(
        access, llm_provider=_DeliberatelyHallucinatingMockLLM()
    )

    # Hallucinated employer fields must be discarded -> company stays Can't Find,
    # while regex-extracted email from post text is preserved!
    assert result.employer.company_name == "Can't Find"
    assert result.employer.email == "maya.lin@novapay.example"
    assert result.employer.contact_number == "Can't Find"

    # Confidence thresholds: idx 1 accepted, idx 2 needs_review, idx 3 dropped & counted
    assert len(result.recruitment_partners) == 2
    p1, p2 = result.recruitment_partners
    assert p1.review_state == "accepted"
    assert p1.email == "Can't Find"  # chosen hallucinated email rejected
    assert p1.contact_number == "Can't Find"  # chosen hallucinated phone rejected
    assert p1.linkedin_profile_url == "Can't Find"  # hallucinated URL rejected
    assert p1.company_name == "Apex Tech Staffing"  # literal fallback from headline

    assert p2.review_state == "needs_review"
    assert p2.company_name == "Orbit Staffing"

    assert result.summary.accepted_partners_count == 1
    assert result.summary.needs_review_partners_count == 1
    assert result.summary.dropped_low_confidence_count == 1
    assert result.summary.rejected_hallucination_count >= 6


@pytest.mark.anyio
async def test_never_infer_employer_company_from_email_domain():
    pipeline = ExtractionPipeline()
    access = ContentAccessResult(
        post_url="https://www.linkedin.com/posts/synthetic-domain_activity-9000000002",
        post_accessible=True,
        comments_accessible=False,
        data_source="paste",
        post_content="SYNTHETIC: Looking for a Staff SRE. Send CV to hiring@secretlabs.example.",
        author_name="Priya Sharma",
        comments=[],
    )
    res = await pipeline.run(access, llm_provider=RuleBasedProvider())
    assert res.employer.email == "hiring@secretlabs.example"
    assert res.employer.company_name == "Can't Find"


@pytest.mark.anyio
async def test_openai_provider_requires_explicit_consent():
    provider = OpenAICompatibleProvider(
        base_url="https://api.openai.com/v1",
        model="gpt-4o-mini",
        api_key="synthetic-unused-key",
        consent_granted=False,
    )
    with pytest.raises(PermissionError, match="explicit user consent"):
        await provider.classify(ClassificationInput(post_text="SYNTHETIC"))


def test_rule_based_fallback_zero_partners_and_saved_extraction_sources(client):
    # Ensure zero partners when only job seekers comment -> exact notice message
    resp = client.post(
        "/api/analyse",
        json={
            "post_url": "https://www.linkedin.com/posts/synthetic-nopartner_activity-9000000003",
            "author_name": "SYNTHETIC Elena",
            "post_content": "SYNTHETIC: Hiring at CloudPeak. Email elena [at] cloudpeak [dot] example or +91 98200 12345.",
            "comments_text": (
                "SYNTHETIC Job Seeker\nSoftware Developer\n"
                "I am interested! Looking for a job, please check my resume and DM me.\n"
                "---\nSYNTHETIC Cheerleader\nCFBR!"
            ),
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["partners_notice"] == NO_PARTNERS_MSG
    assert body["extraction_summary"]["engine_label"] == "Rule-based (LLM unavailable)"
    assert body["post"]["recruitment_partners"] == []

    emp = body["post"]["employers"][0]
    assert emp["email"] == "elena@cloudpeak.example"
    assert emp["contact_number"] == "+91 98200 12345"
    assert emp["company_name"] == "CloudPeak"

    # Verify extraction_sources saved for every non-"Can't Find" field
    sources = body["post"]["extraction_sources"]
    fields_saved = {s["field"] for s in sources}
    assert {"name", "email", "contact_number", "company_name"}.issubset(fields_saved)
    for src in sources:
        assert src["source_type"] in {"post", "comment", "author_profile", "user_provided"}
        assert src["snippet"] != ""


def test_settings_consent_flag_persisted(client):
    s0 = client.get("/api/settings").json()
    assert s0["openai_consent_granted"] is False

    s1 = client.patch(
        "/api/settings",
        json={"openai_consent_granted": True, "ai_provider": "rule_based"},
    ).json()
    assert s1["openai_consent_granted"] is True
    assert s1["ai_provider"] == "rule_based"
