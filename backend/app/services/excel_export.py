import io
import re
from typing import Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.models.leadflow import Employer, RecruitmentPartner
from app.schemas.leadflow import CANT_FIND


COLUMNS = [
    "S.No.",
    "Name",
    "Email",
    "Contact Number",
    "Company Name",
    "LinkedIn Profile URL",
    "Post URL",
    "Remark",
]

SOFT_LAVENDER_HEX = "EDE9FE"
INK_HEX = "1F1B2E"
MUTED_HEX = "6B6880"
BORDER_HEX = "ECE9F3"

THIN_BORDER = Border(
    left=Side(style="thin", color=BORDER_HEX),
    right=Side(style="thin", color=BORDER_HEX),
    top=Side(style="thin", color=BORDER_HEX),
    bottom=Side(style="thin", color=BORDER_HEX),
)

FORMULA_PREFIXES = ("=", "+", "-", "@")


def _is_url(value: str) -> bool:
    return bool(value and value.startswith(("http://", "https://")))


def _normalize_digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def sanitize_formula_cell(value: str) -> str:
    """Prefix cells starting with = + - @ with a single quote to prevent formula injection."""
    if not value:
        return CANT_FIND
    if value.startswith(FORMULA_PREFIXES):
        return f"'{value}"
    return value


def _dedupe_employers_within_post(rows: Sequence[Employer]) -> list[Employer]:
    seen_keys: set[tuple] = set()
    result: list[Employer] = []
    for row in rows:
        key = (
            row.post_id,
            (row.name or CANT_FIND).strip().lower(),
            (row.email or CANT_FIND).strip().lower(),
            (row.linkedin_profile_url or CANT_FIND).strip().lower().rstrip("/"),
        )
        if key in seen_keys:
            continue
        seen_keys.add(key)
        result.append(row)
    return result


def _filter_and_dedupe_partners_within_post(
    rows: Sequence[RecruitmentPartner],
) -> list[RecruitmentPartner]:
    """
    Exclude rejected and needs_review partners (unless accepted),
    and deduplicate within the same post only.
    """
    seen_by_post: dict[str, list[RecruitmentPartner]] = {}
    result: list[RecruitmentPartner] = []
    for row in rows:
        review_state = getattr(row, "review_state", "accepted") or "accepted"
        if review_state != "accepted":
            continue

        post_rows = seen_by_post.setdefault(row.post_id, [])
        r_email = (row.email or CANT_FIND).strip().lower()
        r_phone = _normalize_digits(row.contact_number or "")
        r_url = (row.linkedin_profile_url or CANT_FIND).strip().lower().rstrip("/")
        r_name = (row.name or CANT_FIND).strip().lower()
        r_comp = (row.company_name or CANT_FIND).strip().lower()

        is_dup = False
        for existing in post_rows:
            e_email = (existing.email or CANT_FIND).strip().lower()
            e_phone = _normalize_digits(existing.contact_number or "")
            e_url = (existing.linkedin_profile_url or CANT_FIND).strip().lower().rstrip("/")
            e_name = (existing.name or CANT_FIND).strip().lower()
            e_comp = (existing.company_name or CANT_FIND).strip().lower()
            if (
                (r_email != CANT_FIND.lower() and r_email == e_email)
                or (len(r_phone) >= 8 and r_phone == e_phone)
                or (r_url != CANT_FIND.lower() and r_url == e_url)
                or (r_name != CANT_FIND.lower() and r_name == e_name and r_comp == e_comp)
            ):
                is_dup = True
                break
        if not is_dup:
            post_rows.append(row)
            result.append(row)
    return result


