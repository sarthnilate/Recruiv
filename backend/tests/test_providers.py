import json
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.providers import (
    COMMENTS_NOT_ACCESSIBLE_MSG,
    UNABLE_TO_ACCESS_POST_MSG,
    AcquireInput,
    FileImportProvider,
    ManualPasteProvider,
    NotAuthorisedError,
    OcrBackend,
    OfficialLinkedInApiProvider,
    ScreenshotOcrProvider,
)


class _SyntheticOcrStub(OcrBackend):
    def extract_text(self, image_bytes: bytes, filename: str) -> str:
        return "SYNTHETIC OCR EXTRACTED POST TEXT"


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_phase3.db"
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
async def test_manual_paste_provider_and_exact_error_messages():
    provider = ManualPasteProvider()
    url = "https://www.linkedin.com/posts/synthetic-author_activity-1111111111"

    # Missing post -> exact error copy
    missing = await provider.acquire(AcquireInput(post_url=url, mode="paste"))
    assert missing.access.post == "missing"
    assert missing.access.comments == "missing"
    assert missing.access.author_contact_info == "not_provided"
    assert UNABLE_TO_ACCESS_POST_MSG in missing.access.notes

    # Post present, comments missing -> exact comments error copy
    no_comments = await provider.acquire(
        AcquireInput(
            post_url=url,
            mode="paste",
            post_text="SYNTHETIC post text",
        )
    )
    assert no_comments.access.post == "ok"
    assert no_comments.access.comments == "missing"
    assert COMMENTS_NOT_ACCESSIBLE_MSG in no_comments.access.notes

    # Full paste
    full = await provider.acquire(
        AcquireInput(
            post_url=url,
            mode="paste",
            post_text="SYNTHETIC post text",
            author_name="SYNTHETIC Author",
            author_contact_info="author@example.com",
            comments_text="Commenter 1\nSYNTHETIC comment 1\n---\nCommenter 2\nSYNTHETIC comment 2",
        )
    )
    assert full.access.post == "ok"
    assert full.access.comments == "ok(2)"
    assert full.access.author_contact_info == "provided"
    assert len(full.comments) == 2
    assert "Post ✔ · Comments: 2 pasted · Profile contact info: provided" == full.access.summary_text()


@pytest.mark.anyio
async def test_file_import_provider_all_supported_formats():
    provider = FileImportProvider()
    url = "https://www.linkedin.com/posts/synthetic-file_activity-2222222222"

    # .txt
    txt_res = await provider.acquire(
        AcquireInput(
            post_url=url,
            mode="file",
            file_name="post.txt",
            file_bytes=b"SYNTHETIC post body.\n\nComments:\nAlice\nStaffing agency ready.",
        )
    )
    assert txt_res.access.post == "ok"
    assert txt_res.access.comments == "ok(1)"

    # .md
    md_res = await provider.acquire(
        AcquireInput(
            post_url=url,
            mode="file",
            file_name="post.md",
            file_bytes=b"SYNTHETIC markdown post.\n\n## Comments\nBob\nC2C recruiter here.",
        )
    )
    assert md_res.access.post == "ok"
    assert md_res.access.comments == "ok(1)"

    # .json
    json_payload = json.dumps(
        {
            "post_text": "SYNTHETIC json post.",
            "author_name": "SYNTHETIC Json Author",
            "comments": [{"author_name": "Recruiter A", "text": "IT staffing partner."}],
        }
    ).encode("utf-8")
    json_res = await provider.acquire(
        AcquireInput(
            post_url=url,
            mode="file",
            file_name="export.json",
            file_bytes=json_payload,
        )
    )
    assert json_res.access.post == "ok"
    assert json_res.access.comments == "ok(1)"

    # .csv (comments export + pasted post_text)
    csv_bytes = b"author_name,company,text\nSYNTHETIC Recruiter,Apex Staffing,We are a staffing agency.\n"
    csv_res = await provider.acquire(
        AcquireInput(
            post_url=url,
            mode="file",
            post_text="SYNTHETIC post",
            file_name="comments.csv",
            file_bytes=csv_bytes,
        )
    )
    assert csv_res.access.post == "ok"
    assert csv_res.access.comments == "ok(1)"

    # .html (text extraction only, scripts stripped)
    html_bytes = (
        b"<html><head><script>alert(1)</script></head>"
        b"<body><p>SYNTHETIC saved HTML post.</p><h3>Comments</h3>"
        b"<div>Priya\nRecruitment consultant available.</div></body></html>"
    )
    html_res = await provider.acquire(
        AcquireInput(
            post_url=url,
            mode="file",
            file_name="saved.html",
            file_bytes=html_bytes,
        )
    )
    assert html_res.access.post == "ok"
    assert "alert(1)" not in html_res.post_text
    assert html_res.access.comments == "ok(1)"


