"""Seller applications and review, business profiles, documents and members."""

import uuid
from datetime import UTC, datetime
from pathlib import PurePath

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import supabase
from app.core.config import settings
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.modules.account.models import RoleName, User
from app.modules.account.repository import UserRepository, UserRoleRepository
from app.modules.business.dependencies import ANY_ROLE, MANAGE_ROLES, require_business_role
from app.modules.business.models import (
    ApplicationStatus,
    Business,
    BusinessDocument,
    BusinessMember,
    BusinessStatus,
    DocumentType,
    MemberRole,
    SellerApplication,
)
from app.modules.business.repository import (
    BusinessDocumentRepository,
    BusinessMemberRepository,
    BusinessRepository,
    SellerApplicationRepository,
)
from app.modules.business.schemas import (
    BusinessUpdate,
    DocumentReview,
    MemberCreate,
    MemberUpdate,
    SellerApplicationCreate,
    SellerApplicationReview,
)

_OPEN_APPLICATION = (ApplicationStatus.PENDING, ApplicationStatus.UNDER_REVIEW)
_ALLOWED_CONTENT_TYPES = {"application/pdf", "image/jpeg", "image/png", "image/webp"}


class BusinessService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.businesses = BusinessRepository(session)
        self.applications = SellerApplicationRepository(session)
        self.documents = BusinessDocumentRepository(session)
        self.members = BusinessMemberRepository(session)

    # ---- Seller applications ----------------------------------------------------
    async def apply(self, user: User, data: SellerApplicationCreate) -> SellerApplication:
        for status in _OPEN_APPLICATION:
            if await self.applications.get_by(applicant_id=user.id, status=status):
                raise ConflictError("You already have an application in progress")
        business = await self.businesses.create(owner_id=user.id, **data.business.model_dump())
        await self.members.create(business_id=business.id, user_id=user.id, role=MemberRole.OWNER)
        application = await self.applications.create(applicant_id=user.id, business_id=business.id, message=data.message)
        await self.session.commit()
        return application

    async def review_application(
        self, application_id: uuid.UUID, review: SellerApplicationReview, reviewer: User
    ) -> SellerApplication:
        application = await self.applications.get_or_404(application_id)
        if application.status not in _OPEN_APPLICATION:
            raise BadRequestError("This application has already been decided")
        if review.status == ApplicationStatus.PENDING:
            raise BadRequestError("Choose under_review, approved or rejected")

        now = datetime.now(UTC)
        business = await self.businesses.get_or_404(application.business_id)
        if review.status == ApplicationStatus.APPROVED:
            business.status = BusinessStatus.ACTIVE
            business.verified_at = now
            roles = UserRoleRepository(self.session)
            if await roles.get_by(user_id=application.applicant_id, role=RoleName.SELLER) is None:
                await roles.create(user_id=application.applicant_id, role=RoleName.SELLER, granted_by=reviewer.id)
        elif review.status == ApplicationStatus.REJECTED:
            business.status = BusinessStatus.REJECTED
            business.status_reason = review.note

        application = await self.applications.update(
            application,
            {"status": review.status, "reviewed_by": reviewer.id, "reviewed_at": now, "review_note": review.note},
        )
        await self.session.commit()
        return application

    # ---- Business profile ------------------------------------------------------------
    async def get_public(self, business_id: uuid.UUID) -> Business:
        business = await self.businesses.get(business_id)
        if business is None or business.status != BusinessStatus.ACTIVE:
            raise NotFoundError("Business not found")
        return business

    async def get_for_member(self, business_id: uuid.UUID, user: User) -> Business:
        return await require_business_role(self.session, business_id, user, ANY_ROLE)

    async def update(self, business_id: uuid.UUID, data: BusinessUpdate, user: User) -> Business:
        business = await require_business_role(self.session, business_id, user, MANAGE_ROLES)
        business = await self.businesses.update(business, data.model_dump(exclude_unset=True))
        await self.session.commit()
        return business

    # ---- Documents ----------------------------------------------------------------------
    async def upload_document(
        self, business_id: uuid.UUID, doc_type: DocumentType, file: UploadFile, user: User
    ) -> BusinessDocument:
        await require_business_role(self.session, business_id, user, MANAGE_ROLES)
        if file.content_type not in _ALLOWED_CONTENT_TYPES:
            raise BadRequestError("Upload a PDF, JPEG, PNG or WEBP file")
        content = await file.read(settings.MAX_UPLOAD_BYTES + 1)
        if len(content) > settings.MAX_UPLOAD_BYTES:
            raise BadRequestError(f"File is larger than {settings.MAX_UPLOAD_BYTES // (1024 * 1024)} MB")

        file_name = PurePath(file.filename or "document").name
        storage_path = f"{business_id}/{uuid.uuid4()}{PurePath(file_name).suffix.lower()}"
        await supabase.storage_upload(storage_path, content, file.content_type)
        document = await self.documents.create(
            business_id=business_id,
            uploaded_by=user.id,
            doc_type=doc_type,
            file_name=file_name,
            storage_path=storage_path,
            content_type=file.content_type,
            size_bytes=len(content),
        )
        await self.session.commit()
        return document

    async def list_documents(self, business_id: uuid.UUID, user: User) -> list[BusinessDocument]:
        await require_business_role(self.session, business_id, user, ANY_ROLE)
        return list(await self.documents.list(business_id=business_id, limit=200))

    async def document_url(self, business_id: uuid.UUID, document_id: uuid.UUID, user: User) -> str:
        await require_business_role(self.session, business_id, user, ANY_ROLE)
        document = await self.documents.get(document_id)
        if document is None or document.business_id != business_id:
            raise NotFoundError("Document not found")
        return await supabase.storage_signed_url(document.storage_path)

    async def review_document(self, document_id: uuid.UUID, review: DocumentReview, reviewer: User) -> BusinessDocument:
        document = await self.documents.get_or_404(document_id)
        document = await self.documents.update(
            document,
            {
                "status": review.status,
                "review_note": review.note,
                "reviewed_by": reviewer.id,
                "reviewed_at": datetime.now(UTC),
            },
        )
        await self.session.commit()
        return document

    # ---- Members and their roles -----------------------------------------------------------
    async def list_members(self, business_id: uuid.UUID, user: User) -> list[BusinessMember]:
        await require_business_role(self.session, business_id, user, ANY_ROLE)
        return list(await self.members.list(business_id=business_id, limit=200))

    async def add_member(self, business_id: uuid.UUID, data: MemberCreate, user: User) -> BusinessMember:
        await require_business_role(self.session, business_id, user, MANAGE_ROLES)
        await self._check_can_assign(business_id, data.role, user)
        if await UserRepository(self.session).get(data.user_id) is None:
            raise NotFoundError("User not found")
        if await self.members.get_by(business_id=business_id, user_id=data.user_id):
            raise ConflictError("User is already a member of this business")
        member = await self.members.create(business_id=business_id, user_id=data.user_id, role=data.role, invited_by=user.id)
        await self.session.commit()
        return member

    async def update_member(self, business_id: uuid.UUID, member_id: uuid.UUID, data: MemberUpdate, user: User) -> BusinessMember:
        await require_business_role(self.session, business_id, user, MANAGE_ROLES)
        member = await self._get_member(business_id, member_id)
        if member.role == MemberRole.OWNER:
            raise BadRequestError("The owner's role cannot be changed")
        await self._check_can_assign(business_id, data.role, user)
        member = await self.members.update(member, {"role": data.role})
        await self.session.commit()
        return member

    async def remove_member(self, business_id: uuid.UUID, member_id: uuid.UUID, user: User) -> None:
        await require_business_role(self.session, business_id, user, MANAGE_ROLES)
        member = await self._get_member(business_id, member_id)
        if member.role == MemberRole.OWNER:
            raise BadRequestError("The owner cannot be removed")
        if member.role == MemberRole.MANAGER:
            await self._check_can_assign(business_id, MemberRole.MANAGER, user)
        await self.members.delete(member)
        await self.session.commit()

    async def _get_member(self, business_id: uuid.UUID, member_id: uuid.UUID) -> BusinessMember:
        member = await self.members.get(member_id)
        if member is None or member.business_id != business_id:
            raise NotFoundError("Member not found")
        return member

    async def _check_can_assign(self, business_id: uuid.UUID, role: MemberRole, user: User) -> None:
        """Only the owner (or an admin) can hand out or take away manager and owner roles."""
        if role == MemberRole.STAFF:
            return
        if role == MemberRole.OWNER:
            raise BadRequestError("A business has exactly one owner")
        await require_business_role(self.session, business_id, user, (MemberRole.OWNER,))
