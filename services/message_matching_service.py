"""Semantic message embedding and bounded recommendation matching engine."""

from __future__ import annotations

import hashlib
import json
import math
import re
import threading
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy import case

from models import Delivery, Message, db, utcnow
from services.message_service import (
    expire_stale_messages,
    get_reaction_counts_map,
    record_activity_event,
)
from services.validation_service import validate_mood

_EMBEDDING_DIM = 64
_HASH_DIM = 48
_TOKEN_RE = re.compile(r"[a-z0-9']+")
_match_lock = threading.Lock()

_MOOD_CONCEPT_PROMPTS: dict[str, str] = {
    "Kindness": "gentle care warmth compassion empathy comfort grateful forgive",
    "Happiness": "happy joy smile sunshine bright celebrate peaceful glad",
    "Motivation": "keep going strong strength resilient courage brave progress overcome",
    "Friendship": "friend friendship together laugh loyal company listen bond",
    "Humour": "funny humour joke hilarious laugh awkward coffee absurd",
    "Loneliness": "lonely alone quiet silence unseen solitude midnight connection",
    "Life Advice": "advice wisdom lesson patience breath rest choices learn path",
    "Unspoken Feelings": "unspoken unsaid wish quietly heart feelings regret sorry",
    "Random Thoughts": "wonder curious strange universe moon stars question imagine theory",
}

_CONCEPT_GROUPS: list[tuple[str, ...]] = [
    ("kind", "care", "gentle", "warm", "compassion", "empathy", "forgive"),
    ("happy", "joy", "smile", "bright", "sunshine", "glad", "celebrate"),
    ("strong", "courage", "brave", "progress", "keep", "resilient", "overcome"),
    ("friend", "together", "company", "bond", "loyal", "listen", "check"),
    ("funny", "joke", "laugh", "haha", "awkward", "hilarious", "silly"),
    ("lonely", "alone", "silence", "quiet", "unseen", "solitude", "apart"),
    ("advice", "wisdom", "lesson", "choice", "patience", "breathe", "rest"),
    ("wish", "unsaid", "unspoken", "secret", "regret", "heart", "sorry"),
    ("wonder", "curious", "strange", "moon", "stars", "universe", "imagine"),
    ("hope", "tomorrow", "sunrise", "morning", "light", "future"),
    ("pain", "heavy", "tired", "sleep", "shoulders", "calm"),
    ("thank", "grateful", "appreciate", "noticed", "proud"),
    ("rain", "ocean", "waves", "sky", "night", "window"),
    ("draft", "learn", "grow", "begin", "start", "try"),
    ("help", "support", "hold", "stay", "safe"),
    ("memory", "remember", "years", "song", "time"),
]


def compute_text_embedding(text: str) -> list[float]:
    """
    Generate a deterministic 64-dimensional L2-normalized semantic vector
    combining hashed word/char n-grams and curated concept projections.
    """
    vec = [0.0] * _EMBEDDING_DIM
    tokens = _TOKEN_RE.findall((text or "").lower())
    if not tokens:
        return vec

    features: list[tuple[str, float]] = []
    for i, tok in enumerate(tokens):
        features.append((f"w:{tok}", 1.0))
        if i + 1 < len(tokens):
            features.append((f"b:{tok}_{tokens[i + 1]}", 1.25))
        if len(tok) >= 4:
            for j in range(len(tok) - 2):
                features.append((f"c:{tok[j:j+3]}", 0.45))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=4).digest()
        val = int.from_bytes(digest, "big")
        idx = val % _HASH_DIM
        sign = 1.0 if ((val >> 8) & 1) == 0 else -1.0
        vec[idx] += sign * weight

    tok_set = set(tokens)
    for c_idx, group in enumerate(_CONCEPT_GROUPS):
        overlap = sum(1 for w in group if any(t.startswith(w[:4]) for t in tok_set))
        if overlap:
            vec[_HASH_DIM + c_idx] += float(overlap) * 1.8

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [round(v / norm, 6) for v in vec]
    return vec


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b))


def ensure_message_embedding(msg: Message) -> list[float]:
    """Compute and cache embedding_json on Message when absent."""
    if msg.embedding_json:
        try:
            loaded = json.loads(msg.embedding_json)
            if isinstance(loaded, list) and len(loaded) == _EMBEDDING_DIM:
                return [float(x) for x in loaded]
        except ValueError:
            pass

    source = f"{msg.message_text} {msg.mood or msg.ai_mood or ''}".strip()
    vec = compute_text_embedding(source)
    msg.embedding_json = json.dumps(vec, separators=(",", ":"))
    return vec


