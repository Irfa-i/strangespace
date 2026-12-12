"""Stage 4 tests for Admin RBAC, analytics, security hardening, privacy pages, and backups."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from app import create_app
from models import AdminAuditLog, Message, db
from services.admin_service import create_admin_user


def test_admin_auth_rbac_queues_search_mood_correction_and_analytics(app, client, second_client):
    with app.app_context():
        create_admin_user("mod_jane", "ModPassword123!", role="moderator")
        create_admin_user("super_alex", "SuperPassword123!", role="superadmin")

    # Unauthenticated visitor cannot access /admin or /api/admin/*
    assert client.get("/admin").status_code == 302
    assert client.get("/api/admin/messages").status_code == 401
    assert client.get("/api/admin/analytics").status_code == 401

    # Visitor submits a message without mood
    sub = second_client.post(
        "/api/messages",
        json={"message_text": "You are resilient and brave, keep moving forward!"},
    )
    assert sub.status_code == 201
    pub_id = sub.get_json()["data"]["public_id"]

    # Wrong password rejected
    bad_login = client.post("/api/admin/login", json={"username": "mod_jane", "password": "wrong"})
    assert bad_login.status_code == 401

    # Moderator signs in
    mod_login = client.post("/api/admin/login", json={"username": "mod_jane", "password": "ModPassword123!"})
    assert mod_login.status_code == 200
    assert mod_login.get_json()["admin"]["role"] == "moderator"

    # Search & queue listing
    q_res = client.get("/api/admin/messages?queue=pending&q=resilient")
    assert q_res.status_code == 200
    items = q_res.get_json()["items"]
    assert len(items) == 1
    assert items[0]["ai_mood"] == "Motivation"

    # Moderator approves with manual mood correction
    rev = client.post(
        f"/api/admin/messages/{pub_id}/review",
        json={"decision": "approved", "mood": "Kindness", "reason": "Manually adjusted mood"},
    )
    assert rev.status_code == 200
    assert rev.get_json()["data"]["mood"] == "Kindness"

    # Moderator CANNOT delete messages or read admin audit logs (RBAC 403)
    assert client.delete(f"/api/admin/messages/{pub_id}").status_code == 403
    assert client.get("/api/admin/audit-logs").status_code == 403

    # Analytics available without leaking PII
    ana_res = client.get("/api/admin/analytics")
    assert ana_res.status_code == 200
    ana_text = json.dumps(ana_res.get_json())
    assert "sender_session_hash" not in ana_text
    assert "reply_code_hash" not in ana_text
    assert ana_res.get_json()["analytics"]["counts"]["approved"] == 1

    # Superadmin logs in, views audit logs, and deletes message
    sup_client = app.test_client()
    assert sup_client.post("/api/admin/login", json={"username": "super_alex", "password": "SuperPassword123!"}).status_code == 200
    audit_res = sup_client.get("/api/admin/audit-logs")
    assert audit_res.status_code == 200
    assert len(audit_res.get_json()["logs"]) >= 2

    del_res = sup_client.delete(f"/api/admin/messages/{pub_id}", json={"reason": "Cleanup test"})
    assert del_res.status_code == 200
    assert db.session.query(Message).filter_by(public_id=pub_id).first() is None
    assert db.session.query(AdminAuditLog).filter_by(action="delete_message").count() == 1


def test_security_sqli_oversized_payload_id_enum_and_policy_pages(app, client):
    # Health, Privacy Policy and Community Guidelines render 200
    for route in ("/health", "/api/health", "/privacy", "/privacy.html", "/guidelines", "/guidelines.html", "/admin/login"):
        assert client.get(route).status_code == 200

    # Reverse-proxy HTTPS origin matches host cleanly behind ProxyFix
    proxy_post = client.post(
        "/api/messages",
        headers={
            "Host": "strangerspace.example.com",
            "Origin": "https://strangerspace.example.com",
            "X-Forwarded-Proto": "https",
        },
        json={"message_text": "Proxy HTTPS origin check message."},
    )
    assert proxy_post.status_code == 201

    # Oversized payload rejected with 413
    huge = "x" * (app.config["MAX_CONTENT_LENGTH"] + 1024)
    big_resp = client.post("/api/messages", data=huge, content_type="application/json")
    assert big_resp.status_code == 413

    # SQL injection attempt in search / URL parameters does not error or leak
    with app.app_context():
        create_admin_user("sec_admin", "SecAdminPass123!", role="admin")
    client.post("/api/admin/login", json={"username": "sec_admin", "password": "SecAdminPass123!"})
    sqli = client.get("/api/admin/messages?queue=pending&q=' OR 1=1 --")
    assert sqli.status_code == 200
    assert sqli.get_json()["items"] == []

    # ID enumeration on non-existent UUID returns 404
    assert client.get("/api/chains/00000000-0000-0000-0000-000000000000").status_code == 404


def test_sqlite_backup_and_restore_cli(tmp_path):
    db_file = tmp_path / "live.db"
    backup_file = tmp_path / "backup.db"

    app = create_app(
        "testing",
        config_overrides={"SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}"},
    )

    with app.app_context():
        db.create_all()
        runner = app.test_cli_runner()
        res_admin = runner.invoke(args=["create-admin", "--username", "cliadmin", "--password", "CliPass123!", "--role", "superadmin"])
        assert res_admin.exit_code == 0

        res_backup = runner.invoke(args=["backup-db", "--output", str(backup_file)])
        assert res_backup.exit_code == 0
        assert Path(backup_file).exists()

        with sqlite3.connect(backup_file) as conn:
            count = conn.execute("SELECT COUNT(*) FROM admin_users WHERE username = 'cliadmin'").fetchone()[0]
            assert count == 1

        res_restore = runner.invoke(args=["restore-db", "--input", str(backup_file)])
        assert res_restore.exit_code == 0
        db.session.remove()
