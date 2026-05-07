"""Bootstrap seed — runs on first start (idempotent).

Seeds:
  - 8 default departments (hosting, marketing, developpement, rh, comptabilite,
    commercial, finance, support)
  - 7 default contract type → department mappings (from observed Odoo data)
  - 1 super-admin user (BOOTSTRAP_ADMIN_* env)
"""
from __future__ import annotations

import asyncio
import logging

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import async_session_maker
from app.core.security import hash_password
from app.models.department import Department
from app.models.enums import UserRole
from app.models.mapping import ContractTypeMapping
from app.models.user import User

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("seed")


DEFAULT_DEPARTMENTS = [
    ("hosting",       "Hébergement & Systèmes"),
    ("marketing",     "Marketing & Digital"),
    ("developpement", "Développement"),
    ("rh",            "Ressources Humaines"),
    ("comptabilite",  "Comptabilité"),
    ("commercial",    "Commercial"),
    ("finance",       "Finance"),
    ("support",       "Support"),
]


# Observed in BD_Client.xlsx + Base_Clients_RUN_SERVICES.xlsx
DEFAULT_MAPPINGS = [
    ("webmastering",           "hosting",       "TPL_HOST"),
    ("maintenance",            "hosting",       "TPL_HOST"),
    ("run service",            "hosting",       "TPL_RUN"),
    ("community management",   "marketing",     "TPL_DIGI"),
    ("accompagnement digital", "marketing",     "TPL_DIGI"),
    ("referencement",          "marketing",     "TPL_DIGI"),
    ("webanalytics",           "marketing",     "TPL_DIGI"),
    ("contrat cadre",          None,            None),
]


async def seed_departments():
    async with async_session_maker() as db:
        for code, label in DEFAULT_DEPARTMENTS:
            existing = await db.execute(select(Department).where(Department.code == code))
            if existing.scalar_one_or_none():
                continue
            db.add(Department(code=code, label=label))
            logger.info("department created: %s", code)
        await db.commit()


async def seed_contract_type_mappings():
    async with async_session_maker() as db:
        for ctype, dept, tmpl in DEFAULT_MAPPINGS:
            existing = await db.execute(
                select(ContractTypeMapping).where(ContractTypeMapping.contract_type_norm == ctype)
            )
            if existing.scalar_one_or_none():
                continue
            db.add(ContractTypeMapping(
                contract_type_norm=ctype,
                department_code=dept,
                default_template_code=tmpl,
            ))
            logger.info("mapping created: %s → %s / %s", ctype, dept, tmpl)
        await db.commit()


async def seed_super_admin():
    settings = get_settings()
    async with async_session_maker() as db:
        existing = await db.execute(
            select(User).where(User.email == settings.bootstrap_admin_email)
        )
        if existing.scalar_one_or_none():
            logger.info("super admin already exists")
            return
        admin = User(
            email=settings.bootstrap_admin_email,
            hashed_password=hash_password(settings.bootstrap_admin_password),
            full_name=settings.bootstrap_admin_full_name,
            role=UserRole.SUPER_ADMIN,
        )
        db.add(admin)
        await db.commit()
        logger.info("super admin created: %s", settings.bootstrap_admin_email)


async def main():
    await seed_departments()
    await seed_contract_type_mappings()
    await seed_super_admin()
    logger.info("seed complete")


if __name__ == "__main__":
    asyncio.run(main())
