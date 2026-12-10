"""AI follow-up and human approval API routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from backend.auth.dependencies import get_access_token, get_current_user
from backend.config.settings import Settings, get_settings
from backend.database.connection import (
    get_authenticated_supabase_client,
    get_service_role_supabase_client,
)
from backend.database.repositories.follow_up_repository import FollowUpRepository
from backend.database.repositories.lead_repository import LeadRepository
from backend.models.auth import AuthenticatedUser
from backend.models.email_draft import EmailDraft
from backend.schemas.follow_up import (
    FollowUpApproveRequest,
    FollowUpEditRequest,
    FollowUpGenerateRequest,
    FollowUpGenerateResponse,
    FollowUpListResponse,
    FollowUpRejectRequest,
    FollowUpScheduleRequest,
    FollowUpSendRequest,
    FollowUpSendResponse,
    FollowUpStatsResponse,
)
from backend.services.follow_up_service import FollowUpService
from backend.services.gemini_analysis_service import GeminiAnalysisService


router = APIRouter(prefix="/api/v1/leads", tags=["follow-up"])


def get_follow_up_service(
    token: str = Depends(get_access_token),
    settings: Settings = Depends(get_settings),
) -> FollowUpService:
    client = get_authenticated_supabase_client(settings, token)
    trusted_client = (
        get_service_role_supabase_client(settings)
        if settings.supabase_service_role_key
        else None
    )
    return FollowUpService(
        LeadRepository(client, token, trusted_client),
        FollowUpRepository(client, trusted_client),
        GeminiAnalysisService(settings),
        settings,
    )


@router.post(
    "/{lead_id}/follow-ups/generate",
    response_model=FollowUpGenerateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate AI email follow-up draft",
)
def generate_follow_up_draft(
    lead_id: UUID,
    request: FollowUpGenerateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: FollowUpService = Depends(get_follow_up_service),
) -> FollowUpGenerateResponse:
    return service.generate_draft(current_user, lead_id, request)


@router.get(
    "/{lead_id}/follow-ups",
    response_model=FollowUpListResponse,
    summary="List follow-up drafts for a lead",
)
def list_lead_follow_ups(
    lead_id: UUID,
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: FollowUpService = Depends(get_follow_up_service),
) -> FollowUpListResponse:
    return service.list_drafts(
        current_user,
        lead_id=lead_id,
        status=status,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/follow-ups/stats",
    response_model=FollowUpStatsResponse,
    summary="Get follow-up draft statistics",
)
def get_follow_up_stats(
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: FollowUpService = Depends(get_follow_up_service),
) -> FollowUpStatsResponse:
    return service.get_stats(current_user)


@router.get(
    "/follow-ups/{draft_id}",
    response_model=EmailDraft,
    summary="Get a follow-up draft",
)
def get_follow_up_draft(
    draft_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: FollowUpService = Depends(get_follow_up_service),
) -> EmailDraft:
    return service.get_draft(current_user, draft_id)


@router.patch(
    "/follow-ups/{draft_id}",
    response_model=EmailDraft,
    summary="Edit a follow-up draft",
)
def edit_follow_up_draft(
    draft_id: UUID,
    request: FollowUpEditRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: FollowUpService = Depends(get_follow_up_service),
) -> EmailDraft:
    return service.edit_draft(current_user, draft_id, request)


@router.post(
    "/follow-ups/{draft_id}/approve",
    response_model=EmailDraft,
    summary="Approve a follow-up draft",
)
def approve_follow_up_draft(
    draft_id: UUID,
    _request: FollowUpApproveRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: FollowUpService = Depends(get_follow_up_service),
) -> EmailDraft:
    return service.approve_draft(current_user, draft_id, _request)


@router.post(
    "/follow-ups/{draft_id}/reject",
    response_model=EmailDraft,
    summary="Reject a follow-up draft",
)
def reject_follow_up_draft(
    draft_id: UUID,
    request: FollowUpRejectRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: FollowUpService = Depends(get_follow_up_service),
) -> EmailDraft:
    return service.reject_draft(current_user, draft_id, request)


@router.post(
    "/follow-ups/{draft_id}/send",
    response_model=FollowUpSendResponse,
    summary="Send or simulate sending a follow-up draft",
)
def send_follow_up_draft(
    draft_id: UUID,
    request: FollowUpSendRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: FollowUpService = Depends(get_follow_up_service),
) -> FollowUpSendResponse:
    return service.send_draft(current_user, draft_id, request)


@router.patch(
    "/follow-ups/{draft_id}/schedule",
    response_model=EmailDraft,
    summary="Update next follow-up date",
)
def schedule_follow_up(
    draft_id: UUID,
    request: FollowUpScheduleRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: FollowUpService = Depends(get_follow_up_service),
) -> EmailDraft:
    return service.update_schedule(current_user, draft_id, request)


