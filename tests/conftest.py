import copy
import os

# app.core.logger reads the settings at import time, and Settings requires an
# API key. Set a dummy one before anything from `app` is imported so the suite
# runs without a real OpenAI key. setdefault keeps a real key if one is set.
os.environ.setdefault("BA_OPENAI_API_KEY", "test-dummy-key")

import pytest
from fastapi.testclient import TestClient

from app.main import app, get_engine
from app.models.api_schemas import IncidentState
from app.models.clinical_assessment import ClinicalAssessment
from app.models.examples import (
    ANAPHYLAXIS_INPUT_EXAMPLE,
    PEDIATRIC_SHOCK_INPUT_EXAMPLE,
    TACTICAL_IV_FAILURE_INPUT_EXAMPLE,
    TRAUMA_ASSESSMENT_EXAMPLE,
    TRAUMA_INPUT_EXAMPLE,
)
from app.models.report import FieldReport


class FakeEngine:
    """Stands in for TriageEngine: returns a fixed assessment without calling OpenAI."""

    model_name = "fake-model"

    async def process_incident(self, incident: IncidentState) -> FieldReport:
        return FieldReport(
            incident_state=incident,
            ai_assessment=ClinicalAssessment.model_validate(TRAUMA_ASSESSMENT_EXAMPLE),
            provider_id="TEST_FAKE_ENGINE",
        )


@pytest.fixture
def fake_engine():
    return FakeEngine()


@pytest.fixture
def client(fake_engine):
    """
    A FastAPI TestClient whose engine is replaced by FakeEngine.
    Not used as a context manager, so the lifespan (which builds the real
    engine) does not run.
    """
    app.dependency_overrides[get_engine] = lambda: fake_engine
    yield TestClient(app)
    app.dependency_overrides.clear()


# Payloads are deep copies: tests mutate nested dicts (e.g. payload["patient"]["age"]),
# and a shallow copy would leak those changes into the shared examples.

@pytest.fixture
def trauma_payload():
    """Returns the adult massive hemorrhage scenario dictionary."""
    return copy.deepcopy(TRAUMA_INPUT_EXAMPLE)


@pytest.fixture
def pediatric_payload():
    """Returns the pediatric shock scenario dictionary."""
    return copy.deepcopy(PEDIATRIC_SHOCK_INPUT_EXAMPLE)


@pytest.fixture
def anaphylaxis_payload():
    """Returns the severe anaphylaxis scenario dictionary."""
    return copy.deepcopy(ANAPHYLAXIS_INPUT_EXAMPLE)


@pytest.fixture
def tactical_iv_payload():
    """Returns the tactical IV failure scenario dictionary."""
    return copy.deepcopy(TACTICAL_IV_FAILURE_INPUT_EXAMPLE)
