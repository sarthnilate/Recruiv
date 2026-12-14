from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.db.session import get_db
from app.extraction import ContactRegexExtractor, PageTextSplitter
from app.main import app


splitter = PageTextSplitter()
extractor = ContactRegexExtractor()


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_phase4.db"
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


# --- 15 PageTextSplitter SYNTHETIC samples ---

@pytest.mark.parametrize(
    "sample_id,blob,exp_author,exp_comments,expect_warning",
    [
        (
            "S01_standard_feed_blob",
            "Maya Lin • 2nd\nVP Engineering at NovaPay\n3h\nSYNTHETIC: Hiring Go engineers.\nLike\nComment\nRepost\nSend\nMost relevant\nDaniel Brooks • 2nd\nRecruiter\n2h\nSYNTHETIC: Staffing partner here.\nLike\nReply",
            "Maya Lin",
            1,
            False,
        ),
        (
            "S02_followers_and_edited",
            "Priya Sharma\n12,450 followers\n1d • Edited\nSYNTHETIC: Open role for SRE.\n248 reactions\n12 comments\nLoad more comments\nAlex Rivera • 3rd+\nTech Recruiter\n1d\nSYNTHETIC: We have candidates.\nLike",
            "Priya Sharma",
            1,
            False,
        ),
        (
            "S03_multiple_comments_with_timestamps",
            "John Doe • 1st\nFounder at FinSpark\n2w\nSYNTHETIC: Looking for PM.\nMost relevant\nAlice Smith\nStaffing Lead at HireCo\n1w\nSYNTHETIC: Happy to assist.\nLike\nReply\nBob Jones\nC2C Recruiter\n4d\nSYNTHETIC: C2C profiles ready.\nLike",
            "John Doe",
            2,
            False,
        ),
        (
            "S04_explicit_dashes_comments",
            "Sara Khan • 2nd\nHR Lead\n5h\nSYNTHETIC: Hiring Java devs.\nComments:\nRecruiter One\nSYNTHETIC: Staffing agency ready.\n---\nRecruiter Two\nSYNTHETIC: Bench sales hotlist available.",
            "Sara Khan",
            2,
            False,
        ),
        (
            "S05_missing_comment_boundaries_warning",
            "SYNTHETIC: Hiring React developers. Check the comments below for details and --- notes.",
            None,
            0,
            True,
        ),
        (
            "S06_no_author_header_with_most_relevant",
            "SYNTHETIC: We are expanding our data engineering team in Austin.\nMost relevant\nMarcus Vance • 2nd\nIT Staffing Partner\n3h\nSYNTHETIC: Reach out for vetted engineers.\nLike",
            None,
            1,
            True,
        ),
        (
            "S07_reactions_and_add_comment_footer",
            "Liam Chen • 2nd\nCTO at GridScale\n6h\nSYNTHETIC: Hiring staff infra.\nMaya Lin and 45 others\nAdd a comment...\nNeha Kapoor • 2nd\nBench Sales at OrbitStaff\n2h\nSYNTHETIC: Bench consultants ready.\nReply\nLoad more comments",
            "Liam Chen",
            1,
            False,
        ),
        (
            "S08_empty_blob_warning",
            "   \n  ",
            None,
            0,
            True,
        ),
        (
            "S09_three_comments_no_headlines",
            "David Kim\n• 2nd\n1d\nSYNTHETIC: Backend role open.\nMost recent\nRecruiter Alpha\n2h\nSYNTHETIC: Staffing firm.\nLike\nRecruiter Beta\n1h\nSYNTHETIC: C2C vendor.\nLike\nRecruiter Gamma\n30m\nSYNTHETIC: Agency partner.\nLike",
            "David Kim",
            3,
            False,
        ),
        (
            "S10_single_post_no_comments_clean",
            "Elena Gomez • 2nd\nEngineering Manager at CloudPeak\n4h\nSYNTHETIC: Hiring Python FastAPI developer. Email elena@cloudpeak.example.",
            "Elena Gomez",
            0,
            False,
        ),
    ],
)
def test_page_text_splitter_synthetic_samples(
    sample_id, blob, exp_author, exp_comments, expect_warning
):
    res = splitter.split(blob)
    assert res.author_name == exp_author, f"{sample_id}: author mismatch"
    assert len(res.comments) == exp_comments, f"{sample_id}: comment count mismatch"
    if expect_warning:
        assert len(res.warnings) > 0 and res.needs_review is True
    else:
        assert res.parse_confidence >= 0.75


# --- 16 ContactRegexExtractor SYNTHETIC samples (emails, phones, URLs, & false-positive traps) ---

