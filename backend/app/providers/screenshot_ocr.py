from abc import ABC, abstractmethod
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Optional

from app.core.config import settings
from app.providers.base import (
    AcquireInput,
    AcquiredContent,
    Comment,
    ContentProvider,
    build_access_report,
)
from app.providers.manual_paste import parse_comments_text


class OcrBackend(ABC):
    @abstractmethod
    def extract_text(self, image_bytes: bytes, filename: str) -> str:
        """Extract raw text from image bytes."""


class TesseractOcrBackend(OcrBackend):
    """Tesseract CLI OCR backend gated by ENABLE_TESSERACT_OCR."""

    def extract_text(self, image_bytes: bytes, filename: str) -> str:
        tesseract_bin = shutil.which(settings.TESSERACT_CMD)
        if not tesseract_bin:
            raise RuntimeError(
                "Tesseract OCR binary was not found on PATH. Install tesseract or paste text manually."
            )

        suffix = Path(filename or "screenshot.png").suffix or ".png"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:
            tmp.write(image_bytes)
            tmp.flush()
            proc = subprocess.run(
                [tesseract_bin, tmp.name, "stdout", "--psm", "6"],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    f"Tesseract OCR failed ({proc.returncode}): {proc.stderr.strip()}"
                )
            return proc.stdout.strip()


class ScreenshotOcrProvider(ContentProvider):
    """
    Screenshot -> OCR provider behind ENABLE_TESSERACT_OCR feature flag.
    OCR output ALWAYS requires a user review step (`requires_review=True`)
    before running extraction/analysis.
    """

    mode = "screenshot"

    def __init__(self, backend: Optional[OcrBackend] = None) -> None:
        self.backend = backend or TesseractOcrBackend()

    async def acquire(self, data: AcquireInput) -> AcquiredContent:
        notes: list[str] = []
        post_text = (data.ocr_reviewed_text or data.post_text or "").strip()
        comments: list[Comment] = list(data.comments) if data.comments else []
        if not comments and (data.comments_text or "").strip():
            comments = parse_comments_text(data.comments_text or "")

        if not post_text and data.file_bytes is not None:
            if not settings.ENABLE_TESSERACT_OCR:
                notes.append(
                    "Screenshot OCR (Tesseract) is disabled by feature flag (ENABLE_TESSERACT_OCR=false). Enable it in .env or paste the text directly to review."
                )
            else:
                try:
                    post_text = self.backend.extract_text(
                        data.file_bytes, data.file_name or "screenshot.png"
                    )
                    if post_text:
                        notes.append(
                            "OCR text extracted from screenshot. Please review and verify it before running extraction."
                        )
                except RuntimeError as exc:
                    notes.append(str(exc))

        elif post_text:
            notes.append(
                "Screenshot text ready for user review before extraction."
            )

        author_contact = (data.author_contact_info or "").strip() or None
        access = build_access_report(
            post_text=post_text,
            comments=comments,
            author_contact_info=author_contact,
            mode=self.mode,
            extra_notes=notes,
            requires_review=True,
        )
        return AcquiredContent(
            post_url=data.post_url,
            post_text=post_text,
            author_name=(data.author_name or "").strip() or None,
            author_profile_url=(data.author_profile_url or "").strip() or None,
            author_company=(data.author_company or "").strip() or None,
            author_contact_info=author_contact,
            comments=comments,
            access=access,
        )
