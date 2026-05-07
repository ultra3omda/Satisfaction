"""Department-level scoping for chef_dept role.

Chef de département voit uniquement les ressources liées à son département :
  - templates avec template.department_code = user.department_code
  - décisions / cycles / invitations issues de ces templates
  - clients ayant au moins un contrat dont le département mappe au sien
"""
from __future__ import annotations

from sqlalchemy import Select

from app.models.enums import UserRole
from app.models.survey import SurveyDecision, SurveyInvitation, SurveyTemplate
from app.models.user import User


def scope_templates_by_user(stmt: Select, user: User) -> Select:
    if user.role in {UserRole.SUPER_ADMIN, UserRole.ADMIN}:
        return stmt
    if user.role == UserRole.CHEF_DEPT and user.department_code:
        return stmt.where(SurveyTemplate.department_code == user.department_code)
    # default = empty result
    return stmt.where(SurveyTemplate.id == "__none__")


def scope_decisions_by_user(stmt: Select, user: User) -> Select:
    if user.role in {UserRole.SUPER_ADMIN, UserRole.ADMIN}:
        return stmt
    if user.role == UserRole.CHEF_DEPT and user.department_code:
        return (
            stmt.join(SurveyTemplate, SurveyDecision.template_id == SurveyTemplate.id)
            .where(SurveyTemplate.department_code == user.department_code)
        )
    return stmt.where(SurveyDecision.id == "__none__")


def scope_invitations_by_user(stmt: Select, user: User) -> Select:
    if user.role in {UserRole.SUPER_ADMIN, UserRole.ADMIN}:
        return stmt
    if user.role == UserRole.CHEF_DEPT and user.department_code:
        return (
            stmt.join(SurveyTemplate, SurveyInvitation.template_id == SurveyTemplate.id)
            .where(SurveyTemplate.department_code == user.department_code)
        )
    return stmt.where(SurveyInvitation.id == "__none__")
