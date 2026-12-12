"""Pytest fixtures for StrangerSpace Stage 2."""

from __future__ import annotations

import pytest

from app import create_app
from models import db
from services.rate_limit_service import rate_limiter


@pytest.fixture()
def app():
    rate_limiter.reset()
    application = create_app("testing")
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()
    rate_limiter.reset()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def second_client(app):
    return app.test_client()


@pytest.fixture()
def admin_headers(app):
    return {"X-Admin-Token": app.config["ADMIN_MODERATION_TOKEN"]}
