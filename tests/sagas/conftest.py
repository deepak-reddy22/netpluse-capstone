import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.sagas.models import SagaBase


@pytest.fixture
def sessions(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'saga.db'}")
    SagaBase.metadata.create_all(engine)
    try:
        yield sessionmaker(engine)
    finally:
        engine.dispose()