@pytest.mark.parametrize(
    "sample_id,text,exp_emails,exp_phones,exp_urls",
    [
        (
            "C01_standard_email",
            "SYNTHETIC: Contact hr@novapay.example for details.",
            ["hr@novapay.example"],
            [],
            [],
        ),
        (
            "C02_obfuscated_brackets_at_dot",
            "SYNTHETIC: Reach maya.lin [at] novapay [dot] example today.",
            ["maya.lin@novapay.example"],
            [],
            [],
        ),
        (
            "C03_obfuscated_parens_at_dot",
            "SYNTHETIC: Send profiles to talent (at) apexstaffing (dot) co (dot) uk.",
            ["talent@apexstaffing.co.uk"],
            [],
            [],
        ),
        (
            "C04_obfuscated_words_at_dot",
            "SYNTHETIC: Email me at cvega at summittalent dot example",
            ["cvega@summittalent.example"],
            [],
            [],
        ),
        (
            "C05_india_plus91_spaces",
            "SYNTHETIC: Call +91 98200 12345 for C2C staffing.",
            [],
            ["+919820012345"],
            [],
        ),
        (
            "C06_india_0_prefix_and_plain_10",
            "SYNTHETIC: Reach 098200-12345 or 9876543210 directly.",
            [],
            ["09820012345", "9876543210"],
            [],
        ),
        (
            "C07_us_international_brackets",
            "SYNTHETIC: Office +1 (415) 555-0188 or +44 20 7946 0958.",
            [],
            ["+14155550188", "+442079460958"],
            [],
        ),
        (
            "C08_linkedin_profile_url_with_tracking",
            "SYNTHETIC: Profile https://www.linkedin.com/in/daniel-brooks-synthetic/?trk=feed",
            [],
            [],
            ["https://www.linkedin.com/in/daniel-brooks-synthetic"],
        ),
        (
            "C09_trap_version_numbers",
            "SYNTHETIC: Upgrading from v2.4.18 to Python 3.11.9 and 10.2.3.4 cluster.",
            [],
            [],
            [],
        ),
        (
            "C10_trap_dates",
            "SYNTHETIC: Cohort starts 2026-12-14, interviews 14/12/2026 and 12-14-2026 or 2026.12.14.",
            [],
            [],
            [],
        ),
        (
            "C11_trap_order_and_invoice_ids",
            "SYNTHETIC: Reference ORD-2026-88412901, INV-9988776655, ticket #1234567890, id: 5544332211.",
            [],
            [],
            [],
        ),
        (
            "C12_trap_linkedin_activity_urn",
            "SYNTHETIC: Post urn:li:activity:724891234567890 and activity-724891234567890.",
            [],
            [],
            [],
        ),
        (
            "C13_trap_salary_currency",
            "SYNTHETIC: Compensation $120,000-$150,000 plus ₹18,00,000 bonus.",
            [],
            [],
            [],
        ),
        (
            "C14_mixed_contacts_and_traps",
            "SYNTHETIC: Release 1.2.3.4 on 2026-12-14! Contact neha[at]orbit.example or +91-98200-55501 at https://in.linkedin.com/in/neha-synthetic",
            ["neha@orbit.example"],
            ["+919820055501"],
            ["https://in.linkedin.com/in/neha-synthetic"],
        ),
        (
            "C15_never_complete_partial_email",
            "SYNTHETIC: Email maya at novapay (no TLD written) or call ext 1234.",
            [],
            [],
            [],
        ),
        (
            "C16_us_local_dashed_with_phone_cue",
            "SYNTHETIC: Phone: 312-555-0142 for staffing inquiries.",
            [],
            ["3125550142"],
            [],
        ),
    ],
)
def test_contact_regex_extractor_synthetic_samples(
    sample_id, text, exp_emails, exp_phones, exp_urls
):
    matches = extractor.extract(text, source="post")
    got_emails = [m.normalised for m in matches if m.kind == "email"]
    got_phones = [m.normalised for m in matches if m.kind == "phone"]
    got_urls = [m.normalised for m in matches if m.kind == "url"]

    assert got_emails == exp_emails, f"{sample_id}: emails {got_emails} != {exp_emails}"
    assert got_phones == exp_phones, f"{sample_id}: phones {got_phones} != {exp_phones}"
    assert got_urls == exp_urls, f"{sample_id}: urls {got_urls} != {exp_urls}"

    for m in matches:
        assert text[m.start : m.end] == m.original_text
        assert m.source == "post"


def test_parse_endpoint_deterministic_no_ai(client):
    blob = (
        "Maya Lin • 2nd\n"
        "VP Engineering at NovaPay Systems\n"
        "2h\n"
        "SYNTHETIC: Hiring SRE. Email maya [at] novapay [dot] example. Date 2026-12-14.\n"
        "Like\nComment\nMost relevant\n"
        "Daniel Brooks • 2nd\n"
        "Apex Tech Staffing\n"
        "1h\n"
        "SYNTHETIC: IT staffing partner ready! +1 (415) 555-0188\n"
        "Like\nReply"
    )
    resp = client.post("/api/posts/parse", json={"raw_blob": blob})
    assert resp.status_code == 200
    data = resp.json()
    assert data["author_name"] == "Maya Lin"
    assert len(data["comments"]) == 1
    assert data["comments"][0]["author_name"] == "Daniel Brooks"
    assert [c["normalised"] for c in data["contacts"]] == [
        "maya@novapay.example",
        "+14155550188",
    ]
    assert [c["source"] for c in data["contacts"]] == ["post", "comment:1"]
