"""Pydantic database and operation models."""

from backend.models.organization import Organization, OrganizationCreate, OrganizationUpdate
from backend.models.user import User, UserCreate, UserUpdate
from backend.models.lead import LeadCreate, LeadResponse, LeadUpdate
from backend.models.analysis import LeadAnalysis, LeadAnalysisCreate
from backend.models.scoring import LeadScore, LeadScoreCreate
from backend.models.assignment import Assignment, AssignmentCreate
from backend.models.activity import Activity, ActivityCreate
from backend.models.email_draft import EmailDraft, EmailDraftCreate, EmailDraftUpdate
from backend.models.automation import AutomationRule, AutomationRuleCreate, AutomationRuleUpdate
from backend.models.notification import Notification, NotificationCreate, NotificationUpdate

__all__ = [
    "Organization",
    "OrganizationCreate",
    "OrganizationUpdate",
    "User",
    "UserCreate",
    "UserUpdate",
    "LeadCreate",
    "LeadUpdate",
    "LeadResponse",
    "LeadAnalysis",
    "LeadAnalysisCreate",
    "LeadScore",
    "LeadScoreCreate",
    "Assignment",
    "AssignmentCreate",
    "Activity",
    "ActivityCreate",
    "EmailDraft",
    "EmailDraftCreate",
    "EmailDraftUpdate",
    "AutomationRule",
    "AutomationRuleCreate",
    "AutomationRuleUpdate",
    "Notification",
    "NotificationCreate",
    "NotificationUpdate",
]
