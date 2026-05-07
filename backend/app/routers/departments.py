"""Departments CRUD (admin)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import require_admin
from app.models.department import Department
from app.schemas import DepartmentCreateBody, DepartmentPublic

router = APIRouter(prefix="/api/departments", tags=["departments"])


@router.get("", response_model=list[DepartmentPublic])
async def list_departments(db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Department).where(Department.active.is_(True)).order_by(Department.label))
    return [DepartmentPublic.model_validate(d, from_attributes=True) for d in res.scalars()]


@router.post("", response_model=DepartmentPublic, dependencies=[Depends(require_admin)])
async def create_department(body: DepartmentCreateBody, db: AsyncSession = Depends(get_db)):
    existing = await db.execute(select(Department).where(Department.code == body.code))
    if existing.scalar_one_or_none():
        raise HTTPException(409, f"Department '{body.code}' already exists")
    dept = Department(code=body.code, label=body.label)
    db.add(dept)
    await db.flush()
    return DepartmentPublic.model_validate(dept, from_attributes=True)