def rank_eligible_candidates(
    recipient_session_hash: str,
    preferred_mood: str | None = None,
    query_text: str | None = None,
    candidate_limit: int = 40,
) -> list[tuple[Message, float]]:
    """
    Fetch bounded eligible approved messages (never delivered to this session,
    never authored by this session) and rank by semantic similarity + optional mood alignment.
    """
    expire_stale_messages()
    now = utcnow()
    safe_limit = min(80, max(1, int(candidate_limit)))

    already_delivered_subq = db.session.query(Delivery.message_id).filter(
        Delivery.recipient_session_id_hash == recipient_session_hash
    )

    candidates = (
        db.session.query(Message)
        .filter(
            Message.status == "approved",
            Message.delivery_count < Message.max_deliveries,
            (Message.expires_at.is_(None)) | (Message.expires_at > now),
            Message.sender_session_hash != recipient_session_hash,
            ~Message.id.in_(already_delivered_subq),
        )
        .order_by(Message.approved_at.desc(), Message.created_at.desc())
        .limit(safe_limit)
        .all()
    )
    if not candidates:
        return []

    clean_mood = validate_mood(preferred_mood) if preferred_mood else None
    mood_context = _MOOD_CONCEPT_PROMPTS.get(clean_mood, "") if clean_mood else ""
    combined_query = f"{query_text or ''} {mood_context}".strip()
    query_vec = compute_text_embedding(combined_query) if combined_query else None

    scored: list[tuple[Message, float]] = []
    dirty = False
    for msg in candidates:
        had_cache = bool(msg.embedding_json)
        msg_vec = ensure_message_embedding(msg)
        if not had_cache:
            dirty = True

        score = cosine_similarity(query_vec, msg_vec) if query_vec else 0.0
        if clean_mood:
            if msg.mood == clean_mood:
                score += 0.35
            elif msg.ai_mood == clean_mood:
                score += 0.2
        scored.append((msg, round(score, 5)))

    if dirty:
        db.session.commit()

    scored.sort(key=lambda pair: pair[1], reverse=True)
    return scored


def discover_semantic_match(
    recipient_session_hash: str,
    preferred_mood: str | None = None,
    query_text: str | None = None,
    candidate_limit: int = 40,
) -> dict | None:
    """
    Atomically claim the top semantically matched eligible message while strictly
    enforcing one-time delivery and session isolation.
    """
    with _match_lock:
        ranked = rank_eligible_candidates(
            recipient_session_hash=recipient_session_hash,
            preferred_mood=preferred_mood,
            query_text=query_text,
            candidate_limit=candidate_limit,
        )
        if not ranked:
            return None

        now = utcnow()
        for msg, _score in ranked:
            try:
                updated_rows = (
                    db.session.query(Message)
                    .filter(
                        Message.id == msg.id,
                        Message.status == "approved",
                        Message.delivery_count < Message.max_deliveries,
                        (Message.expires_at.is_(None)) | (Message.expires_at > now),
                    )
                    .update(
                        {
                            Message.delivery_count: Message.delivery_count + 1,
                            Message.status: case(
                                (Message.delivery_count + 1 >= Message.max_deliveries, "delivered"),
                                else_=Message.status,
                            ),
                        },
                        synchronize_session=False,
                    )
                )
                if updated_rows != 1:
                    db.session.rollback()
                    continue

                claimed_at = utcnow()
                db.session.add(
                    Delivery(
                        message_id=msg.id,
                        recipient_session_id_hash=recipient_session_hash,
                        delivered_at=claimed_at,
                        claimed_at=claimed_at,
                        delivery_status="delivered",
                    )
                )
                record_activity_event(
                    "message_discovered",
                    {"mood": msg.mood, "public_id": msg.public_id, "mode": "semantic_match"},
                )
                db.session.commit()

                refreshed = db.session.get(Message, msg.id)
                if not refreshed:
                    return None
                reactions = get_reaction_counts_map([refreshed.id]).get(refreshed.id)
                payload = refreshed.to_public_dict(reactions)
                payload["is_bottle"] = bool(refreshed.is_bottle)
                payload["match_mode"] = "semantic"
                return payload
            except (IntegrityError, OperationalError):
                db.session.rollback()
                continue

        return None
