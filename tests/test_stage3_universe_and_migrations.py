"""Stage 3 tests for Stranger Universe API, pages, and Alembic migrations."""

from __future__ import annotations

from flask_migrate import upgrade as alembic_upgrade
from sqlalchemy import inspect

from app import create_app
from models import db


def test_universe_page_stats_and_paginated_activity(client, admin_headers):
    assert client.get("/universe").status_code == 200
    assert client.get("/universe.html").status_code == 200

    for i in range(3):
        sub = client.post(
            "/api/messages",
            json={"message_text": f"Universe star number {i} shining brightly.", "mood": "Kindness"},
        )
        pub_id = sub.get_json()["data"]["public_id"]
        client.post(
            f"/api/moderation/{pub_id}/review",
            headers=admin_headers,
            json={"decision": "approved"},
        )

    stats = client.get("/api/universe/stats").get_json()["stats"]
    assert stats["total_stars"] == 3
    assert stats["total_approved"] == 3
    assert stats["mood_distribution"]["Kindness"] == 3

    page1 = client.get("/api/universe/activity?page=1&limit=2").get_json()
    assert len(page1["stars"]) == 2
    assert page1["has_more"] is True
    for star in page1["stars"]:
        assert "public_id" in star
        assert "sender_session_hash" not in star
        assert "message_text" not in star

    page2 = client.get("/api/universe/activity?page=2&limit=2").get_json()
    assert len(page2["stars"]) == 1
    assert page2["has_more"] is False


def test_database_migrations_create_all_stage3_tables(tmp_path):
    db_file = tmp_path / "migrated.db"
    app = create_app("testing")
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_file.as_posix()}"

    with app.app_context():
        alembic_upgrade()
        tables = set(inspect(db.engine).get_table_names())
        expected = {
            "messages",
            "deliveries",
            "reactions",
            "moderation_logs",
            "message_reports",
            "message_replies",
            "message_chains",
            "bottle_journeys",
            "daily_surprises",
            "user_preferences",
            "activity_events",
        }
        assert expected.issubset(tables)
        db.session.remove()
