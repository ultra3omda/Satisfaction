"""Clients listing + detail (scoped by department for chef_dept)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.client import Client
from app.models.contact import Contact
from app.models.contract import Contract
from app.models.enums import UserRole
from app.models.user import User
from app.schemas import ClientDetail, ClientPublic, ContactPublic, ContractPublic

router = APIRouter(prefix="/api/clients", tags=["clients"])


@router.get("", response_model=list[ClientPublic])
async def list_clients(
    search: str | None = Query(None),
    dept_code: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(Client).where(Client.active.is_(True))
    # Scope chef_dept
    if user.role == UserRole.CHEF_DEPT and user.department_code:
        stmt = (
            stmt.join(Contract, Contract.client_id == Client.id)
            .where(Contract.department_code == user.department_code)
            .distinct()
        )
    elif dept_code:
        stmt = (
            stmt.join(Contract, Contract.client_id == Client.id)
            .where(Contract.department_code == dept_code)
            .distinct()
        )
    if search:
        stmt = stmt.where(Client.name_normalized.contains(search.strip().lower()))
    stmt = stmt.order_by(Client.name).limit(500)
    res = await db.execute(stmt)
    return [ClientPublic.model_validate(c, from_attributes=True) for c in res.scalars().unique()]


@router.get("/{client_id}", response_model=dict)
async def get_client_detail(
    client_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    res = await db.execute(select(Client).where(Client.id == client_id))
    client = res.scalar_one_or_none()
    if not client:
        raise HTTPException(404, "client not found")
    contracts_q = select(Contract).where(Contract.client_id == client_id)
    if user.role == UserRole.CHEF_DEPT and user.department_code:
        contracts_q = contracts_q.where(Contract.department_code == user.department_code)
    contracts_res = await db.execute(contracts_q)
    contacts_res = await db.execute(select(Contact).where(Contact.client_id == client_id))
    cnt_res = await db.execute(
        select(func.count()).select_from(Contract).where(Contract.client_id == client_id)
    )
    contacts_cnt_res = await db.execute(
        select(func.count()).select_from(Contact).where(Contact.client_id == client_id)
    )
    return {
        "client": ClientDetail(
            **ClientPublic.model_validate(client, from_attributes=True).model_dump(),
            contracts_count=cnt_res.scalar() or 0,
            contacts_count=contacts_cnt_res.scalar() or 0,
        ).model_dump(),
        "contracts": [
            ContractPublic.model_validate(c, from_attributes=True).model_dump()
            for c in contracts_res.scalars()
        ],
        "contacts": [
            ContactPublic.model_validate(c, from_attributes=True).model_dump()
            for c in contacts_res.scalars()
        ],
    }
