from dataclasses import replace

from sqlalchemy import select

from app.sagas.models import (
    AlertRule, OutboxEvent, ProbeSlot, ProvisionedNode, SagaDeadLetter,
    SagaExecution, SagaStepLog,
)
from app.sagas.orchestrator import OnboardingPayload, TargetOnboardingSaga
from app.sagas.steps import STEPS, SagaStepError


def fail(db, saga):
    raise SagaStepError("simulated failure")


def test_happy_path(sessions):
    orchestrator = TargetOnboardingSaga(sessions)
    saga_id = orchestrator.start(OnboardingPayload(device_id="r1", ip_address="192.0.2.1"))
    with sessions() as db:
        assert db.get(SagaExecution, saga_id).status == "COMPLETED"
        assert db.get(ProvisionedNode, "r1").status == "ACTIVE"
        assert db.get(ProbeSlot, "r1").active
        assert db.get(AlertRule, "r1").enabled
        assert len(list(db.scalars(select(OutboxEvent)))) == 3
    orchestrator.run(saga_id)
    with sessions() as db:
        assert len(list(db.scalars(select(OutboxEvent)))) == 3


def test_failure_compensates_in_reverse_order(sessions):
    steps = (*STEPS[:2], replace(STEPS[2], forward=fail))
    saga_id = TargetOnboardingSaga(sessions, steps=steps).start(
        OnboardingPayload(device_id="r1", ip_address="192.0.2.1"))
    with sessions() as db:
        assert db.get(SagaExecution, saga_id).status == "ROLLED_BACK"
        assert not db.get(ProbeSlot, "r1").active
        assert db.get(ProvisionedNode, "r1").status == "DEPROVISIONED"
        logs = list(db.scalars(select(SagaStepLog).where(
            SagaStepLog.direction == "COMPENSATE").order_by(SagaStepLog.id)))
        assert [log.step_name for log in logs] == ["assign_probe_slot", "register_node"]


def test_compensation_retry_and_dead_letter_recovery(sessions):
    calls = []
    should_fail = [True]

    def release(db, saga):
        calls.append(1)
        if should_fail[0]:
            raise SagaStepError("simulated deadlock")
        return STEPS[1].compensate(db, saga)

    steps = (STEPS[0], replace(STEPS[1], compensate=release), replace(STEPS[2], forward=fail))
    delays = []
    orchestrator = TargetOnboardingSaga(sessions, steps=steps, sleep=delays.append, jitter=lambda: 0)
    saga_id = orchestrator.start(OnboardingPayload(device_id="r1", ip_address="192.0.2.1"))
    with sessions() as db:
        saga = db.get(SagaExecution, saga_id)
        letter = db.scalar(select(SagaDeadLetter))
        assert saga.status == "COMPENSATION_FAILED"
        assert saga.current_step == 2
        assert letter.failed_step_index == 1
        assert "simulated deadlock" in letter.traceback
        assert db.scalar(select(OutboxEvent).where(
            OutboxEvent.event_type == "SagaInterventionRequired")).payload_json["priority"] == "HIGH"
    assert len(calls) == 3
    assert delays == [0.1, 0.2]
    should_fail[0] = False
    orchestrator.resume_failed_compensation(saga_id)
    with sessions() as db:
        assert db.get(SagaExecution, saga_id).status == "ROLLED_BACK"
        assert db.scalar(select(SagaDeadLetter)).resolved_at is not None
        assert db.get(ProvisionedNode, "r1").status == "DEPROVISIONED"


def test_transient_compensation_failure_succeeds_on_third_attempt(sessions):
    calls = []

    def release(db, saga):
        calls.append(1)
        if len(calls) < 3:
            raise SagaStepError("temporary")
        return STEPS[1].compensate(db, saga)

    steps = (STEPS[0], replace(STEPS[1], compensate=release), replace(STEPS[2], forward=fail))
    orchestrator = TargetOnboardingSaga(sessions, steps=steps, sleep=lambda _: None)
    saga_id = orchestrator.start(OnboardingPayload(device_id="r1", ip_address="192.0.2.1"))
    with sessions() as db:
        assert db.get(SagaExecution, saga_id).status == "ROLLED_BACK"
        assert db.scalar(select(SagaDeadLetter)) is None
    assert len(calls) == 3
