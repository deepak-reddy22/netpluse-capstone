from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class SagaBase(DeclarativeBase):
    """Separate metadata keeps the experimental lab out of the main API schema."""


class SagaExecution(SagaBase):
    __tablename__ = "saga_executions"

    saga_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    correlation_id: Mapped[str] = mapped_column(String(128), index=True)
    workflow_type: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32))
    current_step: Mapped[int] = mapped_column(Integer, default=0)
    payload_json: Mapped[dict] = mapped_column(JSON)
    error_reason: Mapped[str | None] = mapped_column(Text)


class SagaStepLog(SagaBase):
    __tablename__ = "saga_step_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    saga_id: Mapped[str] = mapped_column(ForeignKey("saga_executions.saga_id"), index=True)
    step_name: Mapped[str] = mapped_column(String(64))
    direction: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class StepReceipt(SagaBase):
    __tablename__ = "saga_step_receipts"

    idempotency_key: Mapped[str] = mapped_column(String(160), primary_key=True)
    result_json: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(32))


class OutboxEvent(SagaBase):
    __tablename__ = "saga_outbox"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_key: Mapped[str] = mapped_column(String(200), unique=True)
    event_type: Mapped[str] = mapped_column(String(64))
    correlation_id: Mapped[str] = mapped_column(String(128))
    payload_json: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    published_at: Mapped[datetime | None] = mapped_column(DateTime)


class SagaDeadLetter(SagaBase):
    __tablename__ = "saga_dead_letters"

    id: Mapped[int] = mapped_column(primary_key=True)
    saga_id: Mapped[str] = mapped_column(ForeignKey("saga_executions.saga_id"), index=True)
    failed_step_index: Mapped[int] = mapped_column(Integer)
    traceback: Mapped[str] = mapped_column(Text)
    payload_json: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)


class ProvisionedNode(SagaBase):
    __tablename__ = "saga_nodes"

    device_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    saga_id: Mapped[str] = mapped_column(String(36), unique=True)
    ip_address: Mapped[str] = mapped_column(String(45))
    status: Mapped[str] = mapped_column(String(32))


class ProbeSlot(SagaBase):
    __tablename__ = "saga_probe_slots"

    device_id: Mapped[str] = mapped_column(ForeignKey("saga_nodes.device_id"), primary_key=True)
    saga_id: Mapped[str] = mapped_column(String(36), unique=True)
    active: Mapped[bool] = mapped_column(default=True)


class AlertRule(SagaBase):
    __tablename__ = "saga_alert_rules"

    device_id: Mapped[str] = mapped_column(ForeignKey("saga_nodes.device_id"), primary_key=True)
    saga_id: Mapped[str] = mapped_column(String(36), unique=True)
    offline_threshold: Mapped[int] = mapped_column(Integer)
    enabled: Mapped[bool] = mapped_column(default=True)
