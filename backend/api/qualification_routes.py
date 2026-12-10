"""Organization-scoped ICP scoring and AI qualification endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, status

from backend.auth.dependencies import get_access_token, get_current_user
from backend.config.settings import Settings, get_settings
from backend.database.connection import (
    get_authenticated_supabase_client,
    get_service_role_supabase_client,
)
from backend.database.repositories.lead_repository import LeadRepository
from backend.database.repositories.qualification_repository import (
    QualificationRepository,
)
from backend.models.auth import AuthenticatedUser
from backend.schemas.qualification import (
    QualificationAnalysisResponse,
    QualificationHistoryResponse,
    QualificationScoreResponse,
)
from backend.services.gemini_analysis_service import GeminiAnalysisService
from backend.services.qualification_service import QualificationService


router = APIRouter(prefix="/api/v1/leads", tags=["qualification"])


def get_qualification_service(
    token: str = Depends(get_access_token),
    settings: Settings = Depends(get_settings),
) -> QualificationService:
    client = get_authenticated_supabase_client(settings, token)
    trusted_client = (
        get_service_role_supabase_client(settings)
        if settings.supabase_service_role_key
        else None
    )
    return QualificationService(
        LeadRepository(client, token, trusted_client),
        QualificationRepository(client, trusted_client),
        GeminiAnalysisService(settings),
        settings,
    )


@router.get(
    "/{lead_id}/qualification",
    response_model=QualificationHistoryResponse,
    summary="Get qualification and score history",
)
def get_qualification(
    lead_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: QualificationService = Depends(get_qualification_service),
) -> QualificationHistoryResponse:
    return service.history(current_user, lead_id)


@router.post(
    "/{lead_id}/qualification/score",
    response_model=QualificationScoreResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Recalculate deterministic ICP score",
)
def recalculate_score(
    lead_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: QualificationService = Depends(get_qualification_service),
) -> QualificationScoreResponse:
    return service.score(current_user, lead_id)


@router.post(
    "/{lead_id}/qualification/analyze",
    response_model=QualificationAnalysisResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Analyze lead with Gemini",
)
def analyze_lead(
    lead_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: QualificationService = Depends(get_qualification_service),
) -> QualificationAnalysisResponse:
    return service.analyze(current_user, lead_id)
