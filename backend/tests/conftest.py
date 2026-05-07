"""Shared pytest fixtures."""
import os

# Force a deterministic test settings
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-with-enough-length-for-tests-only-x")
os.environ.setdefault("BOOTSTRAP_ADMIN_PASSWORD", "test-password")
os.environ.setdefault("SCHEDULER_ENABLED", "false")
