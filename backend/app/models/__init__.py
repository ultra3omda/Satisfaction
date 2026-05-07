"""SQLAlchemy models — single import to register all tables on Base.metadata."""
from app.models.base import Base
from app.models.client import Client
from app.models.contact import Contact
from app.models.contract import Contract, contract_contacts
from app.models.department import Department
from app.models.enums import (
    ContractStatus,
    DecisionStatus,
    Frequency,
    InvitationStatus,
    Language,
    SourceSystem,
    UserRole,
)
from app.models.ingestion import IngestionRun
from app.models.mapping import ContractTypeMapping
from app.models.survey import (
    SurveyCycle,
    SurveyDecision,
    SurveyInvitation,
    SurveyResponse,
    SurveyTemplate,
)
from app.models.user import User

__all__ = [
    "Base",
    "Client",
    "Contact",
    "Contract",
    "contract_contacts",
    "ContractStatus",
    "ContractTypeMapping",
    "DecisionStatus",
    "Department",
    "Frequency",
    "IngestionRun",
    "InvitationStatus",
    "Language",
    "SourceSystem",
    "SurveyCycle",
    "SurveyDecision",
    "SurveyInvitation",
    "SurveyResponse",
    "SurveyTemplate",
    "User",
    "UserRole",
]
