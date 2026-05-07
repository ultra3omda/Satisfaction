"""Enums used across models."""
from enum import Enum


class UserRole(str, Enum):
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    CHEF_DEPT = "chef_dept"


class ContractStatus(str, Enum):
    NEW = "New"
    IN_PROGRESS = "In Progress"
    TO_RENEW = "To Renew"
    CLOSED = "Closed"


class SourceSystem(str, Enum):
    BD_CLIENT = "BD_Client"
    RUN_SERVICES = "RUN_SERVICES"


class Frequency(str, Enum):
    ONESHOT = "oneshot"
    YEARLY = "yearly"
    QUARTERLY = "quarterly"
    CUSTOM_RRULE = "custom_rrule"


class DecisionStatus(str, Enum):
    PENDING = "pending"
    ACTIVE = "active"
    PAUSED = "paused"
    DONE = "done"
    UNSENDABLE = "unsendable"


class InvitationStatus(str, Enum):
    DRAFT = "draft"
    QUEUED = "queued"
    SENT = "sent"
    OPENED = "opened"
    RESPONDED = "responded"
    EXPIRED = "expired"
    BOUNCED = "bounced"
    UNSUBSCRIBED = "unsubscribed"
    ERROR = "error"


class CycleStatus(str, Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    CLOSED = "closed"
    CANCELLED = "cancelled"


class Language(str, Enum):
    FR = "fr"
    EN = "en"
