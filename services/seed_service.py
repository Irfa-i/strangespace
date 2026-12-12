"""Rich starter data seeder for fresh deployments (auto-runs only when DB is empty)."""

from __future__ import annotations

from datetime import timedelta

from models import BottleJourney, Message, MessageChain, ModerationLog, Reaction, db, utcnow
from services.message_matching_service import ensure_message_embedding
from services.message_service import generate_reply_retrieval_code, hash_reply_code, record_activity_event
from services.validation_service import validate_submission

# 36 curated starter notes across all 9 moods (4 per mood, including ocean bottles)
STARTER_MESSAGES: list[tuple[str, str, bool]] = [
    # Kindness (4)
    ("If today felt heavier than expected, remember you do not have to carry next week on tonight's shoulders. Rest is also progress.", "Kindness", False),
    ("To whoever needs to hear it: the version of you that kept going when nobody noticed deserves a quiet standing ovation.", "Kindness", False),
    ("Thank you to the stranger who held the elevator when my arms were full. Small kindnesses keep the world stitched together.", "Kindness", True),
    ("If you are waiting for a sign to forgive yourself for not knowing earlier what you only learned later — this is it.", "Kindness", False),

    # Happiness (4)
    ("May something unexpectedly gentle make you smile before tonight ends — a warm cup, a favorite song, or clear twilight.", "Happiness", True),
    ("Caught myself humming while making breakfast today and realized peace sometimes arrives without making a grand announcement.", "Happiness", False),
    ("Sunlight hitting dust motes in a quiet room feels like the universe slowing down just so you can breathe.", "Happiness", False),
    ("I hope your next good day arrives quietly and stays longer than you expected.", "Happiness", False),

    # Motivation (4)
    ("Six months from now, a problem keeping you awake tonight will just be a chapter about how resilient you became.", "Motivation", False),
    ("Start the messy draft. Play the out-of-tune chord. Being a beginner is proof that you are still curious and growing.", "Motivation", False),
    ("Do not confuse being tired with being defeated. Even stars need darkness to be seen.", "Motivation", True),
    ("You are allowed to outgrow goals you set when you were only trying to survive.", "Motivation", False),

    # Friendship (4)
    ("Make time this week to laugh until your stomach hurts with someone who makes silence feel comfortable.", "Friendship", False),
    ("Text that friend you have been meaning to check on. Nobody ever minds being remembered.", "Friendship", False),
    ("Good friends do not require you to be entertaining when your battery is at three percent. They just sit beside you.", "Friendship", True),
    ("Here is to the people who remember how you take your tea without ever making a show of it.", "Friendship", False),

    # Humour (4)
    ("I waved back enthusiastically at someone who was actually waving at the person behind me. Please tell me I can move to another planet now.", "Humour", False),
    ("My cat just stared intensely at an empty wall for four minutes straight, so either there is a ghost or she is contemplating taxes.", "Humour", False),
    ("Never trust a recipe that claims you can caramelize onions in five minutes. That is pure fiction.", "Humour", False),
    ("Went into the kitchen for water, opened the fridge, stared inside for ten seconds, and forgot my entire mission.", "Humour", True),

    # Loneliness (4)
    ("Even on the quietest nights, someone miles away is looking up at the exact same silver moon.", "Loneliness", True),
    ("Being alone in a crowded room is strange, yet somewhere out there someone would genuinely be glad you stayed.", "Loneliness", False),
    ("If tonight feels unusually silent, consider this note a lantern left lit on a windowsill just for you.", "Loneliness", False),
    ("Loneliness sometimes just means you have care waiting for the right place to land.", "Loneliness", False),

    # Random Thoughts (4)
    ("Isn't it strange that someone out there still remembers a kind thing you said years ago that you completely forgot?", "Random Thoughts", False),
    ("Why do our best ideas always show up in full cinematic detail right when we are trying to fall asleep?", "Random Thoughts", False),
    ("Every language has a different word for rain, yet the sound against a window means comfort everywhere.", "Random Thoughts", True),
    ("Somewhere right now, two complete strangers are listening to the exact same song for totally different reasons.", "Random Thoughts", False),

    # Life Advice (4)
    ("Drink a glass of water, unclench your jaw, drop your shoulders away from your ears, and take one slow breath.", "Life Advice", False),
    ("When making a hard choice, ask yourself which path you would respect yourself more for walking five years from now.", "Life Advice", False),
    ("Do not take criticism from anyone you would not go to for advice.", "Life Advice", False),
    ("Protect your mornings like they belong to your future self — because they do.", "Life Advice", True),

    # Unspoken Feelings (4)
    ("I stayed quiet when I should have said I was proud of you. So wherever you are tonight: I noticed how hard you tried.", "Unspoken Feelings", False),
    ("I wish I could tell an old friend that even though life drifted us apart, I still smile when a song reminds me of them.", "Unspoken Feelings", False),
    ("Sometimes I look calm on the outside only because I am still learning how to ask for help without feeling like a burden.", "Unspoken Feelings", False),
    ("If we never spoke again, I hope you still found the peace you were searching so quietly for.", "Unspoken Feelings", True),
]


