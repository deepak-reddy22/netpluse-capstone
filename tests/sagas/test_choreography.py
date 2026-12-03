from uuid import uuid4

from app.sagas.choreography import (
    EscalationFailed, EscalationNotified, IncidentOpened, IncidentService,
    InProcessEventBus, NotificationError, NotificationService, ProbeMarkedOffline,
)


def test_failed_notification_compensates_and_duplicate_is_ignored():
    bus = InProcessEventBus()
    incidents = IncidentService(bus)
    attempts = []

    def notify(event):
        attempts.append(event)
        raise NotificationError("webhook unavailable")

    NotificationService(bus, notify)
    correlation_id = uuid4()
    first = ProbeMarkedOffline(correlation_id=correlation_id, device_id="r1")
    bus.publish(first)
    assert len(attempts) == 3
    assert [type(event) for event in bus.events] == [
        ProbeMarkedOffline, IncidentOpened, EscalationFailed]
    assert all(event.correlation_id == correlation_id for event in bus.events)
    assert bus.events[1].causation_id == first.event_id
    assert bus.events[2].causation_id == bus.events[1].event_id
    incident_id = bus.events[1].incident_id
    assert incidents.incidents[incident_id]["status"] == "ESCALATION_UNDELIVERED"
    bus.publish(bus.events[2])
    assert len(incidents.incidents) == 1
    assert len(bus.events) == 4


def test_successful_notification():
    bus = InProcessEventBus()
    incidents = IncidentService(bus)
    notified = []
    NotificationService(bus, notified.append)
    bus.publish(ProbeMarkedOffline(correlation_id=uuid4(), device_id="r1"))
    assert len(notified) == 1
    assert isinstance(bus.events[-1], EscalationNotified)
    assert next(iter(incidents.incidents.values()))["status"] == "OPEN"
