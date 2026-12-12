"""Stage 3 tests for mood/daily discovery, bottles, anonymous replies, chains, and smile reaction."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from models import BottleJourney, Message, MessageReply, db, utcnow
from services.chain_service import link_existing_chain
from services.delivery_service import discover_daily_surprise
from services.message_service import ServiceError


def _submit_and_approve(client, admin_headers, text: str, mood: str | None = "Kindness"):
    sub = client.post("/api/messages", json={"message_text": text, "mood": mood})
    assert sub.status_code == 201
    data = sub.get_json()["data"]
    rev = client.post(
        f"/api/moderation/{data['public_id']}/review",
        headers=admin_headers,
        json={"decision": "approved"},
    )
    assert rev.status_code == 200
    return data


def test_mood_based_discovery_and_preferences(client, second_client, admin_headers):
    _submit_and_approve(client, admin_headers, "A bright morning thought.", mood="Happiness")
    _submit_and_approve(client, admin_headers, "Do not lose heart tonight.", mood="Loneliness")

    # Invalid mood rejected
    bad = second_client.get("/api/discover/mood/UnknownMood")
    assert bad.status_code == 400
    assert bad.get_json()["code"] == "INVALID_MOOD"

    # Unavailable mood returns empty pool gracefully
    empty = second_client.get("/api/discover/mood/Humour")
    assert empty.status_code == 404
    assert empty.get_json()["code"] == "NO_MESSAGE_AVAILABLE"

    # Matching mood delivered
    match = second_client.get("/api/discover/mood/Loneliness")
    assert match.status_code == 200
    assert match.get_json()["data"]["mood"] == "Loneliness"

    # Preferences save and clear
    put_res = second_client.put("/api/preferences", json={"preferred_mood": "Happiness"})
    assert put_res.status_code == 200
    assert put_res.get_json()["preferences"]["preferred_mood"] == "Happiness"

    get_res = second_client.get("/api/preferences")
    assert get_res.status_code == 200
    assert get_res.get_json()["preferences"]["preferred_mood"] == "Happiness"

    # Isolated to second_client only
    assert client.get("/api/preferences").get_json()["preferences"]["preferred_mood"] is None

    clear_res = second_client.put("/api/preferences", json={"preferred_mood": None})
    assert clear_res.status_code == 200
    assert clear_res.get_json()["preferences"]["preferred_mood"] is None


def test_daily_surprise_and_duplicate_claim_prevention(client, second_client, app, admin_headers):
    _submit_and_approve(client, admin_headers, "Surprise gift one.", mood="Happiness")
    _submit_and_approve(client, admin_headers, "Surprise gift two.", mood="Kindness")

    first = second_client.get("/api/discover/daily")
    assert first.status_code == 200
    assert first.get_json()["data"]["surprise_date"]

    # Duplicate daily claim same date blocked
    dup = second_client.get("/api/discover/daily")
    assert dup.status_code == 409
    assert dup.get_json()["code"] == "DAILY_ALREADY_CLAIMED"

    # Scheduled reveal hour check
    with app.app_context():
        early_dt = datetime(2026, 12, 9, 4, 0, tzinfo=timezone.utc)
        with pytest.raises(ServiceError) as exc:
            discover_daily_surprise("other-session-hash", tz_name="UTC", reveal_hour=8, now_override=early_dt)
        assert exc.value.code == "DAILY_NOT_YET_REVEALED"


def test_bottle_release_moderation_discovery_and_stats(client, second_client, admin_headers):
    rel = client.post(
        "/api/bottles/release",
        json={"message_text": "Floating across midnight waves.", "mood": "Motivation"},
    )
    assert rel.status_code == 201
    pub_id = rel.get_json()["data"]["public_id"]

    # Pending bottle cannot be discovered
    empty_disc = second_client.post("/api/bottles/discover", json={})
    assert empty_disc.status_code == 404

    stats_pending = client.get("/api/bottles/stats").get_json()["stats"]
    assert stats_pending["total_released"] == 1
    assert stats_pending["total_floating"] == 0

    # Approve -> moves BottleJourney to floating
    rev = client.post(
        f"/api/moderation/{pub_id}/review",
        headers=admin_headers,
        json={"decision": "approved"},
    )
    assert rev.status_code == 200
    assert client.get("/api/bottles/stats").get_json()["stats"]["total_floating"] == 1

    # Discover bottle
    disc = second_client.post("/api/bottles/discover", json={})
    assert disc.status_code == 200
    assert disc.get_json()["data"]["public_id"] == pub_id
    assert disc.get_json()["data"]["is_bottle"] is True

    # One-time bottle delivery verified
    third = client.application.test_client()
    assert third.post("/api/bottles/discover", json={}).status_code == 404

    stats_after = client.get("/api/bottles/stats").get_json()["stats"]
    assert stats_after["total_floating"] == 0
    assert stats_after["total_discovered"] == 1


def test_expired_bottle_cannot_be_discovered(client, second_client, admin_headers):
    rel = client.post("/api/bottles/release", json={"message_text": "Old bottle in the tide."})
    pub_id = rel.get_json()["data"]["public_id"]
    client.post(f"/api/moderation/{pub_id}/review", headers=admin_headers, json={"decision": "approved"})

    msg = db.session.query(Message).filter_by(public_id=pub_id).first()
    msg.expires_at = utcnow() - timedelta(minutes=1)
    db.session.commit()

    assert second_client.post("/api/bottles/discover", json={}).status_code == 404
    journey = db.session.query(BottleJourney).filter_by(message_id=msg.id).first()
    assert journey.status == "expired"


def test_anonymous_reply_moderation_retrieval_and_deletion(client, second_client, app, admin_headers):
    created = _submit_and_approve(client, admin_headers, "I feel stuck today.", mood="Loneliness")
    pub_id = created["public_id"]
    retrieval_code = created["reply_retrieval_code"]
    assert retrieval_code.startswith("SS-")

    # Raw retrieval code must NOT be stored in DB
    msg = db.session.query(Message).filter_by(public_id=pub_id).first()
    assert msg.reply_code_hash is not None
    assert msg.reply_code_hash != retrieval_code

    # Visitor B cannot reply before discovering
    no_deliv = second_client.post(
        "/api/replies",
        json={"parent_message_id": pub_id, "reply_text": "You got this!"},
    )
    assert no_deliv.status_code == 403

    # Visitor B discovers message
    disc = second_client.get("/api/discover/random")
    assert disc.status_code == 200
    assert "reply_retrieval_code" not in disc.get_json()["data"]

    # Visitor B submits reply -> pending moderation
    rep_res = second_client.post(
        "/api/replies",
        json={"parent_message_id": pub_id, "reply_text": "Take it one gentle hour at a time."},
    )
    assert rep_res.status_code == 201
    reply_id = rep_res.get_json()["data"]["reply_id"]
    assert rep_res.get_json()["data"]["status"] == "pending"

    # Duplicate reply from same recipient prevented
    dup_rep = second_client.post(
        "/api/replies",
        json={"parent_message_id": pub_id, "reply_text": "Second reply attempt."},
    )
    assert dup_rep.status_code == 409

    # Pending reply is NOT returned on retrieval
    before_approve = client.post("/api/replies/retrieve", json={"retrieval_code": retrieval_code})
    assert before_approve.status_code == 200
    assert before_approve.get_json()["replies"] == []

    # Invalid retrieval code rejected
    bad_code = client.post("/api/replies/retrieve", json={"retrieval_code": "SS-0000-0000-0000"})
    assert bad_code.status_code == 404

    # Moderator approves reply
    pending_list = client.get("/api/moderation/replies/pending", headers=admin_headers).get_json()["pending"]
    assert any(item["reply_id"] == reply_id for item in pending_list)
    rev_rep = client.post(
        f"/api/moderation/replies/{reply_id}/review",
        headers=admin_headers,
        json={"decision": "approved"},
    )
    assert rev_rep.status_code == 200

    # Original sender retrieves approved reply
    after_approve = client.post("/api/replies/retrieve", json={"retrieval_code": retrieval_code})
    assert after_approve.status_code == 200
    replies = after_approve.get_json()["replies"]
    assert len(replies) == 1
    assert replies[0]["reply_text"] == "Take it one gentle hour at a time."

    # Unauthorized third party cannot delete reply
    third = app.test_client()
    unauth_del = third.delete(f"/api/replies/{reply_id}")
    assert unauth_del.status_code == 403

    # Original sender deletes reply using retrieval code
    auth_del = client.delete(f"/api/replies/{reply_id}", json={"retrieval_code": retrieval_code})
    assert auth_del.status_code == 200
    assert db.session.query(MessageReply).filter_by(public_id=reply_id).first().status == "deleted"


def test_kindness_chain_creation_visibility_and_cycle_prevention(client, second_client, app, admin_headers):
    parent = _submit_and_approve(client, admin_headers, "Don't give up.", mood="Motivation")
    parent_pub = parent["public_id"]

    # Visitor B creates inspired chain child (starts pending)
    child_res = second_client.post(
        "/api/chains/create",
        json={
            "parent_message_id": parent_pub,
            "message_text": "Passing on the encouragement I received today.",
            "mood": "Kindness",
        },
    )
    assert child_res.status_code == 201
    child_pub = child_res.get_json()["data"]["public_id"]

    # Pending child is hidden from chain until approved
    chain_before = client.get(f"/api/chains/{parent_pub}").get_json()["data"]
    assert chain_before["chain_length"] == 1

    # Approve child
    client.post(
        f"/api/moderation/{child_pub}/review",
        headers=admin_headers,
        json={"decision": "approved"},
    )
    chain_after = client.get(f"/api/chains/{child_pub}").get_json()["data"]
    assert chain_after["chain_length"] == 2
    assert [n["public_id"] for n in chain_after["nodes"]] == [parent_pub, child_pub]

    # Circular chain prevention
    with app.app_context():
        p_msg = db.session.query(Message).filter_by(public_id=parent_pub).first()
        c_msg = db.session.query(Message).filter_by(public_id=child_pub).first()
        with pytest.raises(ServiceError) as exc:
            link_existing_chain(c_msg.id, p_msg.id)
        assert exc.value.code == "CIRCULAR_CHAIN"


def test_smile_reaction_and_reaction_rate_limit(client, second_client, app, admin_headers):
    created = _submit_and_approve(client, admin_headers, "Have a gentle smile today.", mood="Humour")
    pub_id = created["public_id"]
    assert second_client.get("/api/discover/random").status_code == 200

    smile_res = second_client.post("/api/reactions", json={"message_id": pub_id, "reaction_type": "smile"})
    assert smile_res.status_code == 200
    assert smile_res.get_json()["reactions"]["smile"] == 1

    app.config["RATE_LIMITS"]["react"] = (2, 60)
    assert second_client.post("/api/reactions", json={"message_id": pub_id, "reaction_type": "heart"}).status_code == 200
    limited = second_client.post("/api/reactions", json={"message_id": pub_id, "reaction_type": "sparkle"})
    assert limited.status_code == 429