def seed_starter_data(app, force: bool = False) -> int:
    """
    Populate starter approved messages, ocean bottles, kindness chains, and reactions
    when the database has no messages yet (or when forced via CLI).
    """
    if not force and db.session.query(Message.id).first() is not None:
        return 0

    now = utcnow()
    salt = app.config.get("SESSION_SALT", "seed-salt")
    expiry_days = int(app.config.get("MESSAGE_EXPIRY_DAYS", 30))
    created_msgs: list[Message] = []
    created_count = 0

    for idx, (text, mood, is_bottle) in enumerate(STARTER_MESSAGES):
        validated = validate_submission(text, mood)
        exists = db.session.query(Message.id).filter(Message.content_hash == validated.content_hash).first()
        if exists:
            continue

        code_hash = hash_reply_code(generate_reply_retrieval_code(), salt)
        msg = Message(
            message_text=validated.message_text,
            mood=validated.mood,
            status="approved",
            created_at=now - timedelta(hours=max(1, 48 - idx)),
            approved_at=now - timedelta(hours=max(1, 47 - idx)),
            expires_at=now + timedelta(days=expiry_days),
            delivery_count=0,
            max_deliveries=100,
            content_hash=validated.content_hash,
            sender_session_hash=f"starter-seed-session-{idx}",
            reply_code_hash=code_hash,
            is_bottle=is_bottle,
        )
        ensure_message_embedding(msg)
        db.session.add(msg)
        db.session.flush()

        if is_bottle:
            db.session.add(BottleJourney(message_id=msg.id, released_at=msg.created_at, status="floating"))

        db.session.add(
            ModerationLog(
                message_id=msg.id,
                moderation_status="approved",
                reason="Curated starter collection.",
                reviewed_at=msg.approved_at,
                moderation_method="seed",
            )
        )

        # Add subtle starter reaction counts on a subset of messages
        starter_reactions = ("heart", "sparkle") if idx % 2 == 0 else ("sunflower", "hug", "smile")
        for r_idx, r_type in enumerate(starter_reactions):
            if (idx + r_idx) % 2 == 0:
                db.session.add(
                    Reaction(
                        message_id=msg.id,
                        reaction_type=r_type,
                        anonymous_session_hash=f"starter-reactor-{idx}-{r_idx}",
                    )
                )

        record_activity_event("message_approved", {"mood": msg.mood, "is_bottle": is_bottle})
        created_msgs.append(msg)
        created_count += 1

    # Link two starter 3-note Kindness Chains so View Chain works immediately
    if len(created_msgs) >= 12:
        db.session.add(MessageChain(parent_message_id=created_msgs[0].id, child_message_id=created_msgs[1].id))
        db.session.add(MessageChain(parent_message_id=created_msgs[1].id, child_message_id=created_msgs[3].id))
        db.session.add(MessageChain(parent_message_id=created_msgs[8].id, child_message_id=created_msgs[10].id))
        record_activity_event("chain_created", {"mood": "Kindness"})

    db.session.commit()
    return created_count
