"""Lead API schema validation tests."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend.schemas.lead import LeadCreate, LeadFilter, LeadUpdate


def test_valid_lead_create() -> None:
    lead = LeadCreate(full_name="  Jane Doe  ", email="jane@example.com")
    assert lead.full_name == "Jane Doe"


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"full_name": "", "email": "jane@example.com"}, "full_name"),
        ({"full_name": "Jane", "email": "not-an-email"}, "email"),
        ({"full_name": "Jane", "email": "jane@example.com", "website": "example.com"}, "website"),
        ({"full_name": "Jane", "email": "jane@example.com", "employee_count": -1}, "employee_count"),
        ({"full_name": "Jane", "email": "jane@example.com", "status": "closed"}, "status"),
    ],
)
def test_invalid_lead_create(values: dict, message: str) -> None:
    with pytest.raises(ValidationError):
        LeadCreate(**values)


def test_lead_update_rejects_protected_fields() -> None:
    with pytest.raises(ValidationError):
        LeadUpdate(organization_id=uuid4())
    with pytest.raises(ValidationError):
        LeadUpdate(id=uuid4())


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("lead_score", 95),
        ("priority", "high"),
        ("qualification_status", "qualified"),
        ("icp_evidence", {"service_fit": {"value": True, "evidence": "verified"}}),
    ],
)
def test_lead_create_rejects_system_controlled_fields(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        LeadCreate(
            full_name="Jane Doe",
            email="jane@example.com",
            **{field: value},
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("lead_score", 95),
        ("priority", "high"),
        ("qualification_status", "qualified"),
        ("icp_evidence", {"service_fit": {"value": True, "evidence": "verified"}}),
    ],
)
def test_lead_update_rejects_system_controlled_fields(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        LeadUpdate(**{field: value})


def test_filter_date_range_is_validated() -> None:
    with pytest.raises(ValidationError):
        LeadFilter(created_from="2026-12-01", created_to="2026-01-01")


def test_filter_page_size_is_limited() -> None:
    with pytest.raises(ValidationError):
        LeadFilter(page_size=101)
