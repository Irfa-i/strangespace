"""Tests for anonymous message submission, validation, moderation, and pages."""

from __future__ import annotations

from models import Message, ModerationLog, db


def test_pages_render_successfully(client):
    for path in ("/", "/receive", "/send", "/bottle", "/about", "/receive.html", "/send.html", "/bottle.html", "/about.html"):
        resp = client.get(path)
        assert resp.status_code == 200, f"Failed to load {path}"


def test_valid_message_submission_stores_pending(client):
    resp = client.post(
        "/api/messages",
        json={"message_text": "I hope tomorrow brings you quiet joy.", "mood": "Kindness"},
    )
    assert resp.status_code == 201
    data = resp.get_json()
    assert data["success"] is True
    assert data["message"] == "Your message has been submitted for review."
    assert data["data"]["status"] == "pending"
    assert data["data"]["mood"] == "Kindness"
    assert "public_id" in data["data"]

    msg = db.session.query(Message).filter_by(public_id=data["data"]["public_id"]).first()
    assert msg is not None
    assert msg.status == "pending"
    assert msg.max_deliveries == 1
    assert msg.delivery_count == 0


def test_empty_and_whitespace_messages_rejected(client):
    for bad in ("", "   ", "\n\t  ", None):
        resp = client.post("/api/messages", json={"message_text": bad, "mood": "Kindness"})
        assert resp.status_code == 400
        assert resp.get_json()["success"] is False


def test_message_exceeding_500_chars_rejected(client):
    resp = client.post("/api/messages", json={"message_text": "a" * 501})
    assert resp.status_code == 400
    data = resp.get_json()
    assert data["success"] is False
    assert data["code"] == "MESSAGE_TOO_LONG"


def test_invalid_mood_rejected(client):
    resp = client.post(
        "/api/messages",
        json={"message_text": "Valid message text here.", "mood": "AngryRant"},
    )
    assert resp.status_code == 400
    assert resp.get_json()["code"] == "INVALID_MOOD"


def test_html_and_script_injection_rejected(client):
    payloads = [
        "<script>alert('xss')</script>",
        "Hello <img src=x onerror=alert(1)>",
        "Check javascript:alert(1)",
        "<b>bold text</b>",
    ]
    for text in payloads:
        resp = client.post("/api/messages", json={"message_text": text})
        assert resp.status_code == 400
        assert resp.get_json()["code"] == "UNSAFE_CONTENT"


def test_duplicate_message_rejected(client, second_client):
    first = client.post("/api/messages", json={"message_text": "Keep shining through the dark."})
    assert first.status_code == 201

    dup = second_client.post("/api/messages", json={"message_text": "  keep shining   through the dark. "})
    assert dup.status_code == 409
    assert dup.get_json()["code"] == "DUPLICATE_MESSAGE"


def test_urls_and_contact_details_flagged_for_review(client):
    resp = client.post(
        "/api/messages",
        json={"message_text": "Reach out at friend@example.com or https://example.org"},
    )
    assert resp.status_code == 201
    pub_id = resp.get_json()["data"]["public_id"]
    msg = db.session.query(Message).filter_by(public_id=pub_id).first()
    log = db.session.query(ModerationLog).filter_by(message_id=msg.id).first()
    assert log is not None
    assert "contains_url" in log.reason
    assert "contains_contact_detail" in log.reason


def test_moderation_workflow_requires_auth_and_approves(client, admin_headers):
    sub = client.post("/api/messages", json={"message_text": "A gentle note waiting for review."})
    pub_id = sub.get_json()["data"]["public_id"]

    unauth = client.get("/api/moderation/pending")
    assert unauth.status_code == 401

    pending_resp = client.get("/api/moderation/pending", headers=admin_headers)
    assert pending_resp.status_code == 200
    assert any(item["public_id"] == pub_id for item in pending_resp.get_json()["pending"])

    approve = client.post(
        f"/api/moderation/{pub_id}/review",
        headers=admin_headers,
        json={"decision": "approved", "reason": "Clean message"},
    )
    assert approve.status_code == 200
    assert approve.get_json()["data"]["status"] == "approved"
