from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import Response
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.leadflow import (
    AcquirePostRequest,
    AcquiredContentSchema,
    AnalysePostRequest,
    AnalysePostResponse,
    AnalysedPostDetailSchema,
    AnalysedPostSummarySchema,
    BulkDeleteRequest,
    DashboardStatsSchema,
    EmployerSchema,
    EmployerUpdateRequest,
    ParsePostRequest,
    ParsePostResponse,
    PostCreateRequest,
    RecruitmentPartnerSchema,
    RecruitmentPartnerUpdateRequest,
    SettingsSchema,
    SettingsUpdateRequest,
)
from app.services.analysis_service import DuplicatePostError, LeadFlowService

router = APIRouter(prefix="/api")


def get_service(db: Session = Depends(get_db)) -> LeadFlowService:
    return LeadFlowService(db)


@router.get("/health")
async def health_check():
    return {"status": "ok", "service": "LeadFlow API"}


@router.get("/stats", response_model=DashboardStatsSchema)
def get_stats(service: LeadFlowService = Depends(get_service)):
    return service.get_stats()


@router.post("/parse-upload")
async def parse_upload(
    file: UploadFile = File(...),
    service: LeadFlowService = Depends(get_service),
):
    content = await file.read()
    parsed = service.parse_upload(file.filename or "upload.txt", content)
    return {"filename": file.filename, "parsed": parsed}


@router.post("/analyse", response_model=AnalysePostResponse)
async def analyse_post(
    payload: AnalysePostRequest,
    service: LeadFlowService = Depends(get_service),
):
    try:
        return await service.analyse_post(payload)
    except DuplicatePostError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post("/posts/parse", response_model=ParsePostResponse)
def parse_post_deterministic(
    payload: ParsePostRequest,
    service: LeadFlowService = Depends(get_service),
):
    return service.parse_deterministic(payload)


@router.post("/posts/acquire", response_model=AcquiredContentSchema)
async def acquire_post_content(
    request: Request,
    service: LeadFlowService = Depends(get_service),
):
    content_type = (request.headers.get("content-type") or "").lower()
    file_name: Optional[str] = None
    file_bytes: Optional[bytes] = None

    if "multipart/form-data" in content_type:
        form = await request.form()
        raw_fields = {
            "post_url": str(form.get("post_url") or ""),
            "mode": str(form.get("mode") or "file"),
            "post_text": form.get("post_text") or None,
            "comments_text": form.get("comments_text") or None,
            "author_name": form.get("author_name") or None,
            "author_profile_url": form.get("author_profile_url") or None,
            "author_company": form.get("author_company") or None,
            "author_contact_info": form.get("author_contact_info") or None,
            "ocr_reviewed_text": form.get("ocr_reviewed_text") or None,
        }
        uploaded = form.get("file")
        if uploaded is not None and hasattr(uploaded, "read"):
            file_name = getattr(uploaded, "filename", None) or "upload.txt"
            file_bytes = await uploaded.read()
    else:
        raw_fields = await request.json()

    try:
        payload = AcquirePostRequest.model_validate(raw_fields)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=exc.errors(include_context=False),
        ) from exc

    return await service.acquire_post_content(
        payload, file_name=file_name, file_bytes=file_bytes
    )


@router.post(
    "/posts",
    response_model=AnalysedPostDetailSchema,
    status_code=status.HTTP_201_CREATED,
)
def create_post(
    payload: PostCreateRequest,
    service: LeadFlowService = Depends(get_service),
):
    try:
        return service.create_post(payload)
    except DuplicatePostError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.get("/posts", response_model=list[AnalysedPostSummarySchema])
def list_posts(service: LeadFlowService = Depends(get_service)):
    return service.list_posts()


@router.get("/posts/lookup", response_model=Optional[AnalysedPostSummarySchema])
def lookup_post_by_url(
    url: str = Query(...),
    service: LeadFlowService = Depends(get_service),
):
    return service.lookup_post_by_url(url)


