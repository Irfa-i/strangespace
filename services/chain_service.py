"""Kindness Chain service connecting inspired anonymous messages safely."""

from __future__ import annotations

from collections import deque

from models import Message, MessageChain, db
from services.message_service import (
    ServiceError,
    get_reaction_counts_map,
    record_activity_event,
    submit_message,
)
from services.validation_service import ValidationError


def _ancestor_ids_and_depth(message_id: str, max_steps: int = 50) -> tuple[list[str], int]:
    """Walk upward via MessageChain while guarding against cycles."""
    visited = {message_id}
    ancestors: list[str] = []
    current_id = message_id

    for _ in range(max_steps):
        link = db.session.query(MessageChain).filter_by(child_message_id=current_id).first()
        if not link:
            break
        if link.parent_message_id in visited:
            # Cycle guard
            break
        visited.add(link.parent_message_id)
        ancestors.append(link.parent_message_id)
        current_id = link.parent_message_id

    return ancestors, len(ancestors)


def create_chain_message(
    parent_public_id: object,
    raw_text: object,
    raw_mood: object,
    sender_session_hash: str,
    session_salt: str,
    max_length: int = 500,
    default_max_deliveries: int = 1,
    expiry_days: int = 30,
    max_depth: int = 10,
) -> tuple[Message, str]:
    """Create a pending inspired child message linked to an approved/delivered parent."""
    if not isinstance(parent_public_id, str) or not parent_public_id.strip():
        raise ValidationError("INVALID_MESSAGE_ID", "A valid parent_message_id is required.", 400)

    parent = (
        db.session.query(Message)
        .filter(
            Message.public_id == parent_public_id.strip(),
            Message.status.in_(("approved", "delivered")),
        )
        .first()
    )
    if not parent:
        raise ServiceError("MESSAGE_NOT_FOUND", "Parent message not found or not eligible for chaining.", 404)

    ancestors, depth = _ancestor_ids_and_depth(parent.id)
    if depth >= max_depth:
        raise ServiceError(
            "CHAIN_DEPTH_LIMIT",
            f"This kindness chain has reached the maximum depth of {max_depth}.",
            400,
        )

    child, reply_code = submit_message(
        raw_text=raw_text,
        raw_mood=raw_mood,
        sender_session_hash=sender_session_hash,
        max_length=max_length,
        default_max_deliveries=default_max_deliveries,
        expiry_days=expiry_days,
        session_salt=session_salt,
        is_bottle=False,
        auto_commit=False,
    )

    if child.id == parent.id or child.id in ancestors:
        db.session.rollback()
        raise ServiceError("CIRCULAR_CHAIN", "Circular message chain relationships are not allowed.", 400)

    link = MessageChain(parent_message_id=parent.id, child_message_id=child.id)
    db.session.add(link)
    record_activity_event("chain_created", {"mood": child.mood})
    db.session.commit()
    return child, reply_code


def link_existing_chain(parent_message_id: str, child_message_id: str, max_depth: int = 10) -> MessageChain:
    """Explicit helper validating cycle and depth invariants when linking two message IDs."""
    if parent_message_id == child_message_id:
        raise ServiceError("CIRCULAR_CHAIN", "A message cannot link to itself.", 400)

    ancestors, depth = _ancestor_ids_and_depth(parent_message_id)
    if child_message_id in ancestors:
        raise ServiceError("CIRCULAR_CHAIN", "Circular message chain relationships are not allowed.", 400)
    if depth >= max_depth:
        raise ServiceError("CHAIN_DEPTH_LIMIT", f"Maximum chain depth ({max_depth}) reached.", 400)

    link = MessageChain(parent_message_id=parent_message_id, child_message_id=child_message_id)
    db.session.add(link)
    db.session.commit()
    return link


def get_chain_for_message(public_id: str) -> dict:
    """Return the anonymized, approved-only kindness chain connected to public_id."""
    anchor = (
        db.session.query(Message)
        .filter(
            Message.public_id == public_id,
            Message.status.in_(("approved", "delivered")),
        )
        .first()
    )
    if not anchor:
        raise ServiceError("MESSAGE_NOT_FOUND", "Message not found.", 404)

    # Walk upward to the highest approved ancestor
    visited_up = {anchor.id}
    root = anchor
    while True:
        link = db.session.query(MessageChain).filter_by(child_message_id=root.id).first()
        if not link or link.parent_message_id in visited_up:
            break
        parent = (
            db.session.query(Message)
            .filter(
                Message.id == link.parent_message_id,
                Message.status.in_(("approved", "delivered")),
            )
            .first()
        )
        if not parent:
            break
        visited_up.add(parent.id)
        root = parent

    # BFS forward through approved/delivered descendants
    ordered_messages: list[tuple[Message, int]] = []
    queue = deque([(root, 0)])
    visited = {root.id}

    while queue:
        current, level = queue.popleft()
        ordered_messages.append((current, level))
        child_links = (
            db.session.query(MessageChain)
            .filter_by(parent_message_id=current.id)
            .order_by(MessageChain.created_at.asc())
            .all()
        )
        for cl in child_links:
            if cl.child_message_id in visited:
                continue
            child = (
                db.session.query(Message)
                .filter(
                    Message.id == cl.child_message_id,
                    Message.status.in_(("approved", "delivered")),
                )
                .first()
            )
            if child:
                visited.add(child.id)
                queue.append((child, level + 1))

    reaction_map = get_reaction_counts_map([m.id for m, _ in ordered_messages])
    nodes = []
    for msg, depth in ordered_messages:
        item = msg.to_public_dict(reaction_map.get(msg.id))
        item["depth"] = depth
        item["is_current"] = msg.public_id == anchor.public_id
        nodes.append(item)

    return {
        "anchor_public_id": anchor.public_id,
        "chain_length": len(nodes),
        "nodes": nodes,
    }
