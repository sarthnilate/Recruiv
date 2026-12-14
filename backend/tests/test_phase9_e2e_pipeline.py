import asyncio
from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.db.session import get_db
from app.extraction.llm_providers import (
    ClassificationInput,
    LLMClassificationOutput,
    LLMProvider,
    PartnerClassificationItem,
)
from app.extraction.pipeline import ExtractionPipeline
from app.main import app
from app.providers.base import Comment, ContentAccessResult


FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "synthetic"


def _load_synthetic(filename: str) -> tuple[str, str]:
    raw = (FIXTURES_DIR / filename).read_text(encoding="utf-8")
    lines = raw.splitlines()
    post_url = "https://www.linkedin.com/posts/synthetic-fallback-00000"
    body_lines: list[str] = []
    for line in lines:
        if line.startswith("# Post URL:"):
            post_url = line.split("# Post URL:", 1)[1].strip()
        elif line.startswith("# SYNTHETIC TEST DATA"):
            continue
        else:
            body_lines.append(line)
    return post_url, "\n".join(body_lines).strip()


@pytest.fixture()
def db_session_factory(tmp_path):
    db_file = tmp_path / "test_phase9.db"
    engine = create_engine(
        f"sqlite:///{db_file}", connect_args={"check_same_thread": False}
    )

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    return TestingSessionLocal


@pytest.fixture()
def client(db_session_factory):
    def override_get_db():
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _run_full_flow_for_fixture(client: TestClient, filename: str) -> dict:
    post_url, raw_blob = _load_synthetic(filename)

    # 1. Acquire via /api/posts/acquire (multipart file upload)
    acq_resp = client.post(
        "/api/posts/acquire",
        data={"post_url": post_url, "mode": "file"},
        files={"file": (filename, raw_blob.encode("utf-8"), "text/plain")},
    )
    assert acq_resp.status_code == 200, acq_resp.text
    acquired = acq_resp.json()

    # 2. Split deterministically
    split_resp = client.post(
        "/api/posts/parse",
        json={"raw_blob": acquired["post_text"]},
    )
    assert split_resp.status_code == 200, split_resp.text
    split_data = split_resp.json()

    # 3. Extract + Classify + Dedupe + Persist
    analyse_resp = client.post(
        "/api/analyse",
        json={
            "post_url": post_url,
            "post_content": split_data["post_body"],
            "author_name": split_data.get("author_name"),
            "author_company": split_data.get("author_company"),
            "comments": [
                {
                    "author_name": c.get("author_name"),
                    "headline": c.get("headline"),
                    "text": c.get("text", ""),
                    "author_profile_url": c.get("author_profile_url"),
                }
                for c in split_data.get("comments", [])
            ],
            "content_mode": "file",
        },
    )
    assert analyse_resp.status_code == 200, analyse_resp.text
    return analyse_resp.json()


def test_fixture_01_normal_10plus_comments_full_pipeline_and_export(client: TestClient):
    res = _run_full_flow_for_fixture(client, "01_normal_10plus_comments.txt")
    assert res["status"] == "completed"
    post = res["post"]
    assert post["comments_count"] >= 10
    assert len(post["employers"]) == 1
    emp = post["employers"][0]
    assert emp["name"] == "Morgan Vance"
    assert emp["email"] == "careers@synthetic-cloud.example.test"
    assert emp["contact_number"] == "+1-555-010-1001"
    assert emp["company_name"] == "Synthetic Cloud Systems"
    assert emp["remark"] == "EMPLOYERS"

    partner_names = {p["name"] for p in post["recruitment_partners"]}
    assert {"Taylor Reed", "Jordan Patel", "Devon Kim", "Alex Rivera", "Priya Nair"}.issubset(
        partner_names
    )
    # Job seekers must NOT be classified as recruitment partners
    assert "Casey Brooks" not in partner_names
    assert "Samira Al-Mansoor" not in partner_names

    # Export to Excel and verify workbook structure
    exp_resp = client.get(f"/api/export/excel?post_id={post['id']}")
    assert exp_resp.status_code == 200
    wb = load_workbook(BytesIO(exp_resp.content))
    assert wb.sheetnames == ["EMPLOYERS", "RECRUITMENT PARTNERS"]
    emp_ws = wb["EMPLOYERS"]
    assert emp_ws.max_row == 2
    assert emp_ws["B2"].value == "Morgan Vance"
    assert emp_ws["G2"].hyperlink is not None
    partner_ws = wb["RECRUITMENT PARTNERS"]
    assert partner_ws.max_row >= 6


def test_fixture_02_no_recruiters(client: TestClient):
    res = _run_full_flow_for_fixture(client, "02_no_recruiters.txt")
    assert res["status"] == "completed"
    assert res["partners_notice"] == "No recruitment partners identified in the available comments."
    assert len(res["post"]["recruitment_partners"]) == 0
    assert res["post"]["employers"][0]["email"] == "design-hiring@fakewidget.example.test"


def test_fixture_03_obfuscated_emails(client: TestClient):
    res = _run_full_flow_for_fixture(client, "03_obfuscated_emails.txt")
    assert res["status"] == "completed"
    emp = res["post"]["employers"][0]
    assert emp["email"] == "marcus@quantumledger.example.test"
    emails = {p["email"] for p in res["post"]["recruitment_partners"]}
    assert "hannah@velvet-recruit.example.test" in emails
    assert "owen@summit-staffing.example.test" in emails