@router.get("/posts/{post_id}", response_model=AnalysedPostDetailSchema)
def get_post(post_id: str, service: LeadFlowService = Depends(get_service)):
    post = service.get_post(post_id)
    if not post:
        raise HTTPException(status_code=404, detail="Analysed post not found.")
    return post


@router.delete("/posts/{post_id}")
def delete_post(post_id: str, service: LeadFlowService = Depends(get_service)):
    if not service.delete_post(post_id):
        raise HTTPException(status_code=404, detail="Analysed post not found.")
    return {"deleted": True, "post_id": post_id}


@router.get("/employers", response_model=list[EmployerSchema])
def list_employers(
    post_id: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    service: LeadFlowService = Depends(get_service),
):
    return service.list_employers(
        post_id=post_id, search=search, sort_by=sort_by, sort_dir=sort_dir
    )


@router.patch("/employers/{employer_id}", response_model=EmployerSchema)
def update_employer(
    employer_id: str,
    payload: EmployerUpdateRequest,
    service: LeadFlowService = Depends(get_service),
):
    updated = service.update_employer(employer_id, payload)
    if not updated:
        raise HTTPException(status_code=404, detail="Employer record not found.")
    return updated


@router.delete("/employers/{employer_id}")
def delete_employer(
    employer_id: str, service: LeadFlowService = Depends(get_service)
):
    if not service.delete_employer(employer_id):
        raise HTTPException(status_code=404, detail="Employer record not found.")
    return {"deleted": True, "id": employer_id}


@router.post("/employers/bulk-delete")
def bulk_delete_employers(
    payload: BulkDeleteRequest, service: LeadFlowService = Depends(get_service)
):
    deleted = service.bulk_delete_employers(payload.ids)
    return {"deleted_count": deleted}


@router.get("/partners", response_model=list[RecruitmentPartnerSchema])
def list_partners(
    post_id: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    service: LeadFlowService = Depends(get_service),
):
    return service.list_partners(
        post_id=post_id, search=search, sort_by=sort_by, sort_dir=sort_dir
    )


@router.patch("/partners/{partner_id}", response_model=RecruitmentPartnerSchema)
def update_partner(
    partner_id: str,
    payload: RecruitmentPartnerUpdateRequest,
    service: LeadFlowService = Depends(get_service),
):
    updated = service.update_partner(partner_id, payload)
    if not updated:
        raise HTTPException(status_code=404, detail="Recruitment partner not found.")
    return updated


@router.delete("/partners/{partner_id}")
def delete_partner(
    partner_id: str, service: LeadFlowService = Depends(get_service)
):
    if not service.delete_partner(partner_id):
        raise HTTPException(status_code=404, detail="Recruitment partner not found.")
    return {"deleted": True, "id": partner_id}


@router.post("/partners/bulk-delete")
def bulk_delete_partners(
    payload: BulkDeleteRequest, service: LeadFlowService = Depends(get_service)
):
    deleted = service.bulk_delete_partners(payload.ids)
    return {"deleted_count": deleted}


@router.delete("/records")
def delete_all_records(service: LeadFlowService = Depends(get_service)):
    service.delete_all_records()
    return {"cleared": True}


@router.get("/export/excel")
def export_excel(
    post_id: Optional[str] = Query(default=None),
    post_ids: Optional[str] = Query(default=None),
    service: LeadFlowService = Depends(get_service),
):
    parsed_ids = (
        [pid.strip() for pid in post_ids.split(",") if pid.strip()]
        if post_ids
        else None
    )
    res = service.export_excel(post_id=post_id, post_ids=parsed_ids)
    if res is None:
        raise HTTPException(status_code=404, detail="Analysed post not found.")
    workbook_bytes, filename = res
    return Response(
        content=workbook_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/settings", response_model=SettingsSchema)
async def get_settings(service: LeadFlowService = Depends(get_service)):
    return await service.get_settings()


@router.patch("/settings", response_model=SettingsSchema)
async def update_settings(
    payload: SettingsUpdateRequest, service: LeadFlowService = Depends(get_service)
):
    return await service.update_settings(payload)
