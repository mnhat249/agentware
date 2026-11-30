"""Reuse the seeded-store fixtures of the app API tests."""

from tests.app.conftest import db, ks

__all__ = ["db", "ks"]
