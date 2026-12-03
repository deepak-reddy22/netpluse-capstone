from dataclasses import dataclass
from typing import Callable

from sqlalchemy.orm import Session, sessionmaker

from app.sagas.models import (
    AlertRule, OutboxEvent, ProbeSlot, ProvisionedNode, SagaExecution,
    SagaStepLog, StepReceipt,
)


class SagaStepError(Exception):
    pass


@dataclass(frozen=True)
class Step:
    name: str
    event_type: str
    forward: Callable[[Session, SagaExecution], dict]
    compensate: Callable[[Session, SagaExecution], dict]


def register_node(db: Session, saga: SagaExecution) -> dict:
    device_id = saga.payload_json["device_id"]
    if db.get(ProvisionedNode, device_id):
        raise SagaStepError(f"Device {device_id} is already registered")
    db.add(ProvisionedNode(device_id=device_id, saga_id=saga.saga_id,
                           ip_address=saga.payload_json["ip_address"], status="PROVISIONING"))
    return {"device_id": device_id}


def deactivate_node(db: Session, saga: SagaExecution) -> dict:
    node = db.get(ProvisionedNode, saga.payload_json["device_id"])
    if not node or node.saga_id != saga.saga_id:
        return {"no_op": True}
    node.status = "DEPROVISIONED"
    return {"device_id": node.device_id}


def assign_probe_slot(db: Session, saga: SagaExecution) -> dict:
    node = db.get(ProvisionedNode, saga.payload_json["device_id"])
    if not node or node.saga_id != saga.saga_id:
        raise SagaStepError("Cannot assign a probe to an unregistered node")
    db.add(ProbeSlot(device_id=node.device_id, saga_id=saga.saga_id, active=True))
    return {"device_id": node.device_id}


def release_probe_slot(db: Session, saga: SagaExecution) -> dict:
    slot = db.get(ProbeSlot, saga.payload_json["device_id"])
    if not slot or slot.saga_id != saga.saga_id or not slot.active:
        return {"no_op": True}
    slot.active = False
    return {"device_id": slot.device_id}


def enable_alert_rule(db: Session, saga: SagaExecution) -> dict:
    node = db.get(ProvisionedNode, saga.payload_json["device_id"])
    slot = db.get(ProbeSlot, saga.payload_json["device_id"])
    if not node or node.saga_id != saga.saga_id or not slot or not slot.active:
        raise SagaStepError("Cannot enable alerting without a probe slot")
    db.add(AlertRule(device_id=node.device_id, saga_id=saga.saga_id,
                     offline_threshold=saga.payload_json["offline_threshold"], enabled=True))
    node.status = "ACTIVE"
    return {"device_id": node.device_id}


def disable_alert_rule(db: Session, saga: SagaExecution) -> dict:
    rule = db.get(AlertRule, saga.payload_json["device_id"])
    if not rule or rule.saga_id != saga.saga_id or not rule.enabled:
        return {"no_op": True}
    rule.enabled = False
    return {"device_id": rule.device_id}


STEPS = (
    Step("register_node", "NodeRegistered", register_node, deactivate_node),
    Step("assign_probe_slot", "ProbeSlotAssigned", assign_probe_slot, release_probe_slot),
    Step("enable_alert_rule", "AlertRuleEnabled", enable_alert_rule, disable_alert_rule),
)


class StepExecutor:
    def __init__(self, sessions: sessionmaker):
        self.sessions = sessions

    def execute(self, saga_id: str, step: Step, direction: str, *,
                progress: int | None = None) -> dict:
        if direction not in {"FORWARD", "COMPENSATE"}:
            raise ValueError(f"Invalid step direction: {direction}")
        key = f"{saga_id}:{step.name}:{direction}"
        with self.sessions.begin() as db:
            saga = db.get(SagaExecution, saga_id, with_for_update=True)
            if saga is None:
                raise ValueError(f"Unknown saga: {saga_id}")
            receipt = db.get(StepReceipt, key)
            if receipt:
                if progress is not None:
                    saga.current_step = progress
                return receipt.result_json
            action = step.forward if direction == "FORWARD" else step.compensate
            result = action(db, saga)
            result_status = "NO_OP_COMPENSATED" if result.get("no_op") else "SUCCEEDED"
            db.add(StepReceipt(idempotency_key=key, result_json=result, status=result_status))
            db.add(SagaStepLog(saga_id=saga_id, step_name=step.name,
                               direction=direction, status=result_status))
            db.add(OutboxEvent(event_key=key, event_type=step.event_type if direction == "FORWARD"
                               else "StepCompensated", correlation_id=saga.correlation_id,
                               payload_json={"saga_id": saga_id, "step": step.name,
                                             "direction": direction, "result": result}))
            if progress is not None:
                saga.current_step = progress
            return result
