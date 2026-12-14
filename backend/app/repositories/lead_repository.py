import re
from typing import Optional

from sqlalchemy import desc, func
from sqlalchemy.orm import Session, joinedload

from app.core.url_normalizer import normalize_linkedin_post_url
from app.models.leadflow import (
    AnalysedPost,
    AppSetting,
    Employer,
    ExtractedContact,
    ExtractionSource,
    RecruitmentPartner,
)
from app.schemas.leadflow import CANT_FIND


def _norm_str(val: Optional[str]) -> str:
    return (val or "").strip().lower()


def _norm_url(val: Optional[str]) -> str:
    return _norm_str(val).rstrip("/")


def _norm_digits(val: Optional[str]) -> str:
    return re.sub(r"\D", "", val or "")


def _entity_identity_keys(record) -> list[tuple[str, str]]:
    """
    Build normalized keys used solely to flag cross-post repeats
    ("seen_in_posts_count") without merging or removing rows across posts.
    """
    keys: list[tuple[str, str]] = []
    email = _norm_str(record.email)
    if email and email != CANT_FIND.lower():
        keys.append(("email", email))

    digits = _norm_digits(record.contact_number)
    if len(digits) >= 8:
        keys.append(("phone", digits))

    url = _norm_url(record.linkedin_profile_url)
    if url and url != CANT_FIND.lower():
        keys.append(("url", url))

    name = _norm_str(record.name)
    comp = _norm_str(record.company_name)
    if name and name != CANT_FIND.lower():
        if comp and comp != CANT_FIND.lower():
            keys.append(("name_company", f"{name}::{comp}"))
        elif not keys:
            keys.append(("name", name))

    return keys


def compute_seen_in_posts_map(records: list) -> dict[str, int]:
    """Return {record.id: distinct_post_count} across all posts."""
    key_to_posts: dict[tuple[str, str], set[str]] = {}
    record_keys: dict[str, list[tuple[str, str]]] = {}

    for rec in records:
        keys = _entity_identity_keys(rec)
        record_keys[rec.id] = keys
        for k in keys:
            key_to_posts.setdefault(k, set()).add(rec.post_id)

    result: dict[str, int] = {}
    for rec in records:
        matched_posts: set[str] = {rec.post_id}
        for k in record_keys.get(rec.id, []):
            matched_posts.update(key_to_posts.get(k, set()))
        result[rec.id] = len(matched_posts)
    return result


class PostRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_url(self, raw_url: str) -> Optional[AnalysedPost]:
        normalized = normalize_linkedin_post_url(raw_url)
        return (
            self.db.query(AnalysedPost)
            .filter(AnalysedPost.url == normalized)
            .first()
        )

    def create_post(
        self,
        *,
        url: str,
        author_name: str = CANT_FIND,
        author_profile_url: str = CANT_FIND,
        post_content: str = "",
        content_mode: str = "paste",
        comments_count: int = 0,
        status: str = "completed",
        access_note: Optional[str] = None,
    ) -> AnalysedPost:
        normalized_url = normalize_linkedin_post_url(url)
        row = AnalysedPost(
            url=normalized_url,
            author_name=author_name,
            author_profile_url=author_profile_url,
            post_content=post_content,
            content_mode=content_mode,
            comments_count=comments_count,
            status=status,
            access_note=access_note,
        )
        self.db.add(row)
        self.db.flush()
        return row

    def add_extracted_contact(
        self,
        *,
        post_id: str,
        owner_type: str,
        owner_id: str,
        kind: str,
        value: str,
        original_text: str,
    ) -> ExtractedContact:
        row = ExtractedContact(
            post_id=post_id,
            owner_type=owner_type,
            owner_id=owner_id,
            kind=kind,
            value=value,
            original_text=original_text,
        )
        self.db.add(row)
        self.db.flush()
        return row

    def add_extraction_source(
        self,
        *,
        post_id: str,
        owner_type: str,
        owner_id: str,
        field: str,
        source_type: str,
        comment_index: Optional[int],
        snippet: str,
        full_text: str,
        start_offset: Optional[int],
        end_offset: Optional[int],
    ) -> ExtractionSource:
        row = ExtractionSource(
            post_id=post_id,
            owner_type=owner_type,
            owner_id=owner_id,
            field=field,
            source_type=source_type,
            comment_index=comment_index,
            snippet=snippet,
            full_text=full_text,
            start_offset=start_offset,
            end_offset=end_offset,
        )
        self.db.add(row)
        self.db.flush()
        return row

    def sources_for_owners(
        self, owner_type: str, owner_ids: list[str]
    ) -> dict[str, list[ExtractionSource]]:
        if not owner_ids:
            return {}
        rows = (
            self.db.query(ExtractionSource)
            .filter(
                ExtractionSource.owner_type == owner_type,
                ExtractionSource.owner_id.in_(owner_ids),
            )
            .all()
        )
        grouped: dict[str, list[ExtractionSource]] = {}
        for r in rows:
            grouped.setdefault(r.owner_id, []).append(r)
        return grouped

    def list_all(self) -> list[AnalysedPost]:
        return (
            self.db.query(AnalysedPost)
            .options(
                joinedload(AnalysedPost.employers),
                joinedload(AnalysedPost.recruitment_partners),
            )
            .order_by(desc(AnalysedPost.analysed_at), desc(AnalysedPost.id))
            .all()
        )

    def get_by_id(self, post_id: str) -> Optional[AnalysedPost]:
        return (
            self.db.query(AnalysedPost)
            .options(
                joinedload(AnalysedPost.employers),
                joinedload(AnalysedPost.recruitment_partners),
                joinedload(AnalysedPost.contacts),
                joinedload(AnalysedPost.sources),
            )
            .filter(AnalysedPost.id == post_id)
            .first()
        )

    def delete_by_id(self, post_id: str) -> bool:
        post = self.db.query(AnalysedPost).filter(AnalysedPost.id == post_id).first()
        if not post:
            return False
        self.db.delete(post)
        self.db.commit()
        return True

    def delete_all(self) -> None:
        self.db.query(ExtractionSource).delete()
        self.db.query(ExtractedContact).delete()
        self.db.query(Employer).delete()
        self.db.query(RecruitmentPartner).delete()
        self.db.query(AnalysedPost).delete()
        self.db.commit()


class EmployerRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        *,
        post_id: str,
        name: str,
        email: str,
        contact_number: str,
        company_name: str,
        linkedin_profile_url: str,
        post_url: str,
    ) -> Employer:
        row = Employer(
            post_id=post_id,
            name=name,
            email=email,
            contact_number=contact_number,
            company_name=company_name,
            linkedin_profile_url=linkedin_profile_url,
            post_url=post_url,
            remark="EMPLOYERS",
        )
        self.db.add(row)
        self.db.flush()
        return row

    def list_filtered(
        self,
        *,
        post_id: Optional[str] = None,
        search: Optional[str] = None,
        sort_by: str = "created_at",
        sort_dir: str = "desc",
    ) -> tuple[list[Employer], dict[str, int]]:
        all_rows = self.db.query(Employer).all()
        seen_map = compute_seen_in_posts_map(all_rows)

        query = self.db.query(Employer)
        if post_id is not None:
            query = query.filter(Employer.post_id == post_id)
        if search and search.strip():
            term = f"%{search.strip()}%"
            query = query.filter(
                Employer.name.ilike(term)
                | Employer.email.ilike(term)
                | Employer.company_name.ilike(term)
                | Employer.contact_number.ilike(term)
                | Employer.post_url.ilike(term)
            )
        sort_col = {
            "name": Employer.name,
            "email": Employer.email,
            "company_name": Employer.company_name,
            "created_at": Employer.created_at,
        }.get(sort_by, Employer.created_at)
        query = query.order_by(sort_col.asc() if sort_dir == "asc" else sort_col.desc())
        return query.all(), seen_map

    def bulk_delete(self, ids: list[str]) -> int:
        if not ids:
            return 0
        deleted = (
            self.db.query(Employer)
            .filter(Employer.id.in_(ids))
            .delete(synchronize_session=False)
        )
        self.db.commit()
        return deleted

    def list_for_export(
        self,
        post_id: Optional[str] = None,
        post_ids: Optional[list[str]] = None,
    ) -> list[Employer]:
        q = self.db.query(Employer).order_by(Employer.created_at.asc())
        if post_id is not None:
            q = q.filter(Employer.post_id == post_id)
        elif post_ids:
            q = q.filter(Employer.post_id.in_(post_ids))
        return q.all()

    def get_by_id(self, employer_id: str) -> Optional[Employer]:
        return self.db.query(Employer).filter(Employer.id == employer_id).first()

    def update(self, row: Employer, updates: dict[str, str]) -> Employer:
        for field, val in updates.items():
            setattr(row, field, val)
        row.remark = "EMPLOYERS"
        self.db.commit()
        self.db.refresh(row)
        return row

    def delete(self, employer_id: str) -> bool:
        row = self.get_by_id(employer_id)
        if not row:
            return False
        self.db.delete(row)
        self.db.commit()
        return True


class PartnerRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        *,
        post_id: str,
        name: str,
        email: str,
        contact_number: str,
        company_name: str,
        linkedin_profile_url: str,
        post_url: str,
        confidence: float = 1.0,
        signals_json: str = "[]",
        review_state: str = "accepted",
    ) -> RecruitmentPartner:
        row = RecruitmentPartner(
            post_id=post_id,
            name=name,
            email=email,
            contact_number=contact_number,
            company_name=company_name,
            linkedin_profile_url=linkedin_profile_url,
            post_url=post_url,
            remark="RECRUITMENT PARTNERS",
            confidence=confidence,
            signals_json=signals_json,
            review_state=review_state,
        )
        self.db.add(row)
        self.db.flush()
        return row

    def list_filtered(
        self,
        *,
        post_id: Optional[str] = None,
        search: Optional[str] = None,
        sort_by: str = "created_at",
        sort_dir: str = "desc",
    ) -> tuple[list[RecruitmentPartner], dict[str, int]]:
        all_rows = self.db.query(RecruitmentPartner).all()
        seen_map = compute_seen_in_posts_map(all_rows)

        query = self.db.query(RecruitmentPartner)
        if post_id is not None:
            query = query.filter(RecruitmentPartner.post_id == post_id)
        if search and search.strip():
            term = f"%{search.strip()}%"
            query = query.filter(
                RecruitmentPartner.name.ilike(term)
                | RecruitmentPartner.email.ilike(term)
                | RecruitmentPartner.company_name.ilike(term)
                | RecruitmentPartner.contact_number.ilike(term)
                | RecruitmentPartner.post_url.ilike(term)
            )
        sort_col = {
            "name": RecruitmentPartner.name,
            "email": RecruitmentPartner.email,
            "company_name": RecruitmentPartner.company_name,
            "created_at": RecruitmentPartner.created_at,
        }.get(sort_by, RecruitmentPartner.created_at)
        query = query.order_by(sort_col.asc() if sort_dir == "asc" else sort_col.desc())
        return query.all(), seen_map

    def list_for_export(
        self,
        post_id: Optional[str] = None,
        post_ids: Optional[list[str]] = None,
        accepted_only: bool = False,
    ) -> list[RecruitmentPartner]:
        q = self.db.query(RecruitmentPartner).order_by(
            RecruitmentPartner.created_at.asc()
        )
        if post_id is not None:
            q = q.filter(RecruitmentPartner.post_id == post_id)
        elif post_ids:
            q = q.filter(RecruitmentPartner.post_id.in_(post_ids))
        if accepted_only:
            q = q.filter(RecruitmentPartner.review_state == "accepted")
        return q.all()

    def get_by_id(self, partner_id: str) -> Optional[RecruitmentPartner]:
        return (
            self.db.query(RecruitmentPartner)
            .filter(RecruitmentPartner.id == partner_id)
            .first()
        )

    def update(
        self, row: RecruitmentPartner, updates: dict[str, str]
    ) -> RecruitmentPartner:
        for field, val in updates.items():
            setattr(row, field, val)
        row.remark = "RECRUITMENT PARTNERS"
        self.db.commit()
        self.db.refresh(row)
        return row

    def delete(self, partner_id: str) -> bool:
        row = self.get_by_id(partner_id)
        if not row:
            return False
        self.db.delete(row)
        self.db.commit()
        return True

    def bulk_delete(self, ids: list[str]) -> int:
        if not ids:
            return 0
        deleted = (
            self.db.query(RecruitmentPartner)
            .filter(RecruitmentPartner.id.in_(ids))
            .delete(synchronize_session=False)
        )
        self.db.commit()
        return deleted


class StatsRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_counts(self) -> tuple[int, int, int]:
        posts = self.db.query(func.count(AnalysedPost.id)).scalar() or 0
        employers = self.db.query(func.count(Employer.id)).scalar() or 0
        partners = self.db.query(func.count(RecruitmentPartner.id)).scalar() or 0
        return posts, employers, partners


class SettingsRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, key: str, default: str) -> str:
        row = self.db.query(AppSetting).filter(AppSetting.key == key).first()
        return row.value if row and row.value else default

    def set(self, key: str, value: str) -> None:
        row = self.db.query(AppSetting).filter(AppSetting.key == key).first()
        if row:
            row.value = value
        else:
            self.db.add(AppSetting(key=key, value=value))
