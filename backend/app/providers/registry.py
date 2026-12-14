from typing import Literal, Optional

from app.providers.base import (
    AcquireInput,
    AcquiredContent,
    Comment,
    ContentAccessResult,
    ContentProvider,
    RawSourceRecord,
)
from app.providers.file_import import FileImportProvider
from app.providers.manual_paste import ManualPasteProvider
from app.providers.official_api import OfficialLinkedInApiProvider
from app.providers.screenshot_ocr import ScreenshotOcrProvider
from app.schemas.leadflow import AnalysePostRequest


class ContentProviderRegistry:
    """Selects a ContentProvider strictly by mode, decoupled from extraction."""

    def __init__(
        self,
        *,
        manual_paste: Optional[ManualPasteProvider] = None,
        file_import: Optional[FileImportProvider] = None,
        screenshot_ocr: Optional[ScreenshotOcrProvider] = None,
        official_api: Optional[OfficialLinkedInApiProvider] = None,
    ) -> None:
        self._providers: dict[str, ContentProvider] = {
            "paste": manual_paste or ManualPasteProvider(),
            "file": file_import or FileImportProvider(),
            "screenshot": screenshot_ocr or ScreenshotOcrProvider(),
            "api": official_api or OfficialLinkedInApiProvider(),
        }

    def get_provider(
        self, mode: Literal["paste", "file", "screenshot", "api"]
    ) -> ContentProvider:
        if mode not in self._providers:
            raise ValueError(f"Unsupported content access mode: {mode}")
        return self._providers[mode]

    async def acquire_content(self, data: AcquireInput) -> AcquiredContent:
        provider = self.get_provider(data.mode)
        return await provider.acquire(data)

    async def acquire(self, request: AnalysePostRequest) -> ContentAccessResult:
        """Adapter converting AcquireInput/AcquiredContent for analysis pipeline."""
        mode_map: dict[str, Literal["paste", "file", "screenshot", "api"]] = {
            "auto": "paste",
            "user_provided": "paste",
            "file_import": "file",
            "ocr": "screenshot",
            "official_api": "api",
        }
        mode = mode_map.get(request.data_source_mode, "paste")

        structured_comments = [
            Comment(
                index=idx,
                author_name=c.author_name,
                author_profile_url=c.author_profile_url,
                headline=c.author_headline,
                company_name=c.company_name,
                email=c.email,
                contact_number=c.contact_number,
                text=c.text,
            )
            for idx, c in enumerate(request.comments or [], start=1)
            if c.text and c.text.strip()
        ]

        acquire_input = AcquireInput(
            post_url=request.post_url,
            mode=mode,
            post_text=request.post_content,
            comments_text=request.comments_text,
            comments=structured_comments,
            author_name=request.author_name,
            author_profile_url=request.author_profile_url,
            author_company=request.author_company,
            author_contact_info=request.author_contact_info,
        )
        acquired = await self.acquire_content(acquire_input)

        sources: list[RawSourceRecord] = []
        if acquired.access.post == "ok":
            sources.append(
                RawSourceRecord(
                    source_ref="post",
                    source_label="Post text",
                    raw_excerpt=acquired.post_text,
                )
            )
        if acquired.author_contact_info:
            sources.append(
                RawSourceRecord(
                    source_ref="author_profile",
                    source_label="Author profile contact information",
                    raw_excerpt=acquired.author_contact_info,
                )
            )
        for c in acquired.comments:
            excerpt = "\n".join(
                p for p in [c.author_name, c.headline, c.text] if p
            )
            sources.append(
                RawSourceRecord(
                    source_ref=f"comment:{c.index}",
                    source_label=f"Comment #{c.index}",
                    raw_excerpt=excerpt,
                )
            )

        return ContentAccessResult(
            post_url=acquired.post_url,
            post_accessible=acquired.access.post == "ok",
            comments_accessible=acquired.access.comments.startswith("ok("),
            data_source=mode,
            post_content=acquired.post_text,
            author_name=acquired.author_name,
            author_profile_url=acquired.author_profile_url,
            author_company=acquired.author_company,
            author_contact_info=acquired.author_contact_info,
            comments=acquired.comments,
            sources=sources,
            error_message=(
                acquired.access.notes[0]
                if acquired.access.post == "missing" and acquired.access.notes
                else None
            ),
            comments_notice=(
                acquired.access.notes[0]
                if acquired.access.post == "ok"
                and acquired.access.comments == "missing"
                and acquired.access.notes
                else None
            ),
        )