@pytest.mark.anyio
async def test_screenshot_ocr_provider_feature_flag_and_review_step(monkeypatch):
    url = "https://www.linkedin.com/posts/synthetic-ocr_activity-3333333333"
    provider = ScreenshotOcrProvider(backend=_SyntheticOcrStub())

    # Feature flag disabled -> never fakes OCR
    monkeypatch.setattr(settings, "ENABLE_TESSERACT_OCR", False)
    disabled_res = await provider.acquire(
        AcquireInput(
            post_url=url,
            mode="screenshot",
            file_name="shot.png",
            file_bytes=b"PNGDATA",
        )
    )
    assert disabled_res.access.post == "missing"
    assert disabled_res.access.requires_review is True
    assert any("ENABLE_TESSERACT_OCR" in n for n in disabled_res.access.notes)

    # Feature flag enabled -> extracts OCR text and ALWAYS marks requires_review=True
    monkeypatch.setattr(settings, "ENABLE_TESSERACT_OCR", True)
    enabled_res = await provider.acquire(
        AcquireInput(
            post_url=url,
            mode="screenshot",
            file_name="shot.png",
            file_bytes=b"PNGDATA",
        )
    )
    assert enabled_res.access.post == "ok"
    assert enabled_res.post_text == "SYNTHETIC OCR EXTRACTED POST TEXT"
    assert enabled_res.access.requires_review is True


@pytest.mark.anyio
async def test_official_linkedin_api_stub_raises_not_authorised_never_fakes():
    provider = OfficialLinkedInApiProvider()
    assert provider.status_label == "Not connected / untested"
    with pytest.raises(NotAuthorisedError):
        await provider.acquire(
            AcquireInput(
                post_url="https://www.linkedin.com/posts/synthetic-api_activity-4444444444",
                mode="api",
            )
        )


def test_acquire_endpoint_and_settings_status(client):
    # Rejects /pulse/
    bad = client.post(
        "/api/posts/acquire",
        json={"post_url": "https://www.linkedin.com/pulse/synthetic-article", "mode": "paste"},
    )
    assert bad.status_code == 422

    # Paste mode acquire without AI extraction
    ok = client.post(
        "/api/posts/acquire",
        json={
            "post_url": "https://WWW.LINKEDIN.COM/posts/synthetic-ui_activity-5555555555/?utm_source=x",
            "mode": "paste",
            "post_text": "SYNTHETIC post text",
            "comments_text": "Alex\nSYNTHETIC comment 1\n---\nSam\nSYNTHETIC comment 2",
        },
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["post_url"] == "https://www.linkedin.com/posts/synthetic-ui_activity-5555555555"
    assert body["access"]["post"] == "ok"
    assert body["access"]["comments"] == "ok(2)"
    assert body["access"]["author_contact_info"] == "not_provided"
    assert (
        body["access"]["summary_text"]
        == "Post ✔ · Comments: 2 pasted · Profile contact info: not provided"
    )
    # Ensure no post record was created in DB by /acquire alone
    assert client.get("/api/stats").json()["total_posts_analysed"] == 0

    # File multipart acquire
    mp = client.post(
        "/api/posts/acquire",
        data={
            "post_url": "https://www.linkedin.com/posts/synthetic-mp_activity-6666666666",
            "mode": "file",
        },
        files={"file": ("post.txt", b"SYNTHETIC uploaded text", "text/plain")},
    )
    assert mp.status_code == 200
    assert mp.json()["access"]["post"] == "ok"
    assert mp.json()["access"]["comments"] == "missing"
    assert COMMENTS_NOT_ACCESSIBLE_MSG in mp.json()["access"]["notes"]

    # API mode never returns fake data
    api_res = client.post(
        "/api/posts/acquire",
        json={
            "post_url": "https://www.linkedin.com/posts/synthetic-api_activity-7777777777",
            "mode": "api",
        },
    )
    assert api_res.status_code == 200
    assert api_res.json()["access"]["post"] == "missing"
    assert api_res.json()["post_text"] == ""
    assert UNABLE_TO_ACCESS_POST_MSG in api_res.json()["access"]["notes"]

    # Settings shows Not connected / untested
    settings_res = client.get("/api/settings").json()
    assert settings_res["linkedin_api_status"] == "Not connected / untested"
    assert settings_res["linkedin_api_configured"] is False
