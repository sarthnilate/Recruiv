from datetime import datetime
import json
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import configure_logging, log_event
from app.extraction import (
    ContactRegexExtractor,
    ExtractionPipeline,
    PageTextSplitter,
)
from app.models.leadflow import AnalysedPost
from app.providers import (
    UNABLE_TO_ACCESS_POST_MSG,
    AccessReport,
    AcquireInput,
    ContentProviderRegistry,
    FileImportProvider,
    NotAuthorisedError,
    OfficialLinkedInApiProvider,
)
from app.repositories import (
    EmployerRepository,
    PartnerRepository,
    PostRepository,
    SettingsRepository,
    StatsRepository,
    compute_seen_in_posts_map,
)
from app.schemas.leadflow import (
    CANT_FIND,
    AccessReportSchema,
    AcquirePostRequest,
    AcquiredCommentSchema,
    AcquiredContentSchema,
    AnalysePostRequest,
    AnalysePostResponse,
    AnalysedPostDetailSchema,
    AnalysedPostSummarySchema,
    ContactMatchSchema,
    DashboardStatsSchema,
    EmployerSchema,
    EmployerUpdateRequest,
    ExtractedContactSchema,
    ExtractionSourceSchema,
    ExtractionSummarySchema,
    ParsePostRequest,
    ParsePostResponse,
    ParsedCommentInput,
    PostCreateRequest,
    RecruitmentPartnerSchema,
    RecruitmentPartnerUpdateRequest,
    SettingsSchema,
    SettingsUpdateRequest,
)
from app.services.excel_export import build_excel_workbook

logger = configure_logging(settings.LOG_LEVEL)


def _clean_edit_value(value: Optional[str]) -> str:
    if value is None:
        return CANT_FIND
    stripped = value.strip()
    return stripped if stripped else CANT_FIND


class DuplicatePostError(Exception):
    """Raised when an analysed_posts record with the same normalised URL exists."""


