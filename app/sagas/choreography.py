import logging
from collections import defaultdict, deque
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Protocol
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class EventEnvelope(BaseModel):
    event_id: UUID = Field(default_factory=uuid4)
    correlation_id: UUID
    causation_id: UUID | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProbeMarkedOffline(EventEnvelope):
    device_id: str


class IncidentOpened(EventEnvelope):
    device_id: str
    incident_id: UUID


class EscalationNotified(EventEnvelope):
    incident_id: UUID


class EscalationFailed(EventEnvelope):
    incident_id: UUID
    reason: str


Handler = Callable[[EventEnvelope], None]


class EventBus(Protocol):
    def subscribe(self, event_type: type[EventEnvelope], handler: Handler) -> None: ...
    def publish(self, event: EventEnvelope) -> None: ...


class InProcessEventBus:
    def __init__(self) -> None:
        self.handlers: dict[type[EventEnvelope], list[Handler]] = defaultdict(list)
        self.queue: deque[EventEnvelope] = deque()
        self.events: list[EventEnvelope] = []
        self.dispatching = False

    def subscribe(self, event_type: type[EventEnvelope], handler: Handler) -> None:
        self.handlers[event_type].append(handler)

    def publish(self, event: EventEnvelope) -> None:
        self.queue.append(event)
        if self.dispatching:
            return
        self.dispatching = True
        try:
            while self.queue:
                current = self.queue[0]
                for handler in self.handlers[type(current)]:
                    handler(current)
                self.events.append(current)
                self.queue.popleft()
        finally:
            self.dispatching = False


class IncidentService:
    def __init__(self, bus: EventBus):
        self.bus = bus
        self.incidents: dict[UUID, dict[str, str]] = {}
        self.processed: set[UUID] = set()
        bus.subscribe(ProbeMarkedOffline, self.handle)
        bus.subscribe(EscalationFailed, self.handle)

    def handle(self, event: EventEnvelope) -> None:
        if event.event_id in self.processed:
            return
        if isinstance(event, ProbeMarkedOffline):
            incident_id = uuid4()
            self.incidents[incident_id] = {"device_id": event.device_id, "status": "OPEN"}
            self.bus.publish(IncidentOpened(correlation_id=event.correlation_id,
                                            causation_id=event.event_id,
                                            device_id=event.device_id, incident_id=incident_id))
        elif isinstance(event, EscalationFailed):
            if event.incident_id not in self.incidents:
                raise ValueError(f"Unknown incident: {event.incident_id}")
            self.incidents[event.incident_id]["status"] = "ESCALATION_UNDELIVERED"
        else:
            raise TypeError(f"Unexpected event: {type(event).__name__}")
        self.processed.add(event.event_id)


class NotificationError(Exception):
    """A notification failure that is safe to retry."""


class NotificationService:
    def __init__(self, bus: EventBus, notify: Callable[[IncidentOpened], None], *,
                 max_attempts: int = 3):
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least one")
        self.bus = bus
        self.notify = notify
        self.max_attempts = max_attempts
        self.processed: set[UUID] = set()
        bus.subscribe(IncidentOpened, self.handle)

    def handle(self, event: EventEnvelope) -> None:
        if not isinstance(event, IncidentOpened):
            raise TypeError(f"Unexpected event: {type(event).__name__}")
        if event.event_id in self.processed:
            return
        for attempt in range(self.max_attempts):
            try:
                self.notify(event)
            except NotificationError as exc:
                logger.warning("notification_failed: %s", exc, extra={
                    "correlation_id": str(event.correlation_id), "attempt": attempt + 1})
                if attempt + 1 == self.max_attempts:
                    self.bus.publish(EscalationFailed(correlation_id=event.correlation_id,
                                                       causation_id=event.event_id,
                                                       incident_id=event.incident_id, reason=str(exc)))
            else:
                self.bus.publish(EscalationNotified(correlation_id=event.correlation_id,
                                                    causation_id=event.event_id,
                                                    incident_id=event.incident_id))
                break
        self.processed.add(event.event_id)
