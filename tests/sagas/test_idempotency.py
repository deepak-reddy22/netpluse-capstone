from dataclasses import replace

import pytest
from sqlalchemy import select

from app.sagas.models import OutboxEvent, ProbeSlot, ProvisionedNode, SagaExecution, StepReceipt
from app.sagas.orchestrator import OnboardingPayload, TargetOnboardingSaga
from app.sagas.outbox import publish_pending
from app.sagas.steps import STEPS, StepExecutor


def test_duplicate_delivery_and_noop_compensation(sessions):
    saga_id = TargetOnboardingSaga(sessions).start(
        OnboardingPayload(device_id="r1", ip_address="192.0.2.1"))
    executor = StepExecutor(sessions)
    assert executor.execute(saga_id, STEPS[1], "FORWARD") == {"device_id": "r1"}
    assert executor.execute(saga_id, STEPS[1], "FORWARD") == {"device_id": "r1"}
    with sessions() as db:
        assert len(list(db.scalars(select(ProbeSlot)))) == 1
        assert len(list(db.scalars(select(OutboxEvent).where(
            OutboxEvent.event_type == "ProbeSlotAssigned")))) == 1

    with sessions.begin() as db:
        db.add(SagaExecution(saga_id="other", correlation_id="c", workflow_type="test",
                             status="RUNNING", current_step=0,
                             payload_json={"device_id": "missing"}))
    assert executor.execute("other", STEPS[1], "COMPENSATE") == {"no_op": True}
    assert executor.execute("other", STEPS[1], "COMPENSATE") == {"no_op": True}
    with sessions() as db:
        assert db.get(StepReceipt, "other:assign_probe_slot:COMPENSATE").status == "NO_OP_COMPENSATED"


def test_outbox_does_not_ack_failed_publish(sessions):
    TargetOnboardingSaga(sessions).start(OnboardingPayload(device_id="r1", ip_address="192.0.2.1"))

    def fail(*args):
        raise RuntimeError("publisher unavailable")

    with pytest.raises(RuntimeError):
        publish_pending(sessions, fail)
    with sessions() as db:
        assert all(event.published_at is None for event in db.scalars(select(OutboxEvent)))
    published = []
    assert publish_pending(sessions, lambda *args: published.append(args)) == 3
    assert publish_pending(sessions, lambda *args: published.append(args)) == 0
    assert len(published) == 3
    assert all(event[2]["correlation_id"] for event in published)


def test_failed_step_rolls_back_mutation_receipt_and_event(sessions):
    with sessions.begin() as db:
        db.add(SagaExecution(saga_id="test", correlation_id="c", workflow_type="test",
                             status="RUNNING", current_step=0,
                             payload_json={"device_id": "r1", "ip_address": "192.0.2.1"}))

    def fail_after_mutation(db, saga):
        STEPS[0].forward(db, saga)
        db.flush()
        raise RuntimeError("step failed")

    with pytest.raises(RuntimeError, match="step failed"):
        StepExecutor(sessions).execute("test", replace(STEPS[0], forward=fail_after_mutation),
                                       "FORWARD", progress=1)
    with sessions() as db:
        assert db.get(ProvisionedNode, "r1") is None
        assert db.get(StepReceipt, "test:register_node:FORWARD") is None
        assert db.scalar(select(OutboxEvent)) is None
        assert db.get(SagaExecution, "test").current_step == 0
