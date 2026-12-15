import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile, status

from app.common.dependencies import DbSession, PaginationDep
from app.common.schemas import Page
from app.modules.account.dependencies import CurrentUser, ModeratorUser
from app.modules.business.models import ApplicationStatus, DocumentType
from app.modules.business.schemas import (
    BusinessPublicRead,
    BusinessRead,
    BusinessUpdate,
    DocumentRead,
    DocumentReview,
    DocumentUrl,
    MemberCreate,
    MemberRead,
    MemberUpdate,
    SellerApplicationCreate,
    SellerApplicationRead,
    SellerApplicationReview,
)
from app.modules.business.services import BusinessService

router = APIRouter()


# ---- Seller applications ----------------------------------------------------------
@router.post("/applications", response_model=SellerApplicationRead, status_code=status.HTTP_201_CREATED)
async def apply_to_sell(data: SellerApplicationCreate, user: CurrentUser, db: DbSession) -> SellerApplicationRead:
    return SellerApplicationRead.model_validate(await BusinessService(db).apply(user, data))


@router.get("/applications/mine", response_model=list[SellerApplicationRead])
async def my_applications(user: CurrentUser, db: DbSession) -> list[SellerApplicationRead]:
    items = await BusinessService(db).applications.list(applicant_id=user.id)
    return [SellerApplicationRead.model_validate(i) for i in items]


@router.get("/applications", response_model=Page[SellerApplicationRead])
async def list_applications(
    _: ModeratorUser, db: DbSession, page: PaginationDep, status_filter: ApplicationStatus | None = None
) -> Page[SellerApplicationRead]:
    repo = BusinessService(db).applications
    items = await repo.list(offset=page.offset, limit=page.limit, status=status_filter)
    total = await repo.count(status=status_filter)
    return Page(items=[SellerApplicationRead.model_validate(i) for i in items], total=total, **page.model_dump())


@router.post("/applications/{application_id}/review", response_model=SellerApplicationRead)
async def review_application(
    application_id: uuid.UUID, review: SellerApplicationReview, reviewer: ModeratorUser, db: DbSession
) -> SellerApplicationRead:
    return SellerApplicationRead.model_validate(await BusinessService(db).review_application(application_id, review, reviewer))


# ---- Businesses -------------------------------------------------------------------------
@router.get("/mine", response_model=list[BusinessRead])
async def my_businesses(user: CurrentUser, db: DbSession) -> list[BusinessRead]:
    items = await BusinessService(db).businesses.list_for_member(user.id)
    return [BusinessRead.model_validate(i) for i in items]


@router.get("/{business_id}/profile", response_model=BusinessPublicRead)
async def public_profile(business_id: uuid.UUID, db: DbSession) -> BusinessPublicRead:
    return BusinessPublicRead.model_validate(await BusinessService(db).get_public(business_id))


@router.get("/{business_id}", response_model=BusinessRead)
async def get_business(business_id: uuid.UUID, user: CurrentUser, db: DbSession) -> BusinessRead:
    return BusinessRead.model_validate(await BusinessService(db).get_for_member(business_id, user))


@router.patch("/{business_id}", response_model=BusinessRead)
async def update_business(business_id: uuid.UUID, data: BusinessUpdate, user: CurrentUser, db: DbSession) -> BusinessRead:
    return BusinessRead.model_validate(await BusinessService(db).update(business_id, data, user))


# ---- Documents -------------------------------------------------------------------------------
@router.post("/{business_id}/documents", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_document(
    business_id: uuid.UUID,
    doc_type: Annotated[DocumentType, Form()],
    file: Annotated[UploadFile, File()],
    user: CurrentUser,
    db: DbSession,
) -> DocumentRead:
    return DocumentRead.model_validate(await BusinessService(db).upload_document(business_id, doc_type, file, user))


@router.get("/{business_id}/documents", response_model=list[DocumentRead])
async def list_documents(business_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[DocumentRead]:
    return [DocumentRead.model_validate(d) for d in await BusinessService(db).list_documents(business_id, user)]


@router.get("/{business_id}/documents/{document_id}/url", response_model=DocumentUrl)
async def document_url(business_id: uuid.UUID, document_id: uuid.UUID, user: CurrentUser, db: DbSession) -> DocumentUrl:
    url = await BusinessService(db).document_url(business_id, document_id, user)
    return DocumentUrl(url=url, expires_in=300)


@router.post("/documents/{document_id}/review", response_model=DocumentRead)
async def review_document(document_id: uuid.UUID, review: DocumentReview, reviewer: ModeratorUser, db: DbSession) -> DocumentRead:
    return DocumentRead.model_validate(await BusinessService(db).review_document(document_id, review, reviewer))


# ---- Members ------------------------------------------------------------------------------------
@router.get("/{business_id}/members", response_model=list[MemberRead])
async def list_members(business_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[MemberRead]:
    return [MemberRead.model_validate(m) for m in await BusinessService(db).list_members(business_id, user)]


@router.post("/{business_id}/members", response_model=MemberRead, status_code=status.HTTP_201_CREATED)
async def add_member(business_id: uuid.UUID, data: MemberCreate, user: CurrentUser, db: DbSession) -> MemberRead:
    return MemberRead.model_validate(await BusinessService(db).add_member(business_id, data, user))


@router.patch("/{business_id}/members/{member_id}", response_model=MemberRead)
async def update_member(
    business_id: uuid.UUID, member_id: uuid.UUID, data: MemberUpdate, user: CurrentUser, db: DbSession
) -> MemberRead:
    return MemberRead.model_validate(await BusinessService(db).update_member(business_id, member_id, data, user))


@router.delete("/{business_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(business_id: uuid.UUID, member_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    await BusinessService(db).remove_member(business_id, member_id, user)
