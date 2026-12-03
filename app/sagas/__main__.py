import argparse
import json

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.sagas.models import SagaBase, SagaExecution
from app.sagas.orchestrator import OnboardingPayload, TargetOnboardingSaga


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the standalone NetPulse saga lab")
    parser.add_argument("--database-url", default="sqlite:///./netpulse_sagas.db",
                        help="SQLAlchemy URL; use the same URL for every command")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    start = commands.add_parser("start")
    start.add_argument("device_id")
    start.add_argument("ip_address")
    start.add_argument("--offline-threshold", type=int, default=3)
    start.add_argument("--correlation-id")
    resume = commands.add_parser("resume")
    resume.add_argument("saga_id")
    forward = commands.add_parser("continue")
    forward.add_argument("saga_id")
    status = commands.add_parser("status")
    status.add_argument("saga_id")
    args = parser.parse_args()
    engine = create_engine(args.database_url, pool_pre_ping=True)
    try:
        if args.command == "init":
            SagaBase.metadata.create_all(engine)
            print("Saga lab tables initialized")
            return
        sessions = sessionmaker(engine)
        saga = TargetOnboardingSaga(sessions)
        if args.command == "start":
            saga_id = saga.start(OnboardingPayload(device_id=args.device_id,
                                                   ip_address=args.ip_address,
                                                   offline_threshold=args.offline_threshold),
                                 correlation_id=args.correlation_id)
        else:
            saga_id = args.saga_id
            if args.command == "resume":
                saga.resume_failed_compensation(saga_id)
            elif args.command == "continue":
                saga.run(saga_id)
        with sessions() as db:
            execution = db.get(SagaExecution, saga_id)
            if execution is None:
                parser.error(f"Unknown saga: {saga_id}")
            print(json.dumps({"saga_id": saga_id, "status": execution.status,
                              "current_step": execution.current_step,
                              "error_reason": execution.error_reason}))
            if ((args.command == "start" and execution.status == "ROLLED_BACK")
                    or (args.command in {"start", "resume"}
                        and execution.status == "COMPENSATION_FAILED")):
                raise SystemExit(1)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
