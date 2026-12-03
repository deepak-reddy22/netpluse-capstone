import logging
import random
import time
import traceback
from collections.abc import Callable, Sequence
from uuid import uuid4

from pydantic import BaseModel, Field, IPvAnyAddress
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.sagas.models import OutboxEvent, SagaDeadLetter, SagaExecution, SagaStepLog, utc_now
from app.sagas.steps import STEPS, Step, StepExecutor

logger = logging.getLogger(__name__)


class OnboardingPayload(BaseModel):
    device_id: str = Field(min_length=1, max_length=255)
    ip_address: IPvAnyAddress
    offline_threshold: int = Field(default=3, ge=1)


class TargetOnboardingSaga:
    """Runs local simulated provisioning steps; use one worker per saga."""

    def __init__(self, sessions: sessionmaker, *, steps: Sequence[Step] = STEPS,
                 sleep: Callable[[float], None] = time.sleep,
                 jitter: Callable[[], float] = random.random):
        self.sessions = sessions
        self.steps = steps
        self.executor = StepExecutor(sessions)
        self.sleep = sleep
        self.jitter = jitter

    def start(self, payload: OnboardingPayload, *, correlation_id: str | None = None) -> str:
        saga_id = str(uuid4())
        with self.sessions.begin() as db:
            db.add(SagaExecution(saga_id=saga_id, correlation_id=correlation_id or saga_id,
                                 workflow_type="target_onboarding", status="PENDING",
                                 current_step=0, payload_json=payload.model_dump(mode="json")))
        self.run(saga_id)
        return saga_id

    def _state(self, saga_id: str) -> tuple[str, int, str]:
        with self.sessions() as db:
            saga = db.get(SagaExecution, saga_id)
            if not saga:
                raise ValueError(f"Unknown saga: {saga_id}")
            return saga.status, saga.current_step, saga.correlation_id

    def run(self, saga_id: str) -> None:
        state, _, correlation_id = self._state(saga_id)
        if state in {"COMPLETED", "ROLLED_BACK"}:
            return
        if state in {"COMPENSATING", "COMPENSATION_FAILED"}:
            raise ValueError("Use resume_failed_compensation for a saga being compensated")
        with self.sessions.begin() as db:
            db.get(SagaExecution, saga_id).status = "RUNNING"
        while True:
            _, index, _ = self._state(saga_id)
            if index == len(self.steps):
                with self.sessions.begin() as db:
                    db.get(SagaExecution, saga_id).status = "COMPLETED"
                logger.info("saga_completed", extra={"saga_id": saga_id, "correlation_id": correlation_id})
                return
            step = self.steps[index]
            try:
                self.executor.execute(saga_id, step, "FORWARD", progress=index + 1)
            except Exception as exc:
                logger.exception("saga_step_failed", extra={"saga_id": saga_id,
                                  "correlation_id": correlation_id, "step": step.name})
                with self.sessions.begin() as db:
                    saga = db.get(SagaExecution, saga_id)
                    saga.status = "COMPENSATING"
                    saga.error_reason = f"{type(exc).__name__}: {exc}"
                    db.add(SagaStepLog(saga_id=saga_id, step_name=step.name,
                                       direction="FORWARD", status="FAILED"))
                self._compensate(saga_id)
                return

    def _compensate(self, saga_id: str) -> None:
        while True:
            _, count, correlation_id = self._state(saga_id)
            if count == 0:
                with self.sessions.begin() as db:
                    saga = db.get(SagaExecution, saga_id)
                    saga.status = "ROLLED_BACK"
                    for letter in db.scalars(select(SagaDeadLetter).where(
                            SagaDeadLetter.saga_id == saga_id, SagaDeadLetter.resolved_at.is_(None))):
                        letter.resolved_at = utc_now()
                return
            index = count - 1
            step = self.steps[index]
            for attempt in range(3):
                try:
                    self.executor.execute(saga_id, step, "COMPENSATE", progress=index)
                    break
                except Exception:
                    details = traceback.format_exc()
                    logger.exception("saga_compensation_failed", extra={
                        "saga_id": saga_id, "correlation_id": correlation_id,
                        "step": step.name, "attempt": attempt + 1})
                    if attempt < 2:
                        self.sleep(0.1 * (2 ** attempt) + 0.1 * self.jitter())
                        continue
                    with self.sessions.begin() as db:
                        saga = db.get(SagaExecution, saga_id)
                        saga.status = "COMPENSATION_FAILED"
                        letter = SagaDeadLetter(saga_id=saga_id, failed_step_index=index,
                                                traceback=details, payload_json=saga.payload_json)
                        db.add(letter)
                        db.flush()
                        db.add(SagaStepLog(saga_id=saga_id, step_name=step.name,
                                           direction="COMPENSATE", status="FAILED"))
                        db.add(OutboxEvent(event_key=f"{saga_id}:intervention:{letter.id}",
                                           event_type="SagaInterventionRequired",
                                           correlation_id=correlation_id,
                                           payload_json={"saga_id": saga_id,
                                                         "failed_step_index": index,
                                                         "priority": "HIGH"}))
                    return

    def resume_failed_compensation(self, saga_id: str) -> None:
        status, _, _ = self._state(saga_id)
        if status not in {"COMPENSATION_FAILED", "COMPENSATING"}:
            raise ValueError(f"Cannot resume compensation in state {status}")
        with self.sessions.begin() as db:
            db.get(SagaExecution, saga_id).status = "COMPENSATING"
        self._compensate(saga_id)
