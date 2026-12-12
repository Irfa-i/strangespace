"""Tests for reactions, reporting, rate limiting, session isolation, and privacy."""

from __future__ import annotations

from models import Message, db


def _create_approved_and_deliver(sender, recipient, admin_headers, text="Kind words under moonlight."):
    sub = sender.post("/api/messages", json={"message_text": text, "mood": "Motivation"})
    pub_id = sub.get_json()["data"]["public_id"]
    sender.post(
        f"/api/moderation/{pub_id}/review",
        headers=admin_headers,
        json={"decision": "approved"},
    )
    disc = recipient.post("/api/messages/discover", json={})
    assert disc.status_code == 200
    return disc.get_json()["data"]


def test_reactions_and_duplicate_reaction_prevention(client, second_client, admin_headers):
    delivered = _create_approved_and_deliver(client, second_client, admin_headers)
    pub_id = delivered["public_id"]

    bad = second_client.post("/api/reactions", json={"message_id": pub_id, "reaction_type": "invalid"})
    assert bad.status_code == 400

    ok = second_client.post("/api/reactions", json={"message_id": pub_id, "reaction_type": "heart"})
    assert ok.status_code == 200
    assert ok.get_json()["reactions"]["heart"] == 1

    dup = second_client.post("/api/reactions", json={"message_id": pub_id, "reaction_type": "heart"})
    assert dup.status_code == 409
    assert dup.get_json()["code"] == "DUPLICATE_REACTION"


def test_message_reporting_and_quarantine(client, second_client, app, admin_headers):
    delivered = _create_approved_and_deliver(client, second_client, admin_headers, "Report threshold check note.")
    pub_id = delivered["public_id"]

    # Keep message active for multi-report test
    msg = db.session.query(Message).filter_by(public_id=pub_id).first()
    msg.status = "approved"
    msg.max_deliveries = 5
    db.session.commit()

    r1 = second_client.post("/api/messages/report", json={"message_id": pub_id, "reason": "Spam link"})
    assert r1.status_code == 200

    dup_report = second_client.post("/api/messages/report", json={"message_id": pub_id, "reason": "Spam link again"})
    assert dup_report.status_code == 409

    # Two more distinct sessions report -> reaches threshold (3) and quarantines to pending
    c3 = app.test_client()
    c4 = app.test_client()
    assert c3.post("/api/messages/report", json={"message_id": pub_id, "reason": "Inappropriate"}).status_code == 200
    assert c4.post("/api/messages/report", json={"message_id": pub_id, "reason": "Unsafe"}).status_code == 200

    db.session.refresh(msg)
    assert msg.report_count == 3
    assert msg.status == "pending"


def test_rate_limiting_enforced(app):
    app.config["RATE_LIMITS"] = {"submit": (2, 600), "discover": (30, 60), "react": (60, 60), "report": (10, 600)}
    c = app.test_client()
    assert c.post("/api/messages", json={"message_text": "First valid note here."}).status_code == 201
    assert c.post("/api/messages", json={"message_text": "Second valid note here."}).status_code == 201

    limited = c.post("/api/messages", json={"message_text": "Third note hits limit."})
    assert limited.status_code == 429
    assert limited.get_json()["code"] == "RATE_LIMITED"
    assert "Retry-After" in limited.headers


def test_session_isolation_stats_and_privacy_fields(client, second_client, app, admin_headers):
    delivered = _create_approved_and_deliver(client, second_client, admin_headers, "Private session isolation check.")

    # Privacy: never expose internal id or session hashes
    for forbidden in ("id", "sender_session_hash", "recipient_session_id_hash", "content_hash", "ip"):
        assert forbidden not in delivered

    # Recipient sees their delivery
    hist_recipient = second_client.get("/api/messages/my-deliveries")
    assert hist_recipient.status_code == 200
    assert len(hist_recipient.get_json()["deliveries"]) == 1

    # Third visitor must NOT see recipient's delivery
    third = app.test_client()
    hist_third = third.get("/api/messages/my-deliveries")
    assert hist_third.status_code == 200
    assert hist_third.get_json()["deliveries"] == []

    # Aggregate stats accuracy
    stats_resp = third.get("/api/messages/stats")
    assert stats_resp.status_code == 200
    stats = stats_resp.get_json()["stats"]
    assert stats["total_submitted"] == 1
    assert stats["total_approved"] == 1
    assert stats["total_delivered"] == 1
    assert stats["total_active"] == 0

    # Cross-origin CSRF rejection
    csrf_resp = client.post(
        "/api/messages",
        headers={"Origin": "https://evil-site.example"},
        json={"message_text": "Cross origin test"},
    )
    assert csrf_resp.status_code == 403
