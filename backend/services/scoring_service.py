"""Pure deterministic ICP scoring from validated, attributable lead evidence."""

from backend.config.settings import Settings
from backend.models.icp_evidence import EvidenceFact, ICPEvidence
from backend.models.lead import LeadPriority
from backend.models.scoring import (
    CriterionScore,
    EvidenceStatus,
    FitClassification,
    ICPScoreResult,
)


CRITERIA: tuple[tuple[str, int], ...] = (
    ("service_fit", 15),
    ("industry_fit", 20),
    ("active_campaign_count", 15),
    ("website_lead_capture", 10),
    ("decision_maker_involved", 15),
    ("verified_tools", 10),
    ("workflow_automation_gap", 15),
)
DEFAULT_THRESHOLDS = (80, 60, 40)


def _fact_score(
    fact: EvidenceFact,
    points: int,
    matches: bool | None,
) -> CriterionScore:
    if matches is None:
        return CriterionScore(
            points_possible=points,
            points_awarded=0,
            status=EvidenceStatus.UNKNOWN,
            evidence=fact.evidence,
            source_field=fact.source_field,
        )
    return CriterionScore(
        points_possible=points,
        points_awarded=points if matches else 0,
        status=EvidenceStatus.MATCHED if matches else EvidenceStatus.MISMATCHED,
        evidence=fact.evidence,
        source_field=fact.source_field,
    )


def score_icp(
    evidence: ICPEvidence,
    settings: Settings | None = None,
) -> ICPScoreResult:
    """Score only explicit evidence; unknown facts never receive points."""
    excellent, good, moderate = (
        (
            settings.qualification_excellent_threshold,
            settings.qualification_good_threshold,
            settings.qualification_moderate_threshold,
        )
        if settings is not None
        else DEFAULT_THRESHOLDS
    )

    matches = {
        "service_fit": evidence.service_fit.value,
        "industry_fit": evidence.industry_fit.value,
        "active_campaign_count": (
            None
            if evidence.active_campaign_count.value is None
            else evidence.active_campaign_count.value >= 2
        ),
        "website_lead_capture": evidence.website_lead_capture.value,
        "decision_maker_involved": evidence.decision_maker_involved.value,
        "verified_tools": (
            None
            if evidence.verified_tools.value is None
            else bool(evidence.verified_tools.value)
        ),
        "workflow_automation_gap": evidence.workflow_automation_gap.value,
    }
    facts = {
        "service_fit": evidence.service_fit,
        "industry_fit": evidence.industry_fit,
        "active_campaign_count": evidence.active_campaign_count,
        "website_lead_capture": evidence.website_lead_capture,
        "decision_maker_involved": evidence.decision_maker_involved,
        "verified_tools": evidence.verified_tools,
        "workflow_automation_gap": evidence.workflow_automation_gap,
    }
    criteria = {
        name: _fact_score(facts[name], points, matches[name])
        for name, points in CRITERIA
    }

    total_score = sum(item.points_awarded for item in criteria.values())
    is_complete = all(
        item.status is not EvidenceStatus.UNKNOWN for item in criteria.values()
    )
    if not is_complete:
        classification = FitClassification.INSUFFICIENT_DATA
        priority = LeadPriority.UNCLASSIFIED
    elif total_score >= excellent:
        classification = FitClassification.EXCELLENT
        priority = LeadPriority.HIGH
    elif total_score >= good:
        classification = FitClassification.GOOD
        priority = LeadPriority.MEDIUM
    elif total_score >= moderate:
        classification = FitClassification.MODERATE
        priority = LeadPriority.LOW
    else:
        classification = FitClassification.POOR
        priority = LeadPriority.LOW

    return ICPScoreResult(
        total_score=total_score,
        fit_classification=classification,
        priority=priority,
        is_complete=is_complete,
        criteria_breakdown=criteria,
    )
