from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.db.session import get_db
from app.extraction.pipeline import (
    ExtractedPartnerResult,
    ExtractionPipeline,
    FieldAttribution,
)
from app.main import app
from app.models.leadflow import (
    AnalysedPost,
    Employer,
    ExtractedContact,
    ExtractionSource,
    RecruitmentPartner,
)


@pytest.fixture()
def db_session_factory(tmp_path):
    db_file = tmp_path / "test_phase8.db"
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


def test_within_post_dedupe_keeps_richest_and_unions_sources():
    # Match on email: second record has MORE filled fields -> becomes winner, sources unioned
    p_sparse = ExtractedPartnerResult(
        name="Can't Find",
        email="daniel@apex.example",
        contact_number="Can't Find",
        company_name="Can't Find",
        linkedin_profile_url="Can't Find",
        post_url="https://www.linkedin.com/posts/syn_1",
        attributions=[
            FieldAttribution("email", "daniel@apex.example", "email", "comment", 1, "email1")
        ],
    )
    p_rich = ExtractedPartnerResult(
        name="Daniel Brooks",
        email="DANIEL@APEX.EXAMPLE",
        contact_number="+1-312-555-0142",
        company_name="Apex Tech Staffing",
        linkedin_profile_url="Can't Find",
        post_url="https://www.linkedin.com/posts/syn_1",
        attributions=[
            FieldAttribution("name", "Daniel Brooks", None, "comment", 2, "Daniel"),
            FieldAttribution("email", "daniel@apex.example", "email", "comment", 2, "email2"),
        ],
    )
    # Match on phone
    p_phone_1 = ExtractedPartnerResult(
        name="Neha Kapoor",
        email="Can't Find",
        contact_number="+91 98200 12345",
        company_name="Can't Find",
        linkedin_profile_url="Can't Find",
        post_url="https://www.linkedin.com/posts/syn_1",
    )
    p_phone_2 = ExtractedPartnerResult(
        name="Can't Find",
        email="Can't Find",
        contact_number="+91-98200-12345",
        company_name="Orbit Staffing",
        linkedin_profile_url="Can't Find",
        post_url="https://www.linkedin.com/posts/syn_1",
    )
    # Match on profile URL (trailing slash difference)
    p_url_1 = ExtractedPartnerResult(
        name="Carlos Vega",
        email="Can't Find",
        contact_number="Can't Find",
        company_name="Can't Find",
        linkedin_profile_url="https://www.linkedin.com/in/carlos-vega/",
        post_url="https://www.linkedin.com/posts/syn_1",
    )
    p_url_2 = ExtractedPartnerResult(
        name="Carlos Vega",
        email="Can't Find",
        contact_number="Can't Find",
        company_name="Summit Talent",
        linkedin_profile_url="https://www.linkedin.com/in/carlos-vega",
        post_url="https://www.linkedin.com/posts/syn_1",
    )
    # Match on (name + company)
    p_nc_1 = ExtractedPartnerResult(
        name="Alex Ray",
        email="Can't Find",
        contact_number="Can't Find",
        company_name="Ray Staffing",
        linkedin_profile_url="Can't Find",
        post_url="https://www.linkedin.com/posts/syn_1",
    )
    p_nc_2 = ExtractedPartnerResult(
        name="alex ray",
        email="Can't Find",
        contact_number="Can't Find",
        company_name="ray staffing",
        linkedin_profile_url="Can't Find",
        post_url="https://www.linkedin.com/posts/syn_1",
    )

    deduped, removed = ExtractionPipeline.stage_deduplicate_partners(
        [p_sparse, p_rich, p_phone_1, p_phone_2, p_url_1, p_url_2, p_nc_1, p_nc_2]
    )
    assert removed == 4
    assert len(deduped) == 4

    # Daniel won with richer fields AND unioned comment 1 + comment 2 attributions
    daniel = deduped[0]
    assert daniel.name == "Daniel Brooks"
    assert daniel.company_name == "Apex Tech Staffing"
    assert {a.comment_index for a in daniel.attributions} == {1, 2}

    # Neha kept phone + gained Orbit Staffing
    neha = deduped[1]
    assert neha.name == "Neha Kapoor"
    assert neha.company_name == "Orbit Staffing"

    # Carlos kept Summit Talent
    assert deduped[2].company_name == "Summit Talent"


def test_resubmit_url_shows_already_analysed_and_reanalyse_replaces(client, db_session_factory):
    url = "https://www.linkedin.com/posts/synthetic-reanalyse_activity-9100000001"
    r1 = client.post(
        "/api/analyse",
        json={
            "post_url": url + "?utm_source=feed",
            "author_name": "Maya Lin",
            "post_content": "SYNTHETIC v1 hiring Go engineer.",
            "comments_text": "Daniel Brooks\nSYNTHETIC: IT staffing partner ready. daniel@apex.example",
        },
    )
    assert r1.status_code == 200
    assert r1.json()["status"] == "completed"
    first_post_id = r1.json()["post"]["id"]

    # Lookup by URL
    lookup = client.get(f"/api/posts/lookup?url={url}").json()
    assert lookup["id"] == first_post_id

    # Re-submitting normalised URL without replace_existing -> already_analysed
    r_dup = client.post(
        "/api/analyse",
        json={
            "post_url": url + "?rcm=share",
            "author_name": "Maya Lin",
            "post_content": "SYNTHETIC v2",
        },
    )
    assert r_dup.status_code == 200
    dup_body = r_dup.json()
    assert dup_body["status"] == "already_analysed"
    assert dup_body["message"].startswith("You analysed this post on ")
    assert dup_body["existing_post_id"] == first_post_id

    # Re-analyse with replace_existing=True -> deletes old post (cascade) and saves new one
    r_rep = client.post(
        "/api/analyse",
        json={
            "post_url": url,
            "author_name": "Maya Lin Updated",
            "post_content": "SYNTHETIC v2 updated.",
            "comments_text": (
                "Daniel Brooks\nSYNTHETIC: IT staffing partner ready. daniel@apex.example\n"
                "---\nDaniel Brooks\nSYNTHETIC: Duplicate staffing agency comment daniel@apex.example"
            ),
            "replace_existing": True,
        },
    )
    assert r_rep.status_code == 200
    rep_body = r_rep.json()
    assert rep_body["status"] == "completed"
    assert rep_body["post"]["id"] != first_post_id
    assert rep_body["post"]["author_name"] == "Maya Lin Updated"
    assert rep_body["extraction_summary"]["duplicates_removed_count"] == 1

    # Verify old post was cascade-deleted
    assert len(client.get("/api/posts").json()) == 1
    db = db_session_factory()
    try:
        assert db.query(AnalysedPost).count() == 1
        assert db.query(Employer).count() == 1
        assert db.query(RecruitmentPartner).count() == 1
    finally:
        db.close()

    # Delete all stored data -> cascade clears everything
    assert client.delete("/api/records").status_code == 200
    db = db_session_factory()
    try:
        assert db.query(AnalysedPost).count() == 0
        assert db.query(Employer).count() == 0
        assert db.query(RecruitmentPartner).count() == 0
        assert db.query(ExtractedContact).count() == 0
        assert db.query(ExtractionSource).count() == 0
    finally:
        db.close()