def _populate_sheet(
    ws,
    records: Sequence,
    default_remark: str,
) -> None:
    ws.freeze_panes = "A2"
    ws.views.sheetView[0].showGridLines = True
    ws.auto_filter.ref = f"A1:H{max(1, len(records) + 1)}"

    header_fill = PatternFill(
        start_color=SOFT_LAVENDER_HEX,
        end_color=SOFT_LAVENDER_HEX,
        fill_type="solid",
    )
    header_font = Font(name="Calibri", size=11, bold=True, color=INK_HEX)
    body_font = Font(name="Calibri", size=10.5, color=INK_HEX)
    link_font = Font(name="Calibri", size=10.5, color="4C2EC4", underline="single")
    muted_font = Font(name="Calibri", size=10.5, italic=True, color=MUTED_HEX)
    zebra_fill = PatternFill(start_color="FAFAF7", end_color="FAFAF7", fill_type="solid")

    for col_idx, col_name in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=col_name)
        cell.fill = header_fill
        cell.font = header_font
        cell.border = THIN_BORDER
        cell.alignment = Alignment(
            horizontal="center" if col_idx == 1 else "left",
            vertical="center",
        )
    ws.row_dimensions[1].height = 26

    for serial, rec in enumerate(records, start=1):
        row_idx = serial + 1
        raw_profile = (rec.linkedin_profile_url or "").strip() or CANT_FIND
        raw_post_url = (rec.post_url or "").strip() or CANT_FIND

        values = [
            serial,
            sanitize_formula_cell((rec.name or "").strip() or CANT_FIND),
            sanitize_formula_cell((rec.email or "").strip() or CANT_FIND),
            sanitize_formula_cell((rec.contact_number or "").strip() or CANT_FIND),
            sanitize_formula_cell((rec.company_name or "").strip() or CANT_FIND),
            raw_profile if _is_url(raw_profile) else sanitize_formula_cell(raw_profile),
            raw_post_url if _is_url(raw_post_url) else sanitize_formula_cell(raw_post_url),
            sanitize_formula_cell(rec.remark or default_remark),
        ]
        ws.row_dimensions[row_idx].height = 22
        for col_idx, val in enumerate(values, start=1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.border = THIN_BORDER
            if row_idx % 2 == 1:
                cell.fill = zebra_fill

            if col_idx == 1:
                cell.alignment = Alignment(horizontal="center", vertical="center")
                cell.font = body_font
            elif col_idx in (6, 7):
                if isinstance(val, str) and _is_url(val):
                    cell.hyperlink = val
                    cell.font = link_font
                elif val == CANT_FIND:
                    cell.font = muted_font
                else:
                    cell.font = body_font
                cell.alignment = Alignment(
                    horizontal="left", vertical="center", wrap_text=False
                )
            elif val == CANT_FIND:
                cell.font = muted_font
                cell.alignment = Alignment(horizontal="left", vertical="center")
            else:
                cell.font = body_font
                cell.alignment = Alignment(horizontal="left", vertical="center")

    min_widths = {1: 8, 2: 22, 3: 28, 4: 20, 5: 24, 6: 38, 7: 44, 8: 24}
    for col_idx in range(1, len(COLUMNS) + 1):
        max_len = len(COLUMNS[col_idx - 1])
        for row_idx in range(2, len(records) + 2):
            val = ws.cell(row=row_idx, column=col_idx).value
            if val is not None:
                max_len = max(max_len, len(str(val)))
        width = max(min_widths.get(col_idx, 16), min(max_len + 4, 58))
        ws.column_dimensions[get_column_letter(col_idx)].width = width


def build_excel_workbook(
    employers: Sequence[Employer],
    partners: Sequence[RecruitmentPartner],
) -> bytes:
    wb = Workbook()

    ws_employers = wb.active
    ws_employers.title = "EMPLOYERS"
    deduped_employers = _dedupe_employers_within_post(employers)
    _populate_sheet(
        ws_employers,
        deduped_employers,
        default_remark="EMPLOYERS",
    )

    ws_partners = wb.create_sheet(title="RECRUITMENT PARTNERS")
    accepted_partners = _filter_and_dedupe_partners_within_post(partners)
    _populate_sheet(
        ws_partners,
        accepted_partners,
        default_remark="RECRUITMENT PARTNERS",
    )

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()
