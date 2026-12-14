from io import BytesIO
import re

from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.db.session import get_db
from app.main import app


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_phase7.db"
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


def test_excel_export_rules_polish_scopes_and_formula_safety(client):
    # Post 1: Employer + 1 accepted partner + 1 needs_review partner + 1 formula-injection test name
    r1 = client.post(
        "/api/analyse",
        json={
            "post_url": "https://www.linkedin.com/posts/synthetic-p1_activity-8000000001",
            "author_name": "=CMD('calc')",  # formula-injection test
            "author_profile_url": "https://www.linkedin.com/in/synthetic-emp1",
            "author_company": "+NovaPay",  # formula-injection test
            "post_content": "SYNTHETIC post 1 hiring backend engineers. Phone +1-415-555-0188.",
            "comments_text": (
                "Daniel Brooks\nManaging Partner at Apex Tech Staffing\n"
                "SYNTHETIC: IT staffing partner ready on C2C. Email daniel@apextechstaffing.example "
                "https://www.linkedin.com/in/daniel-brooks-synthetic\n"
                "---\nNeha Kapoor\nRecruiter\n"
                "SYNTHETIC: Consultancy with engineers available."
            ),
        },
    )
    assert r1.status_code == 200
    p1_id = r1.json()["post"]["id"]
    p1_partners = r1.json()["post"]["recruitment_partners"]
    accepted_p = next(p for p in p1_partners if p["review_state"] == "accepted")
    needs_rev_p = next(p for p in p1_partners if p["review_state"] == "needs_review")

    # Post 2: Employer with missing email/phone/profile + 1 accepted partner (will be rejected)
    r2 = client.post(
        "/api/analyse",
        json={
            "post_url": "https://www.linkedin.com/posts/synthetic-p2_activity-8000000002",
            "author_name": "-Arjun Mehta",
            "post_content": "SYNTHETIC post 2 hiring SRE.",
            "comments_text": (
                "Carlos Vega\nBench Sales Recruiter at Summit Talent\n"
                "SYNTHETIC: Bench sales recruiter with consultants ready. @summit"
            ),
        },
    )
    assert r2.status_code == 200
    p2_id = r2.json()["post"]["id"]
    p2_partner_id = r2.json()["post"]["recruitment_partners"][0]["id"]

    # Reject Post 2's partner -> must be excluded from export
    assert (
        client.patch(
            f"/api/partners/{p2_partner_id}", json={"review_state": "rejected"}
        ).status_code
        == 200
    )

    # Post 3: Another post to test selected-posts scope (?post_ids=p1_id,p2_id)
    r3 = client.post(
        "/api/analyse",
        json={
            "post_url": "https://www.linkedin.com/posts/synthetic-p3_activity-8000000003",
            "author_name": "Elena Gomez",
            "post_content": "SYNTHETIC post 3 hiring PM.",
            "comments_text": "Alex\nSYNTHETIC: Staffing agency ready.",
        },
    )
    assert r3.status_code == 200
    p3_id = r3.json()["post"]["id"]

    # 1) Export ALL posts -> verify filename format, 2 sheets, polish, formula safety, exclusions
    all_resp = client.get("/api/export/excel")
    assert all_resp.status_code == 200
    disp = all_resp.headers.get("content-disposition", "")
    assert re.search(r'filename="leadflow_\d{4}-\d{2}-\d{2}_\d{4}\.xlsx"', disp)

    wb = load_workbook(BytesIO(all_resp.content))
    assert wb.sheetnames == ["EMPLOYERS", "RECRUITMENT PARTNERS"]

    expected_headers = [
        "S.No.",
        "Name",
        "Email",
        "Contact Number",
        "Company Name",
        "LinkedIn Profile URL",
        "Post URL",
        "Remark",
    ]

    ws_emp = wb["EMPLOYERS"]
    assert [ws_emp.cell(1, i).value for i in range(1, 9)] == expected_headers
    assert ws_emp.freeze_panes == "A2"
    assert ws_emp.auto_filter.ref == "A1:H4"
    assert ws_emp.cell(1, 1).font.bold is True
    assert ws_emp.cell(1, 1).fill.start_color.rgb.endswith("EDE9FE")

    # Row counts: 3 employers
    assert ws_emp.max_row == 4
    assert [ws_emp.cell(r, 1).value for r in range(2, 5)] == [1, 2, 3]
    # Formula-injection prefixes on =, +, -
    assert ws_emp.cell(2, 2).value == "'=CMD('calc')"
    assert ws_emp.cell(2, 4).value == "'+1-415-555-0188"
    assert ws_emp.cell(2, 5).value == "'+NovaPay"
    assert ws_emp.cell(3, 2).value == "'-Arjun Mehta"
    # Missing fields -> Can't Find
    assert ws_emp.cell(3, 3).value == "Can't Find"
    assert ws_emp.cell(3, 6).value == "Can't Find"
    # Hyperlinks + wrap_text=False on URLs
    assert (
        ws_emp.cell(2, 6).hyperlink.target
        == "https://www.linkedin.com/in/synthetic-emp1"
    )
    assert (
        ws_emp.cell(2, 7).hyperlink.target
        == "https://www.linkedin.com/posts/synthetic-p1_activity-8000000001"
    )
    assert not ws_emp.cell(2, 6).alignment.wrap_text
    assert not ws_emp.cell(2, 7).alignment.wrap_text
    assert ws_emp.cell(2, 8).value == "EMPLOYERS"

    ws_part = wb["RECRUITMENT PARTNERS"]
    assert [ws_part.cell(1, i).value for i in range(1, 9)] == expected_headers
    assert ws_part.freeze_panes == "A2"
    # Only accepted partners exported (Daniel from P1 + Alex from P3 -> 2 rows; Neha needs_review & Carlos rejected excluded!)
    assert ws_part.max_row == 3
    assert ws_part.cell(2, 2).value == "Daniel Brooks"
    assert ws_part.cell(3, 2).value == "Alex"
    assert ws_part.cell(2, 8).value == "RECRUITMENT PARTNERS"

    # 2) Accept Neha (needs_review -> accepted) and export CURRENT post (p1_id)
    assert (
        client.patch(
            f"/api/partners/{needs_rev_p['id']}", json={"review_state": "accepted"}
        ).status_code
        == 200
    )
    cur_resp = client.get(f"/api/export/excel?post_id={p1_id}")
    assert cur_resp.status_code == 200
    wb_cur = load_workbook(BytesIO(cur_resp.content))
    assert wb_cur["EMPLOYERS"].max_row == 2
    assert wb_cur["RECRUITMENT PARTNERS"].max_row == 3  # Daniel + newly accepted Neha
    assert wb_cur["RECRUITMENT PARTNERS"].cell(2, 2).value == accepted_p["name"]
    assert wb_cur["RECRUITMENT PARTNERS"].cell(3, 2).value == "Neha Kapoor"

    # 3) Export SELECTED posts (p1_id, p2_id) -> excludes P3
    sel_resp = client.get(f"/api/export/excel?post_ids={p1_id},{p2_id}")
    assert sel_resp.status_code == 200
    wb_sel = load_workbook(BytesIO(sel_resp.content))
    assert wb_sel["EMPLOYERS"].max_row == 3  # P1 + P2 only
    assert wb_sel["RECRUITMENT PARTNERS"].max_row == 3  # P1 accepted partners only (P2 rejected)
    assert p3_id not in {
        wb_sel["EMPLOYERS"].cell(r, 7).value for r in range(2, 4)
    }