class LeadFlowService:
    """
    Service layer sitting between `api` and `(providers, extraction, repositories)`.
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        self.providers = ContentProviderRegistry()
        self.extraction = ExtractionPipeline()
        self.splitter = PageTextSplitter()
        self.regex_extractor = ContactRegexExtractor()
        self.posts = PostRepository(db)
        self.employers = EmployerRepository(db)
        self.partners = PartnerRepository(db)
        self.stats = StatsRepository(db)
        self.settings_repo = SettingsRepository(db)

    def _serialize_post_detail(self, post: AnalysedPost) -> AnalysedPostDetailSchema:
        all_employers = self.employers.list_for_export()
        emp_seen = compute_seen_in_posts_map(all_employers)
        all_partners = self.partners.list_for_export()
        part_seen = compute_seen_in_posts_map(all_partners)

        emp_sources_map: dict[str, list[ExtractionSourceSchema]] = {}
        part_sources_map: dict[str, list[ExtractionSourceSchema]] = {}
        for s in post.sources:
            schema = ExtractionSourceSchema.model_validate(s)
            if s.owner_type == "employer":
                emp_sources_map.setdefault(s.owner_id, []).append(schema)
            else:
                part_sources_map.setdefault(s.owner_id, []).append(schema)

        emp_schemas = [
            EmployerSchema(
                id=e.id,
                post_id=e.post_id,
                name=e.name,
                email=e.email,
                contact_number=e.contact_number,
                company_name=e.company_name,
                linkedin_profile_url=e.linkedin_profile_url,
                post_url=e.post_url,
                remark="EMPLOYERS",
                seen_in_posts_count=emp_seen.get(e.id, 1),
                sources=emp_sources_map.get(e.id, []),
                created_at=e.created_at,
                updated_at=e.updated_at,
            )
            for e in post.employers
        ]
        part_schemas = [
            RecruitmentPartnerSchema(
                id=p.id,
                post_id=p.post_id,
                name=p.name,
                email=p.email,
                contact_number=p.contact_number,
                company_name=p.company_name,
                linkedin_profile_url=p.linkedin_profile_url,
                post_url=p.post_url,
                remark="RECRUITMENT PARTNERS",
                confidence=p.confidence,
                signals_json=p.signals_json,
                review_state=p.review_state,
                seen_in_posts_count=part_seen.get(p.id, 1),
                sources=part_sources_map.get(p.id, []),
                created_at=p.created_at,
                updated_at=p.updated_at,
            )
            for p in post.recruitment_partners
        ]

        return AnalysedPostDetailSchema(
            id=post.id,
            url=post.url,
            author_name=post.author_name,
            author_profile_url=post.author_profile_url,
            post_content=post.post_content,
            content_mode=post.content_mode,
            comments_count=post.comments_count,
            analysed_at=post.analysed_at,
            status=post.status,
            access_note=post.access_note,
            employer_count=len(emp_schemas),
            partner_count=len(part_schemas),
            employers=emp_schemas,
            recruitment_partners=part_schemas,
            extracted_contacts=[
                ExtractedContactSchema.model_validate(c) for c in post.contacts
            ],
            extraction_sources=[
                ExtractionSourceSchema.model_validate(s) for s in post.sources
            ],
        )

    def get_stats(self) -> DashboardStatsSchema:
        posts, employers, partners = self.stats.get_counts()
        return DashboardStatsSchema(
            total_posts_analysed=posts,
            total_employers=employers,
            total_recruitment_partners=partners,
            total_records=employers + partners,
        )

    def parse_upload(self, filename: str, content: bytes) -> dict:
        return FileImportProvider.parse_file(filename, content)

    def parse_deterministic(self, payload: ParsePostRequest) -> ParsePostResponse:
        """
        Purely deterministic page splitting + contact regex extraction (NO AI).
        """
        if payload.raw_blob is not None and payload.post_body is None:
            res = self.splitter.split(payload.raw_blob)
            post_body = res.post_body
            author_name = res.author_name
            author_headline = res.author_headline
            author_company = res.author_company
            comments = [
                ParsedCommentInput(
                    index=c.index,
                    author_name=c.author_name,
                    headline=c.headline,
                    text=c.text,
                    author_profile_url=c.author_profile_url,
                )
                for c in res.comments
            ]
            parse_confidence = res.parse_confidence
            warnings = res.warnings
            needs_review = res.needs_review
        else:
            post_body = (payload.post_body or "").strip()
            author_name = payload.author_name
            author_headline = payload.author_headline
            author_company = payload.author_company
            comments = [
                ParsedCommentInput(
                    index=idx,
                    author_name=c.author_name,
                    headline=c.headline,
                    text=c.text,
                    author_profile_url=c.author_profile_url,
                )
                for idx, c in enumerate(payload.comments or [], start=1)
            ]
            parse_confidence = 1.0 if post_body else 0.4
            warnings = [] if post_body else ["Post body appears empty."]
            needs_review = not bool(post_body)

        contacts: list[ContactMatchSchema] = []
        for m in self.regex_extractor.extract(post_body, source="post"):
            contacts.append(
                ContactMatchSchema(
                    kind=m.kind,
                    value=m.value,
                    normalised=m.normalised,
                    original_text=m.original_text,
                    start=m.start,
                    end=m.end,
                    source=m.source,
                )
            )
        for c in comments:
            blob = "\n".join(p for p in [c.headline or "", c.text] if p)
            for m in self.regex_extractor.extract(blob, source=f"comment:{c.index}"):
                contacts.append(
                    ContactMatchSchema(
                        kind=m.kind,
                        value=m.value,
                        normalised=m.normalised,
                        original_text=m.original_text,
                        start=m.start,
                        end=m.end,
                        source=m.source,
                    )
                )

        log_event(
            logger,
            "deterministic_parse",
            comments_count=len(comments),
            contacts_count=len(contacts),
            confidence=parse_confidence,
        )
        return ParsePostResponse(
            author_name=author_name,
            author_headline=author_headline,
            author_company=author_company,
            post_body=post_body,
            comments=comments,
            parse_confidence=parse_confidence,
            warnings=warnings,
            needs_review=needs_review,
            contacts=contacts,
        )

    async def acquire_post_content(
        self,
        payload: AcquirePostRequest,
        *,
        file_name: Optional[str] = None,
        file_bytes: Optional[bytes] = None,
    ) -> AcquiredContentSchema:
        acquire_input = AcquireInput(
            post_url=payload.post_url,
            mode=payload.mode,
            post_text=payload.post_text,
            comments_text=payload.comments_text,
            author_name=payload.author_name,
            author_profile_url=payload.author_profile_url,
            author_company=payload.author_company,
            author_contact_info=payload.author_contact_info,
            file_name=file_name,
            file_bytes=file_bytes,
            ocr_reviewed_text=payload.ocr_reviewed_text,
        )
        try:
            acquired = await self.providers.acquire_content(acquire_input)
        except NotAuthorisedError as exc:
            report = AccessReport(
                post="missing",
                comments="missing",
                author_contact_info="not_provided",
                mode="api",
                notes=[UNABLE_TO_ACCESS_POST_MSG, str(exc)],
            )
            log_event(logger, "post_acquire_unauthorised", mode="api")
            return AcquiredContentSchema(
                post_url=payload.post_url,
                post_text="",
                author_name=payload.author_name,
                author_profile_url=payload.author_profile_url,
                author_company=payload.author_company,
                author_contact_info=payload.author_contact_info,
                comments=[],
                access=AccessReportSchema(
                    post=report.post,
                    comments=report.comments,
                    author_contact_info=report.author_contact_info,
                    mode=report.mode,
                    notes=report.notes,
                    requires_review=report.requires_review,
                    comments_count=0,
                    summary_text=report.summary_text(),
                ),
            )

        log_event(
            logger,
            "post_acquired",
            mode=acquired.access.mode,
            post_status=acquired.access.post,
            comments_count=acquired.access.comments_count,
        )
        return AcquiredContentSchema(
            post_url=acquired.post_url,
            post_text=acquired.post_text,
            author_name=acquired.author_name,
            author_profile_url=acquired.author_profile_url,
            author_company=acquired.author_company,
            author_contact_info=acquired.author_contact_info,
            comments=[
                AcquiredCommentSchema(
                    index=c.index,
                    author_name=c.author_name,
                    author_profile_url=c.author_profile_url,
                    headline=c.headline,
                    text=c.text,
                )
                for c in acquired.comments
            ],
            access=AccessReportSchema(
                post=acquired.access.post,
                comments=acquired.access.comments,
                author_contact_info=acquired.access.author_contact_info,
                mode=acquired.access.mode,
                notes=acquired.access.notes,
                requires_review=acquired.access.requires_review,
                comments_count=acquired.access.comments_count,
                summary_text=acquired.access.summary_text(),
            ),
        )

    def create_post(self, payload: PostCreateRequest) -> AnalysedPostDetailSchema:
        try:
            row = self.posts.create_post(
                url=payload.url,
                author_name=payload.author_name,
                author_profile_url=payload.author_profile_url,
                post_content=payload.post_content,
                content_mode=payload.content_mode,
                comments_count=payload.comments_count,
                status=payload.status,
                access_note=payload.access_note,
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise DuplicatePostError(
                "A post with this normalised LinkedIn URL already exists."
            ) from exc

        log_event(
            logger,
            "post_created",
            post_id=row.id,
            content_mode=row.content_mode,
            status=row.status,
        )
        refreshed = self.posts.get_by_id(row.id)
        return self._serialize_post_detail(refreshed)

    async def analyse_post(self, payload: AnalysePostRequest) -> AnalysePostResponse:
        existing = self.posts.get_by_url(payload.post_url)
        if existing:
            if not payload.replace_existing:
                date_str = existing.analysed_at.strftime("%Y-%m-%d %H:%M UTC")
                return AnalysePostResponse(
                    status="already_analysed",
                    message=f"You analysed this post on {date_str}",
                    existing_post_id=existing.id,
                    existing_analysed_at=existing.analysed_at,
                )
            self.posts.delete_by_id(existing.id)

        try:
            access_res = await self.providers.acquire(payload)
        except NotAuthorisedError as exc:
            return AnalysePostResponse(
                status="needs_post_content",
                message=f"{UNABLE_TO_ACCESS_POST_MSG} ({exc})",
            )
        if not access_res.post_accessible:
            return AnalysePostResponse(
                status="needs_post_content",
                message=access_res.error_message,
            )

        ai_provider = self.settings_repo.get("ai_provider", settings.AI_PROVIDER)
        ollama_url = self.settings_repo.get("ollama_base_url", settings.OLLAMA_BASE_URL)
        ollama_model = self.settings_repo.get("ollama_model", settings.OLLAMA_MODEL)
        openai_url = self.settings_repo.get("openai_base_url", settings.OPENAI_BASE_URL)
        openai_model = self.settings_repo.get("openai_model", settings.OPENAI_MODEL)
        openai_consent = (
            self.settings_repo.get("openai_consent_granted", "false").lower() == "true"
        )

        extracted = await self.extraction.run(
            access_res,
            ai_mode=ai_provider,
            ollama_base_url=ollama_url,
            ollama_model=ollama_model,
            openai_base_url=openai_url,
            openai_model=openai_model,
            openai_consent_granted=openai_consent,
        )

        notices = [
            n for n in [access_res.comments_notice, extracted.partners_notice] if n
        ]
        combined_notice = " ".join(notices) if notices else None
        status_label = "completed" if access_res.comments_accessible else "partial"

        mode_map = {
            "official_linkedin_api": "api",
            "file_import": "file",
            "ocr": "screenshot",
        }
        content_mode = mode_map.get(access_res.data_source, payload.content_mode)

        try:
            post_record = self.posts.create_post(
                url=access_res.post_url,
                author_name=extracted.employer.name,
                author_profile_url=extracted.employer.linkedin_profile_url,
                post_content=access_res.post_content,
                content_mode=content_mode,
                comments_count=len(access_res.comments),
                status=status_label,
                access_note=combined_notice,
            )

            def _resolve_full_text(source_type: str, comment_index: Optional[int]) -> str:
                if source_type == "post":
                    return access_res.post_content
                if source_type == "author_profile":
                    return access_res.author_contact_info or ""
                if source_type == "comment" and comment_index is not None:
                    c_match = next(
                        (c for c in access_res.comments if c.index == comment_index),
                        None,
                    )
                    if c_match:
                        return "\n".join(
                            p
                            for p in [
                                c_match.author_name or "",
                                c_match.headline or "",
                                c_match.text,
                            ]
                            if p
                        )
                return " | ".join(
                    p
                    for p in [
                        access_res.author_name or "",
                        access_res.author_company or "",
                        access_res.author_profile_url or "",
                    ]
                    if p
                )

            emp = extracted.employer
            emp_row = self.employers.create(
                post_id=post_record.id,
                name=emp.name,
                email=emp.email,
                contact_number=emp.contact_number,
                company_name=emp.company_name,
                linkedin_profile_url=emp.linkedin_profile_url,
                post_url=emp.post_url,
            )

            for attr in emp.attributions:
                if attr.contact_kind:
                    self.posts.add_extracted_contact(
                        post_id=post_record.id,
                        owner_type="employer",
                        owner_id=emp_row.id,
                        kind=attr.contact_kind,
                        value=attr.field_value,
                        original_text=attr.snippet,
                    )
                self.posts.add_extraction_source(
                    post_id=post_record.id,
                    owner_type="employer",
                    owner_id=emp_row.id,
                    field=attr.field_name,
                    source_type=attr.source_type,
                    comment_index=attr.comment_index,
                    snippet=attr.snippet,
                    full_text=_resolve_full_text(
                        attr.source_type, attr.comment_index
                    ),
                    start_offset=attr.start_offset,
                    end_offset=attr.end_offset,
                )

            for partner in extracted.recruitment_partners:
                p_row = self.partners.create(
                    post_id=post_record.id,
                    name=partner.name,
                    email=partner.email,
                    contact_number=partner.contact_number,
                    company_name=partner.company_name,
                    linkedin_profile_url=partner.linkedin_profile_url,
                    post_url=partner.post_url,
                    confidence=partner.confidence,
                    signals_json=json.dumps(partner.signals),
                    review_state=partner.review_state,
                )
                for attr in partner.attributions:
                    if attr.contact_kind:
                        self.posts.add_extracted_contact(
                            post_id=post_record.id,
                            owner_type="recruitment_partner",
                            owner_id=p_row.id,
                            kind=attr.contact_kind,
                            value=attr.field_value,
                            original_text=attr.snippet,
                        )
                    self.posts.add_extraction_source(
                        post_id=post_record.id,
                        owner_type="recruitment_partner",
                        owner_id=p_row.id,
                        field=attr.field_name,
                        source_type=attr.source_type,
                        comment_index=attr.comment_index,
                        snippet=attr.snippet,
                        full_text=_resolve_full_text(
                            attr.source_type, attr.comment_index
                        ),
                        start_offset=attr.start_offset,
                        end_offset=attr.end_offset,
                    )

            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise DuplicatePostError(
                "A post with this normalised LinkedIn URL already exists."
            ) from exc

        log_event(
            logger,
            "post_analysed",
            post_id=post_record.id,
            content_mode=content_mode,
            comments_count=len(access_res.comments),
            partners_count=len(extracted.recruitment_partners),
            status=status_label,
        )

        refreshed = self.posts.get_by_id(post_record.id)
        return AnalysePostResponse(
            status="completed"
            if access_res.comments_accessible
            else "partial_no_comments",
            comments_notice=access_res.comments_notice,
            partners_notice=(
                extracted.partners_notice if access_res.comments_accessible else None
            ),
            extraction_summary=ExtractionSummarySchema(
                engine_label=extracted.summary.engine_label,
                total_comments_processed=extracted.summary.total_comments_processed,
                accepted_partners_count=extracted.summary.accepted_partners_count,
                needs_review_partners_count=extracted.summary.needs_review_partners_count,
                dropped_low_confidence_count=extracted.summary.dropped_low_confidence_count,
                rejected_hallucination_count=extracted.summary.rejected_hallucination_count,
                duplicates_removed_count=extracted.summary.duplicates_removed_count,
            ),
            post=self._serialize_post_detail(refreshed),
            structured_json=extracted.to_structured_json(),
        )

    def lookup_post_by_url(self, raw_url: str) -> Optional[AnalysedPostSummarySchema]:
        try:
            row = self.posts.get_by_url(raw_url)
        except ValueError:
            return None
        if not row:
            return None
        return AnalysedPostSummarySchema(
            id=row.id,
            url=row.url,
            author_name=row.author_name,
            author_profile_url=row.author_profile_url,
            post_content=row.post_content,
            content_mode=row.content_mode,
            comments_count=row.comments_count,
            analysed_at=row.analysed_at,
            status=row.status,
            access_note=row.access_note,
            employer_count=len(row.employers),
            partner_count=len(row.recruitment_partners),
        )

    def list_posts(self) -> list[AnalysedPostSummarySchema]:
        posts = self.posts.list_all()
        return [
            AnalysedPostSummarySchema(
                id=p.id,
                url=p.url,
                author_name=p.author_name,
                author_profile_url=p.author_profile_url,
                post_content=p.post_content,
                content_mode=p.content_mode,
                comments_count=p.comments_count,
                analysed_at=p.analysed_at,
                status=p.status,
                access_note=p.access_note,
                employer_count=len(p.employers),
                partner_count=len(p.recruitment_partners),
            )
            for p in posts
        ]

    def get_post(self, post_id: str) -> Optional[AnalysedPostDetailSchema]:
        post = self.posts.get_by_id(post_id)
        return self._serialize_post_detail(post) if post else None

    def delete_post(self, post_id: str) -> bool:
        deleted = self.posts.delete_by_id(post_id)
        if deleted:
            log_event(logger, "post_deleted", post_id=post_id)
        return deleted

    def list_employers(
        self,
        *,
        post_id: Optional[str] = None,
        search: Optional[str] = None,
        sort_by: str = "created_at",
        sort_dir: str = "desc",
    ) -> list[EmployerSchema]:
        rows, seen_map = self.employers.list_filtered(
            post_id=post_id, search=search, sort_by=sort_by, sort_dir=sort_dir
        )
        sources_map = self.posts.sources_for_owners(
            "employer", [r.id for r in rows]
        )
        return [
            EmployerSchema(
                id=r.id,
                post_id=r.post_id,
                name=r.name,
                email=r.email,
                contact_number=r.contact_number,
                company_name=r.company_name,
                linkedin_profile_url=r.linkedin_profile_url,
                post_url=r.post_url,
                remark="EMPLOYERS",
                seen_in_posts_count=seen_map.get(r.id, 1),
                sources=[
                    ExtractionSourceSchema.model_validate(s)
                    for s in sources_map.get(r.id, [])
                ],
                created_at=r.created_at,
                updated_at=r.updated_at,
            )
            for r in rows
        ]

    def update_employer(
        self, employer_id: str, payload: EmployerUpdateRequest
    ) -> Optional[EmployerSchema]:
        row = self.employers.get_by_id(employer_id)
        if not row:
            return None
        updates = {
            k: _clean_edit_value(v)
            for k, v in payload.model_dump(exclude_unset=True).items()
        }
        updated = self.employers.update(row, updates)
        all_rows = self.employers.list_for_export()
        seen_map = compute_seen_in_posts_map(all_rows)
        sources_map = self.posts.sources_for_owners("employer", [updated.id])
        log_event(logger, "employer_updated", employer_id=employer_id)
        return EmployerSchema(
            id=updated.id,
            post_id=updated.post_id,
            name=updated.name,
            email=updated.email,
            contact_number=updated.contact_number,
            company_name=updated.company_name,
            linkedin_profile_url=updated.linkedin_profile_url,
            post_url=updated.post_url,
            remark="EMPLOYERS",
            seen_in_posts_count=seen_map.get(updated.id, 1),
            sources=[
                ExtractionSourceSchema.model_validate(s)
                for s in sources_map.get(updated.id, [])
            ],
            created_at=updated.created_at,
            updated_at=updated.updated_at,
        )

    def delete_employer(self, employer_id: str) -> bool:
        deleted = self.employers.delete(employer_id)
        if deleted:
            log_event(logger, "employer_deleted", employer_id=employer_id)
        return deleted

    def bulk_delete_employers(self, ids: list[str]) -> int:
        count = self.employers.bulk_delete(ids)
        log_event(logger, "employers_bulk_deleted", count=count)
        return count

    def list_partners(
        self,
        *,
        post_id: Optional[str] = None,
        search: Optional[str] = None,
        sort_by: str = "created_at",
        sort_dir: str = "desc",
    ) -> list[RecruitmentPartnerSchema]:
        rows, seen_map = self.partners.list_filtered(
            post_id=post_id, search=search, sort_by=sort_by, sort_dir=sort_dir
        )
        sources_map = self.posts.sources_for_owners(
            "recruitment_partner", [r.id for r in rows]
        )
        return [
            RecruitmentPartnerSchema(
                id=r.id,
                post_id=r.post_id,
                name=r.name,
                email=r.email,
                contact_number=r.contact_number,
                company_name=r.company_name,
                linkedin_profile_url=r.linkedin_profile_url,
                post_url=r.post_url,
                remark="RECRUITMENT PARTNERS",
                confidence=r.confidence,
                signals_json=r.signals_json,
                review_state=r.review_state,
                seen_in_posts_count=seen_map.get(r.id, 1),
                sources=[
                    ExtractionSourceSchema.model_validate(s)
                    for s in sources_map.get(r.id, [])
                ],
                created_at=r.created_at,
                updated_at=r.updated_at,
            )
            for r in rows
        ]

    def update_partner(
        self, partner_id: str, payload: RecruitmentPartnerUpdateRequest
    ) -> Optional[RecruitmentPartnerSchema]:
        row = self.partners.get_by_id(partner_id)
        if not row:
            return None
        raw = payload.model_dump(exclude_unset=True)
        updates = {}
        for k, v in raw.items():
            updates[k] = v if k == "review_state" else _clean_edit_value(v)
        updated = self.partners.update(row, updates)
        all_rows = self.partners.list_for_export()
        seen_map = compute_seen_in_posts_map(all_rows)
        sources_map = self.posts.sources_for_owners(
            "recruitment_partner", [updated.id]
        )
        log_event(logger, "partner_updated", partner_id=partner_id)
        return RecruitmentPartnerSchema(
            id=updated.id,
            post_id=updated.post_id,
            name=updated.name,
            email=updated.email,
            contact_number=updated.contact_number,
            company_name=updated.company_name,
            linkedin_profile_url=updated.linkedin_profile_url,
            post_url=updated.post_url,
            remark="RECRUITMENT PARTNERS",
            confidence=updated.confidence,
            signals_json=updated.signals_json,
            review_state=updated.review_state,
            seen_in_posts_count=seen_map.get(updated.id, 1),
            sources=[
                ExtractionSourceSchema.model_validate(s)
                for s in sources_map.get(updated.id, [])
            ],
            created_at=updated.created_at,
            updated_at=updated.updated_at,
        )

    def delete_partner(self, partner_id: str) -> bool:
        deleted = self.partners.delete(partner_id)
        if deleted:
            log_event(logger, "partner_deleted", partner_id=partner_id)
        return deleted

    def bulk_delete_partners(self, ids: list[str]) -> int:
        count = self.partners.bulk_delete(ids)
        log_event(logger, "partners_bulk_deleted", count=count)
        return count

    def delete_all_records(self) -> None:
        self.posts.delete_all()
        log_event(logger, "all_records_cleared")

    def export_excel(
        self,
        post_id: Optional[str] = None,
        post_ids: Optional[list[str]] = None,
    ) -> Optional[tuple[bytes, str]]:
        if post_id is not None and not self.posts.get_by_id(post_id):
            return None

        employers = self.employers.list_for_export(
            post_id=post_id, post_ids=post_ids
        )
        partners = self.partners.list_for_export(
            post_id=post_id, post_ids=post_ids, accepted_only=True
        )
        filename = datetime.now().strftime("leadflow_%Y-%m-%d_%H%M.xlsx")
        log_event(
            logger,
            "excel_exported",
            scope="current" if post_id else "selected" if post_ids else "all",
            employers_count=len(employers),
            partners_count=len(partners),
        )
        return build_excel_workbook(employers, partners), filename

    async def get_settings(self) -> SettingsSchema:
        ollama_url = self.settings_repo.get("ollama_base_url", settings.OLLAMA_BASE_URL)
        reachable = await self.extraction.is_ollama_reachable(ollama_url)
        return SettingsSchema(
            ai_provider=self.settings_repo.get("ai_provider", settings.AI_PROVIDER),
            ollama_base_url=ollama_url,
            ollama_model=self.settings_repo.get("ollama_model", settings.OLLAMA_MODEL),
            openai_base_url=self.settings_repo.get(
                "openai_base_url", settings.OPENAI_BASE_URL
            ),
            openai_model=self.settings_repo.get("openai_model", settings.OPENAI_MODEL),
            openai_consent_granted=(
                self.settings_repo.get("openai_consent_granted", "false").lower()
                == "true"
            ),
            openai_api_key_configured=bool((settings.OPENAI_API_KEY or "").strip()),
            linkedin_api_configured=False,
            linkedin_api_status=OfficialLinkedInApiProvider.status_label,
            enable_tesseract_ocr=settings.ENABLE_TESSERACT_OCR,
            ollama_reachable=reachable,
        )

    async def update_settings(self, payload: SettingsUpdateRequest) -> SettingsSchema:
        for key, value in payload.model_dump(exclude_unset=True).items():
            if value is not None:
                val_str = (
                    "true"
                    if isinstance(value, bool) and value
                    else "false"
                    if isinstance(value, bool)
                    else str(value).strip()
                )
                self.settings_repo.set(key, val_str)
        self.db.commit()
        return await self.get_settings()
