from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.sagas.models import OutboxEvent, utc_now


def publish_pending(sessions: sessionmaker, publish: Callable[[str, str, dict], None]) -> int:
    """Single-worker, at-least-once publisher; consumers must deduplicate event_key."""
    with sessions() as db:
        ids = list(db.scalars(select(OutboxEvent.id).where(
            OutboxEvent.published_at.is_(None)).order_by(OutboxEvent.id)))
    count = 0
    for event_id in ids:
        with sessions.begin() as db:
            event = db.get(OutboxEvent, event_id, with_for_update=True)
            if event is None or event.published_at is not None:
                continue
            publish(event.event_key, event.event_type,
                    {**event.payload_json, "correlation_id": event.correlation_id})
            event.published_at = utc_now()
            count += 1
    return count
