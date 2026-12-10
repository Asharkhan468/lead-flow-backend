"""Lead CRUD business logic with tenant and role enforcement."""

from math import ceil
from typing import Any
from uuid import UUID

from backend.auth.permissions import require_permission
from backend.database.repositories.lead_repository import (
    LeadRepository,
    SORTABLE_COLUMNS,
)
from backend.models.auth import AuthenticatedUser
from backend.schemas.lead import (
    LeadCreate,
    LeadFilter,
    LeadListResponse,
    LeadResponse,
    LeadUpdate,
    Pagination,
)
from backend.utils.exceptions import (
    DuplicateLeadError,
    AuthorizationError,
    ValidationError,
    ResourceNotFoundError,
)


DUPLICATE_CONFLICT_MESSAGE = "Lead conflicts with an existing record"


class LeadService:
    def __init__(self, repository: LeadRepository) -> None:
        self.repository = repository

    def create(self, current_user: AuthenticatedUser, request: LeadCreate) -> LeadResponse:
        require_permission(current_user.role, "create_leads")
        payload = request.model_dump(mode="json", exclude_unset=True)
        if current_user.role in {"sales_agent", "sales_rep"}:
            if payload.get("assigned_to") is None:
                payload["assigned_to"] = str(current_user.id)
            elif UUID(str(payload["assigned_to"])) != current_user.id:
                raise AuthorizationError(
                    "Sales representatives can only assign leads to themselves"
                )
        if payload.get("assigned_to") is not None:
            self._validate_assignee(current_user.organization_id, UUID(str(payload["assigned_to"])))
        duplicates = self.repository.find_duplicates(
            current_user.organization_id,
            email=str(request.email),
            phone=request.phone,
            website=request.website,
        )
        if duplicates:
            raise DuplicateLeadError(DUPLICATE_CONFLICT_MESSAGE)

        row = self.repository.create(current_user.organization_id, payload)
        lead_id = UUID(str(row["id"]))
        self.repository.record_activity(
            current_user.organization_id,
            lead_id,
            current_user.id,
            "lead_created",
            "Lead created",
            {"source": "lead_management"},
        )
        return LeadResponse.model_validate(row)

    def get(self, current_user: AuthenticatedUser, lead_id: UUID) -> LeadResponse:
        row = self.repository.get_by_id(current_user.organization_id, lead_id)
        if not row:
            raise ResourceNotFoundError("Lead not found")
        self._authorize_read(current_user, row)
        return LeadResponse.model_validate(row)

    def list(self, current_user: AuthenticatedUser, filters: LeadFilter) -> LeadListResponse:
        if current_user.role in {"sales_agent", "sales_rep"}:
            require_permission(current_user.role, "view_assigned_leads")
            assigned_to = current_user.id
        else:
            require_permission(current_user.role, "view_all_leads")
            assigned_to = filters.assigned_to

        if filters.sort_by not in SORTABLE_COLUMNS:
            raise ValidationError("Invalid sort field")
        sort_order = filters.sort_order.lower()
        if sort_order not in {"asc", "desc"}:
            raise ValidationError("Invalid sort order")

        search = filters.search.strip() if filters.search else None
        rows, total = self.repository.list(
            organization_id=current_user.organization_id,
            assigned_to=assigned_to,
            page=filters.page,
            page_size=filters.page_size,
            sort_by=filters.sort_by,
            sort_order=sort_order,
            search=search,
            status=filters.status.value if filters.status else None,
            industry=filters.industry,
            source=filters.source,
            company_name=filters.company_name,
            priority=filters.priority.value if filters.priority else None,
            created_from=filters.created_from.isoformat() if filters.created_from else None,
            created_to=filters.created_to.isoformat() if filters.created_to else None,
        )
        return LeadListResponse(
            success=True,
            data=[LeadResponse.model_validate(row) for row in rows],
            pagination=Pagination(
                page=filters.page,
                page_size=filters.page_size,
                total=total,
                total_pages=ceil(total / filters.page_size) if total else 0,
            ),
        )

    def update(
        self,
        current_user: AuthenticatedUser,
        lead_id: UUID,
        request: LeadUpdate,
    ) -> LeadResponse:
        if current_user.role in {"sales_agent", "sales_rep"}:
            require_permission(current_user.role, "view_assigned_leads")
        else:
            require_permission(current_user.role, "create_leads")

        existing = self.repository.get_by_id(current_user.organization_id, lead_id)
        if not existing:
            raise ResourceNotFoundError("Lead not found")
        self._authorize_read(current_user, existing)

        if current_user.role in {"sales_agent", "sales_rep"} and "assigned_to" in request.model_fields_set:
            raise AuthorizationError("Sales representatives cannot change lead assignments")

        values = request.model_dump(mode="json", exclude_unset=True)
        if not values:
            return LeadResponse.model_validate(existing)
        if values.get("assigned_to") is not None:
            self._validate_assignee(
                current_user.organization_id,
                UUID(str(values["assigned_to"])),
            )

        email = str(values["email"]) if "email" in values else str(existing["email"])
        phone = values.get("phone", existing.get("phone"))
        website = values.get("website", existing.get("website"))
        duplicates = self.repository.find_duplicates(
            current_user.organization_id,
            email=email,
            phone=phone,
            website=website,
        )
        if any(str(row["id"]) != str(lead_id) for row in duplicates):
            raise DuplicateLeadError(DUPLICATE_CONFLICT_MESSAGE)

        row = self.repository.update(current_user.organization_id, lead_id, values)
        if not row:
            raise ResourceNotFoundError("Lead not found")

        changes = {
            key: {"from": existing.get(key), "to": values[key]}
            for key in values
        }
        event_type = "lead_updated"
        description = "Lead updated"
        if "status" in values:
            event_type = "lead_status_changed"
            description = "Lead status changed"
        elif "assigned_to" in values:
            event_type = "lead_assigned"
            description = "Lead assignment changed"
        self.repository.record_activity(
            current_user.organization_id,
            lead_id,
            current_user.id,
            event_type,
            description,
            {"changed_fields": changes},
        )
        return LeadResponse.model_validate(row)

    def _validate_assignee(self, organization_id: UUID, assignee_id: UUID) -> None:
        get_user = getattr(self.repository, "get_user_by_id", None)
        if get_user is None:
            return
        row = get_user(organization_id, assignee_id)
        if not row:
            raise ValidationError("Assigned user is not an active member of the organization")

    def delete(self, current_user: AuthenticatedUser, lead_id: UUID) -> dict[str, bool]:
        require_permission(current_user.role, "delete_leads")
        existing = self.repository.get_by_id(current_user.organization_id, lead_id)
        if not existing:
            raise ResourceNotFoundError("Lead not found")
        if not self.repository.delete(current_user.organization_id, lead_id):
            raise ResourceNotFoundError("Lead not found")
        # The existing activities table cascades when a lead is deleted, so a
        # lead_deleted activity cannot be retained by the existing schema.
        return {"success": True}

    def check_duplicate(
        self,
        current_user: AuthenticatedUser,
        *,
        email: str,
        phone: str | None,
        website: str | None,
    ) -> tuple[bool, list[LeadResponse]]:
        require_permission(current_user.role, "create_leads")
        assigned_to = (
            current_user.id
            if current_user.role in {"sales_agent", "sales_rep"}
            else None
        )
        rows = self.repository.find_visible_duplicates(
            current_user.organization_id,
            email=email,
            phone=phone,
            website=website,
            assigned_to=assigned_to,
        )
        visible_rows = [
            row
            for row in rows
            if str(row.get("organization_id")) == str(current_user.organization_id)
        ]
        if current_user.role in {"sales_agent", "sales_rep"}:
            visible_rows = [
                row
                for row in visible_rows
                if str(row.get("assigned_to")) == str(current_user.id)
            ]
        return bool(visible_rows), [
            LeadResponse.model_validate(row)
            for row in visible_rows
        ]

    def _authorize_read(
        self,
        current_user: AuthenticatedUser,
        row: dict[str, Any],
    ) -> None:
        if current_user.organization_id != UUID(str(row["organization_id"])):
            raise ResourceNotFoundError("Lead not found")
        if current_user.role in {"sales_agent", "sales_rep"}:
            if str(row.get("assigned_to")) != str(current_user.id):
                raise ResourceNotFoundError("Lead not found")