def test_fixture_04_job_seeker_only(client: TestClient):
    res = _run_full_flow_for_fixture(client, "04_job_seeker_only.txt")
    assert res["status"] == "completed"
    assert res["partners_notice"] == "No recruitment partners identified in the available comments."
    assert len(res["post"]["recruitment_partners"]) == 0


def test_fixture_05_duplicate_commenter(client: TestClient):
    res = _run_full_flow_for_fixture(client, "05_duplicate_commenter.txt")
    assert res["status"] == "completed"
    assert res["extraction_summary"]["duplicates_removed_count"] == 1
    partners = res["post"]["recruitment_partners"]
    assert len(partners) == 1
    assert partners[0]["name"] == "Nadia Kapoor"
    assert partners[0]["email"] == "nadia@silverline.example.test"
    assert partners[0]["contact_number"] == "+1-555-015-8008"


def test_fixture_06_no_contact_info(client: TestClient):
    res = _run_full_flow_for_fixture(client, "06_no_contact_info.txt")
    assert res["status"] == "completed"
    emp = res["post"]["employers"][0]
    assert emp["email"] == "Can't Find"
    assert emp["contact_number"] == "Can't Find"
    assert emp["linkedin_profile_url"] == "Can't Find"
    partners = res["post"]["recruitment_partners"]
    assert len(partners) == 1
    assert partners[0]["email"] == "Can't Find"
    assert partners[0]["contact_number"] == "Can't Find"


def test_negative_invalid_urls(client: TestClient):
    for bad_url in [
        "https://www.linkedin.com/pulse/not-a-post-article",
        "https://example.com/posts/not-linkedin",
    ]:
        resp = client.post(
            "/api/analyse",
            json={"post_url": bad_url, "post_content": "Hiring engineers"},
        )
        assert resp.status_code == 422


def test_negative_empty_content(client: TestClient):
    resp = client.post(
        "/api/analyse",
        json={
            "post_url": "https://www.linkedin.com/posts/synthetic-empty-10099",
            "post_content": "   ",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "needs_post_content"
    assert data["message"] == "Unable to access this LinkedIn post. Please provide the accessible post content."


def test_negative_missing_comments(client: TestClient):
    resp = client.post(
        "/api/analyse",
        json={
            "post_url": "https://www.linkedin.com/posts/synthetic-nocomments-10098",
            "post_content": "We are hiring a Python engineer at ExampleTest Corp.",
            "author_name": "Sam Test",
            "comments": [],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["comments_notice"] == "Comments are not accessible. You can paste or upload the comments to continue."


def test_negative_ollama_down_uses_rule_based_fallback(client: TestClient, monkeypatch):
    async def _unreachable(*_args, **_kwargs):
        return False

    monkeypatch.setattr(ExtractionPipeline, "is_ollama_reachable", _unreachable)
    status_resp = client.get("/api/settings")
    assert status_resp.status_code == 200
    status_data = status_resp.json()
    assert status_data["ollama_reachable"] is False

    resp = client.post(
        "/api/analyse",
        json={
            "post_url": "https://www.linkedin.com/posts/synthetic-fallback-10097",
            "post_content": "Hiring DevOps Engineer at Fallback Systems. Email: ops@fallback.example.test",
            "author_name": "Robin Test",
            "comments": [
                {
                    "author_name": "Pat Staffing",
                    "text": "We are an IT staffing agency. Email pat@agency.example.test",
                }
            ],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "rule" in data["extraction_summary"]["engine_label"].lower()


class _HallucinatingMockLLM(LLMProvider):
    provider_label = "hallucinating_mock"

    async def classify(self, data: ClassificationInput) -> LLMClassificationOutput:
        return LLMClassificationOutput(
            employer_name="Morgan Fake",
            employer_company="Invented Corp Not In Text",
            employer_chosen_email="invented@hallucinated.example.test",
            employer_chosen_phone="+1-555-999-8888",
            partners=[
                PartnerClassificationItem(
                    index=1,
                    is_recruitment_partner=True,
                    confidence=0.95,
                    signals=["recruitment agency"],
                    company_name="Fake Staffing Not In Text",
                    evidence_snippet="recruitment agency",
                    chosen_email="ghost@hallucinated.example.test",
                    chosen_phone="+1-555-777-6666",
                    chosen_profile_url="https://www.linkedin.com/in/ghost-recruiter",
                )
            ],
        )


def test_negative_hallucination_guard_strips_fabricated_fields():
    pipeline = ExtractionPipeline()
    access = ContentAccessResult(
        post_url="https://www.linkedin.com/posts/synthetic-guard-10096",
        post_accessible=True,
        comments_accessible=True,
        data_source="paste",
        post_content="We are hiring a Backend Engineer.",
        author_name="Morgan Fake",
        comments=[
            Comment(
                index=1,
                author_name="Chris Agency",
                text="We are a recruitment agency ready to help.",
            )
        ],
    )
    result = asyncio.run(pipeline.run(access, llm_provider=_HallucinatingMockLLM()))
    assert result.summary.rejected_hallucination_count >= 5
    assert result.employer.email == "Can't Find"
    assert result.employer.contact_number == "Can't Find"
    assert result.employer.company_name == "Can't Find"
    assert result.employer.linkedin_profile_url == "Can't Find"
    assert len(result.recruitment_partners) == 1
    assert result.recruitment_partners[0].email == "Can't Find"
    assert result.recruitment_partners[0].contact_number == "Can't Find"
    assert result.recruitment_partners[0].company_name == "Can't Find"
    assert result.recruitment_partners[0].linkedin_profile_url == "Can't Find"
