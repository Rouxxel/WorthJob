"""
ORM tables (PRD §15.4, plan §4.1). Importing this package registers every
table on ``Base.metadata`` (used by Alembic autogenerate).
"""

from src.resources.db.orm.analytics_orm import AnalyticsEventOrm
from src.resources.db.orm.investigation_orm import (
    AlignmentAssessmentOrm,
    EvidenceOrm,
    FitAssessmentOrm,
    InvestigationFeedbackOrm,
    InvestigationJobOrm,
    InvestigationOrm,
    JobOrm,
    RiskReportOrm,
)
from src.resources.db.orm.user_orm import (
    ApiKeyOrm,
    CandidateProfileOrm,
    CvDocumentOrm,
    OAuthClientOrm,
    OAuthCodeOrm,
    OAuthTokenOrm,
    UserOrm,
    UserPreferencesOrm,
    UserProfileOrm,
)

__all__ = [
    "AlignmentAssessmentOrm",
    "ApiKeyOrm",
    "AnalyticsEventOrm",
    "CandidateProfileOrm",
    "CvDocumentOrm",
    "EvidenceOrm",
    "FitAssessmentOrm",
    "InvestigationFeedbackOrm",
    "InvestigationJobOrm",
    "InvestigationOrm",
    "JobOrm",
    "OAuthClientOrm",
    "OAuthCodeOrm",
    "OAuthTokenOrm",
    "RiskReportOrm",
    "UserOrm",
    "UserPreferencesOrm",
    "UserProfileOrm",
]
