from datetime import datetime, timezone
import uuid

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.db.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class AnalysedPost(Base):
    __tablename__ = "analysed_posts"
    __table_args__ = (
        CheckConstraint(
            "content_mode IN ('paste', 'file', 'screenshot', 'api')",
            name="ck_analysed_posts_content_mode",
        ),
        CheckConstraint(
            "status IN ('pending', 'completed', 'partial', 'failed')",
            name="ck_analysed_posts_status",
        ),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    url = Column(String(1024), unique=True, nullable=False, index=True)
    author_name = Column(String(255), nullable=False, default="Can't Find")
    author_profile_url = Column(String(1024), nullable=False, default="Can't Find")
    post_content = Column(Text, nullable=False, default="")
    content_mode = Column(String(32), nullable=False, default="paste")
    comments_count = Column(Integer, nullable=False, default=0)
    analysed_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    status = Column(String(32), nullable=False, default="completed")
    access_note = Column(Text, nullable=True)

    employers = relationship(
        "Employer",
        back_populates="post",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    recruitment_partners = relationship(
        "RecruitmentPartner",
        back_populates="post",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    contacts = relationship(
        "ExtractedContact",
        back_populates="post",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    sources = relationship(
        "ExtractionSource",
        back_populates="post",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Employer(Base):
    __tablename__ = "employers"
    __table_args__ = (
        CheckConstraint("remark = 'EMPLOYERS'", name="ck_employers_remark"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    post_id = Column(
        String(36),
        ForeignKey("analysed_posts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = Column(String(255), nullable=False, default="Can't Find")
    email = Column(String(255), nullable=False, default="Can't Find")
    contact_number = Column(String(128), nullable=False, default="Can't Find")
    company_name = Column(String(255), nullable=False, default="Can't Find")
    linkedin_profile_url = Column(String(1024), nullable=False, default="Can't Find")
    post_url = Column(String(1024), nullable=False)
    remark = Column(String(64), nullable=False, default="EMPLOYERS")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    post = relationship("AnalysedPost", back_populates="employers")


class RecruitmentPartner(Base):
    __tablename__ = "recruitment_partners"
    __table_args__ = (
        CheckConstraint(
            "remark = 'RECRUITMENT PARTNERS'",
            name="ck_recruitment_partners_remark",
        ),
        CheckConstraint(
            "review_state IN ('accepted', 'needs_review', 'rejected')",
            name="ck_recruitment_partners_review_state",
        ),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    post_id = Column(
        String(36),
        ForeignKey("analysed_posts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = Column(String(255), nullable=False, default="Can't Find")
    email = Column(String(255), nullable=False, default="Can't Find")
    contact_number = Column(String(128), nullable=False, default="Can't Find")
    company_name = Column(String(255), nullable=False, default="Can't Find")
    linkedin_profile_url = Column(String(1024), nullable=False, default="Can't Find")
    post_url = Column(String(1024), nullable=False)
    remark = Column(String(64), nullable=False, default="RECRUITMENT PARTNERS")
    confidence = Column(Float, nullable=False, default=1.0)
    signals_json = Column(Text, nullable=False, default="[]")
    review_state = Column(String(32), nullable=False, default="accepted")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    post = relationship("AnalysedPost", back_populates="recruitment_partners")


class ExtractedContact(Base):
    __tablename__ = "extracted_contacts"
    __table_args__ = (
        CheckConstraint(
            "owner_type IN ('employer', 'recruitment_partner')",
            name="ck_extracted_contacts_owner_type",
        ),
        CheckConstraint(
            "kind IN ('email', 'phone', 'url', 'company')",
            name="ck_extracted_contacts_kind",
        ),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    post_id = Column(
        String(36),
        ForeignKey("analysed_posts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_type = Column(String(32), nullable=False)
    owner_id = Column(String(36), nullable=False, index=True)
    kind = Column(String(32), nullable=False)
    value = Column(String(1024), nullable=False)
    original_text = Column(Text, nullable=False, default="")

    post = relationship("AnalysedPost", back_populates="contacts")


class ExtractionSource(Base):
    __tablename__ = "extraction_sources"
    __table_args__ = (
        CheckConstraint(
            "owner_type IN ('employer', 'recruitment_partner')",
            name="ck_extraction_sources_owner_type",
        ),
        CheckConstraint(
            "source_type IN ('post', 'comment', 'author_profile', 'user_provided')",
            name="ck_extraction_sources_source_type",
        ),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    post_id = Column(
        String(36),
        ForeignKey("analysed_posts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_type = Column(String(32), nullable=False)
    owner_id = Column(String(36), nullable=False, index=True)
    field = Column(String(64), nullable=False)
    source_type = Column(String(32), nullable=False)
    comment_index = Column(Integer, nullable=True)
    snippet = Column(Text, nullable=False, default="")
    full_text = Column(Text, nullable=False, default="")
    start_offset = Column(Integer, nullable=True)
    end_offset = Column(Integer, nullable=True)

    post = relationship("AnalysedPost", back_populates="sources")


class AppSetting(Base):
    __tablename__ = "app_settings"

    key = Column(String(128), primary_key=True)
    value = Column(Text, nullable=False, default="")
    updated_at = Column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
