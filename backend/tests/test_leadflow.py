from io import BytesIO
import logging
import uuid

from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.logging import StructuredJsonFormatter
from app.core.url_normalizer import normalize_linkedin_post_url
from app.db.base import Base
from app.db.session import get_db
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
    db_file = tmp_path / "test_leadflow_phase2.db"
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


def test_url_normalizer_strips_tracking_and_rejects_pulse():
    raw = "HTTPS://WWW.LINKEDIN.COM/posts/synthetic-user_hiring-activity-123456/?utm_source=share&rcm=ABC&trk=feed#top"
    normalized = normalize_linkedin_post_url(raw)
    assert (
        normalized
        == "https://www.linkedin.com/posts/synthetic-user_hiring-activity-123456"
    )

    activity_url = "https://IN.LinkedIn.com/feed/update/urn:li:activity:9876543210/?lipi=xyz"
    assert (
        normalize_linkedin_post_url(activity_url)
        == "https://in.linkedin.com/feed/update/urn:li:activity:9876543210"
    )

    with pytest.raises(ValueError, match="/pulse/"):
        normalize_linkedin_post_url("https://www.linkedin.com/pulse/synthetic-article")


def test_model_constraints_and_cascade_delete(db_session_factory):
    db = db_session_factory()
    try:
        # CheckConstraint on remark
        post = AnalysedPost(
            url="https://www.linkedin.com/posts/synthetic-model-test_activity-1111111111",
            author_name="SYNTHETIC Author",
            post_content="SYNTHETIC post content",
            content_mode="paste",
            status="completed",
        )
        db.add(post)
        db.commit()

        bad_emp = Employer(
            post_id=post.id,
            post_url=post.url,
            remark="INVALID_REMARK",
        )
        db.add(bad_emp)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Unique URL constraint
        dup_post = AnalysedPost(url=post.url)
        db.add(dup_post)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Add child rows across all 4 child tables and verify cascade delete
        emp = Employer(post_id=post.id, name="SYNTHETIC Emp", post_url=post.url)
        partner = RecruitmentPartner(
            post_id=post.id,
            name="SYNTHETIC Partner",
            post_url=post.url,
            review_state="accepted",
        )
        db.add_all([emp, partner])
        db.flush()

        contact = ExtractedContact(
            post_id=post.id,
            owner_type="employer",
            owner_id=emp.id,
            kind="email",
            value="synthetic@example.com",
            original_text="reach synthetic@example.com",
        )
        source = ExtractionSource(
            post_id=post.id,
            owner_type="employer",
            owner_id=emp.id,
            field="email",
            source_type="post",
            snippet="reach synthetic@example.com",
            start_offset=6,
            end_offset=27,
        )
        db.add_all([contact, source])
        db.commit()

        assert db.query(Employer).count() == 1
        assert db.query(RecruitmentPartner).count() == 1
        assert db.query(ExtractedContact).count() == 1
        assert db.query(ExtractionSource).count() == 1

        db.delete(post)
        db.commit()

        assert db.query(AnalysedPost).count() == 0
        assert db.query(Employer).count() == 0
        assert db.query(RecruitmentPartner).count() == 0
        assert db.query(ExtractedContact).count() == 0
        assert db.query(ExtractionSource).count() == 0
    finally:
        db.close()


