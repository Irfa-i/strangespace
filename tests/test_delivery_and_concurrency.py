"""Tests for random discovery, one-time delivery, expiration, and concurrency."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from app import create_app
from models import Delivery, Message, db, utcnow


def _submit_and_approve(sender_client, admin_headers, text: str, mood: str | None = "Kindness") -> str:
    sub = sender_client.post("/api/messages", json={"message_text": text, "mood": mood})
    assert sub.status_code == 201
    pub_id = sub.get_json()["data"]["public_id"]
    rev = sender_client.post(
        f"/api/moderation/{pub_id}/review",
        headers=admin_headers,
        json={"decision": "approved"},
    )
    assert rev.status_code == 200
    return pub_id


def test_pending_messages_not_delivered_and_empty_pool_handled(client):
    client.post("/api/messages", json={"message_text": "Still pending moderation review."})

    other = client.application.test_client()
    resp = other.post("/api/messages/discover", json={})
    assert resp.status_code == 404
    data = resp.get_json()
    assert data["success"] is False
    assert data["code"] == "NO_MESSAGE_AVAILABLE"
    assert "The universe is quiet right now." in data["message"]


def test_sender_never_receives_own_message(client, second_client, admin_headers):
    _submit_and_approve(client, admin_headers, "Only meant for another stranger.")

    # Sender tries to discover -> nothing available for sender
    own_try = client.post("/api/messages/discover", json={})
    assert own_try.status_code == 404
    assert own_try.get_json()["code"] == "NO_MESSAGE_AVAILABLE"

    # Different visitor receives it
    other_try = second_client.post("/api/messages/discover", json={})
    assert other_try.status_code == 200
    assert other_try.get_json()["data"]["message_text"] == "Only meant for another stranger."


def test_one_time_delivery_marks_delivered_and_prevents_second_claim(client, second_client, app, admin_headers):
    pub_id = _submit_and_approve(client, admin_headers, "One-time celestial letter.")

    first_claim = second_client.post("/api/messages/discover", json={})
    assert first_claim.status_code == 200
    assert first_claim.get_json()["data"]["public_id"] == pub_id

    # Third visitor gets empty pool because max_deliveries=1 was reached
    third_client = app.test_client()
    second_claim = third_client.post("/api/messages/discover", json={})
    assert second_claim.status_code == 404

    msg = db.session.query(Message).filter_by(public_id=pub_id).first()
    assert msg.status == "delivered"
    assert msg.delivery_count == 1


def test_same_recipient_session_never_receives_same_message_twice(client, second_client, admin_headers):
    pub_id = _submit_and_approve(client, admin_headers, "Multi-delivery test note.")
    msg = db.session.query(Message).filter_by(public_id=pub_id).first()
    msg.max_deliveries = 3
    db.session.commit()

    first = second_client.post("/api/messages/discover", json={})
    assert first.status_code == 200

    # Same recipient tries again -> blocked from duplicate delivery
    repeat = second_client.post("/api/messages/discover", json={})
    assert repeat.status_code == 404


def test_expired_messages_are_never_delivered(client, second_client, admin_headers):
    pub_id = _submit_and_approve(client, admin_headers, "Message from the distant past.")
    msg = db.session.query(Message).filter_by(public_id=pub_id).first()
    msg.expires_at = utcnow() - timedelta(minutes=5)
    db.session.commit()

    resp = second_client.post("/api/messages/discover", json={})
    assert resp.status_code == 404

    db.session.refresh(msg)
    assert msg.status == "expired"


def test_simultaneous_discovery_requests_do_not_over_deliver(tmp_path):
    db_file = tmp_path / "concurrent.db"
    app = create_app("testing")
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_file.as_posix()}"
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"connect_args": {"timeout": 15, "check_same_thread": False}}

    with app.app_context():
        db.drop_all()
        db.create_all()

        sender = app.test_client()
        sub = sender.post("/api/messages", json={"message_text": "Only one traveler may claim this."})
        pub_id = sub.get_json()["data"]["public_id"]
        sender.post(
            f"/api/moderation/{pub_id}/review",
            headers={"X-Admin-Token": app.config["ADMIN_MODERATION_TOKEN"]},
            json={"decision": "approved"},
        )

    def attempt_discover():
        with app.app_context():
            try:
                c = app.test_client()
                resp = c.post("/api/messages/discover", json={})
                return resp.status_code
            finally:
                db.session.remove()

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(lambda _: attempt_discover(), range(8)))

    assert statuses.count(200) == 1
    assert statuses.count(404) == 7

    with app.app_context():
        msg = db.session.query(Message).filter_by(public_id=pub_id).first()
        assert msg.delivery_count == 1
        assert msg.status == "delivered"
        assert db.session.query(Delivery).filter_by(message_id=msg.id).count() == 1
        db.session.remove()
