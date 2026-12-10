"""Versioned lead-management API routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from pydantic import EmailStr

from backend.auth.dependencies import get_access_token, get_current_user
from backend.config.settings import Settings, get_settings
from backend.database.connection import (
    get_authenticated_supabase_client,
    get_service_role_supabase_client,
)
from backend.database.repositories.lead_repository import LeadRepository
from backend.models.auth import AuthenticatedUser
from backend.schemas.lead import (
    LeadCreate,
    LeadDuplicateCheckResponse,
    LeadFilter,
    LeadListResponse,
    LeadResponse,
    LeadUpdate,
)
from backend.services.lead_service import LeadService


router = APIRouter(prefix="/api/v1/leads", tags=["leads"])


def get_lead_service(
    token: str = Depends(get_access_token),
    settings: Settings = Depends(get_settings),
) -> LeadService:
    client = get_authenticated_supabase_client(settings, token)
    trusted_client = (
        get_service_role_supabase_client(settings)
        if settings.supabase_service_role_key
        else None
    )
    return LeadService(LeadRepository(client, token, trusted_client))


@router.post(
    "",
    response_model=LeadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create lead",
)
def create_lead(
    request: LeadCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: LeadService = Depends(get_lead_service),
) -> LeadResponse:
    return service.create(current_user, request)


@router.get(
    "/check-duplicate",
    response_model=LeadDuplicateCheckResponse,
    summary="Check duplicate lead",
)
def check_duplicate(
    email: EmailStr = Query(...),
    phone: str | None = Query(default=None),
    website: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: LeadService = Depends(get_lead_service),
) -> LeadDuplicateCheckResponse:
    is_duplicate, matches = service.check_duplicate(
        current_user,
        email=email,
        phone=phone,
        website=website,
    )
    return LeadDuplicateCheckResponse(is_duplicate=is_duplicate, matches=matches)


@router.get(
    "",
    response_model=LeadListResponse,
    summary="List organization leads",
)
def list_leads(
    filters: LeadFilter = Depends(),
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: LeadService = Depends(get_lead_service),
) -> LeadListResponse:
    return service.list(current_user, filters)


@router.get(
    "/{lead_id}",
    response_model=LeadResponse,
    summary="Get lead",
)
def get_lead(
    lead_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: LeadService = Depends(get_lead_service),
) -> LeadResponse:
    return service.get(current_user, lead_id)


@router.patch(
    "/{lead_id}",
    response_model=LeadResponse,
    summary="Update lead",
)
def update_lead(
    lead_id: UUID,
    request: LeadUpdate,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: LeadService = Depends(get_lead_service),
) -> LeadResponse:
    return service.update(current_user, lead_id, request)


@router.delete(
    "/{lead_id}",
    summary="Delete lead",
)
def delete_lead(
    lead_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: LeadService = Depends(get_lead_service),
) -> dict[str, bool]:
    return service.delete(current_user, lead_id)