def test_health_and_crud_endpoints_and_stats(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/api/health").json()["status"] == "ok"

    # Create post via CRUD endpoint with tracking params
    create_resp = client.post(
        "/api/posts",
        json={
            "url": "https://WWW.LINKEDIN.COM/posts/synthetic-crud_activity-2222222222/?utm_source=copy",
            "author_name": "SYNTHETIC Crud Author",
            "post_content": "SYNTHETIC content",
            "content_mode": "paste",
            "status": "completed",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    uuid.UUID(created["id"])  # valid UUID
    assert (
        created["url"]
        == "https://www.linkedin.com/posts/synthetic-crud_activity-2222222222"
    )

    # Duplicate normalised URL rejected with 409
    dup_resp = client.post(
        "/api/posts",
        json={
            "url": "https://www.linkedin.com/posts/synthetic-crud_activity-2222222222?rcm=XYZ",
            "author_name": "SYNTHETIC Duplicate",
        },
    )
    assert dup_resp.status_code == 409

    # List & Get post
    assert len(client.get("/api/posts").json()) == 1
    assert client.get(f"/api/posts/{created['id']}").status_code == 200

    # Delete post & verify stats return to 0
    assert client.delete(f"/api/posts/{created['id']}").status_code == 200
    assert client.get("/api/stats").json() == {
        "total_posts_analysed": 0,
        "total_employers": 0,
        "total_recruitment_partners": 0,
        "total_records": 0,
    }


def test_synthetic_analyse_crud_cross_post_and_excel(client):
    resp1 = client.post(
        "/api/analyse",
        json={
            "post_url": "https://www.linkedin.com/posts/synthetic-maya_hiring-activity-7777777771?utm_medium=ios",
            "author_name": "SYNTHETIC Maya Lin",
            "author_company": "NovaPay Systems",
            "post_content": "SYNTHETIC: Hiring Backend Engineer at NovaPay Systems. Email maya.lin@novapay.example or +1-415-555-0188.",
            "comments_text": (
                "SYNTHETIC Daniel Brooks\nDirector at Apex Tech Staffing\n"
                "IT staffing partner ready on C2C. Email daniel@apextechstaffing.example\n"
                "---\nSYNTHETIC Riya Patel\nSoftware Engineer\nInterested! Looking for a job."
            ),
        },
    )
    assert resp1.status_code == 200
    body1 = resp1.json()
    assert body1["status"] == "completed"
    post1 = body1["post"]
    assert post1["employer_count"] == 1
    assert post1["partner_count"] == 1
    assert len(post1["extracted_contacts"]) >= 2
    assert len(post1["extraction_sources"]) >= 2

    # Second post with same partner -> never merged, flagged seen_in_posts_count == 2
    resp2 = client.post(
        "/api/analyse",
        json={
            "post_url": "https://www.linkedin.com/posts/synthetic-arjun_hiring-activity-7777777772",
            "author_name": "SYNTHETIC Arjun Mehta",
            "post_content": "SYNTHETIC: Hiring SRE at FinGrid.",
            "comments_text": (
                "SYNTHETIC Daniel Brooks\nDirector at Apex Tech Staffing\n"
                "Staffing agency with vetted SREs. daniel@apextechstaffing.example"
            ),
        },
    )
    assert resp2.status_code == 200

    stats = client.get("/api/stats").json()
    assert stats == {
        "total_posts_analysed": 2,
        "total_employers": 2,
        "total_recruitment_partners": 2,
        "total_records": 4,
    }

    partners = client.get("/api/partners").json()
    assert len(partners) == 2
    assert all(p["seen_in_posts_count"] == 2 for p in partners)
    assert len(partners[0]["sources"]) > 0
    assert partners[0]["sources"][0]["full_text"] != ""

    # Update employer & partner
    employers = client.get("/api/employers").json()
    emp_id = employers[0]["id"]
    upd_emp = client.patch(
        f"/api/employers/{emp_id}", json={"company_name": "Updated Co"}
    )
    assert upd_emp.status_code == 200
    assert upd_emp.json()["company_name"] == "Updated Co"

    part_id = partners[0]["id"]
    upd_part = client.patch(
        f"/api/partners/{part_id}", json={"review_state": "needs_review"}
    )
    assert upd_part.status_code == 200
    assert upd_part.json()["review_state"] == "needs_review"

    # Excel export check
    xlsx = client.get("/api/export/excel")
    assert xlsx.status_code == 200
    wb = load_workbook(BytesIO(xlsx.content))
    assert wb.sheetnames == ["EMPLOYERS", "RECRUITMENT PARTNERS"]

    # Bulk delete employers & partners
    bd_emp = client.post("/api/employers/bulk-delete", json={"ids": [emp_id]})
    assert bd_emp.status_code == 200 and bd_emp.json()["deleted_count"] == 1
    bd_part = client.post("/api/partners/bulk-delete", json={"ids": [part_id]})
    assert bd_part.status_code == 200 and bd_part.json()["deleted_count"] == 1


def test_structured_logger_redacts_sensitive_keys():
    formatter = StructuredJsonFormatter()
    record = logging.LogRecord(
        name="leadflow",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="test_event",
        args=(),
        exc_info=None,
    )
    record.structured = {
        "post_id": "123",
        "post_content": "SECRET POST BODY",
        "email": "secret@example.com",
    }
    output = formatter.format(record)
    assert "SECRET POST BODY" not in output
    assert "secret@example.com" not in output
    assert "[REDACTED]" in output
