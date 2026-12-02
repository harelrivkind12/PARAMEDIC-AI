"""
TriageEngine end to end with a fake OpenAI client (plan steps 2.3, 2.8, 2.10):
whatever the AI recommends, unsafe medications never reach the provider.
"""
import asyncio
import copy
from types import SimpleNamespace

import pytest

from app.agents.triage_engine import TriageEngine
from app.models.api_schemas import IncidentState
from app.models.clinical_assessment import ClinicalAssessment
from app.models.examples import (
    PEDIATRIC_SHOCK_INPUT_EXAMPLE,
    TRAUMA_ASSESSMENT_EXAMPLE,
    TRAUMA_INPUT_EXAMPLE,
)


def engine_returning(assessment: ClinicalAssessment) -> TriageEngine:
    async def parse(**kwargs):
        message = SimpleNamespace(parsed=assessment)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    engine = TriageEngine()
    engine.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse)))
    return engine


def assessment_with(*medications) -> ClinicalAssessment:
    data = copy.deepcopy(TRAUMA_ASSESSMENT_EXAMPLE)
    data["recommended_medications"] = list(medications)
    return ClinicalAssessment.model_validate(data)


FENTANYL = {"name": "Fentanyl", "dose": 50, "unit": "mcg", "route": "IV"}
TXA = {"name": "Hexakapron (TXA)", "dose": 1, "unit": "g", "route": "IV"}
CEFTRIAXONE = {"name": "Ceftriaxone", "dose": 800, "unit": "mg", "route": "IV"}


@pytest.fixture
def trauma_incident():
    # HR 135 / SBP 85: Critical Shock Index and decompensated hypotension
    return IncidentState.model_validate(copy.deepcopy(TRAUMA_INPUT_EXAMPLE))


def test_contraindicated_drug_from_ai_is_removed_and_reported(trauma_incident):
    engine = engine_returning(assessment_with(FENTANYL, TXA))

    report = asyncio.run(engine.process_incident(trauma_incident))

    assert [m.name for m in report.ai_assessment.recommended_medications] == ["Hexakapron (TXA)"]
    assert [b.medication.name for b in report.blocked_medications] == ["Fentanyl"]
    assert "Hypotension (Decompensated)" in report.blocked_medications[0].reason
    assert any(w.startswith("SYSTEM SAFETY OVERRIDE") for w in report.ai_assessment.critical_warnings)


def test_drug_outside_formulary_is_blocked_not_an_error(trauma_incident):
    engine = engine_returning(assessment_with(CEFTRIAXONE))

    report = asyncio.run(engine.process_incident(trauma_incident))

    assert report.ai_assessment.recommended_medications == []
    assert [b.medication.name for b in report.blocked_medications] == ["Ceftriaxone"]


def test_unverifiable_contraindication_is_warned(trauma_incident):
    # The trauma example has no time_since_incident, so the TXA window is unknown.
    engine = engine_returning(assessment_with(TXA))

    report = asyncio.run(engine.process_incident(trauma_incident))

    assert any("could not be verified" in w for w in report.ai_assessment.critical_warnings)


def test_estimated_weight_is_warned():
    incident = IncidentState.model_validate(copy.deepcopy(PEDIATRIC_SHOCK_INPUT_EXAMPLE))
    engine = engine_returning(assessment_with())

    report = asyncio.run(engine.process_incident(incident))

    assert any("estimated" in w.lower() and "16" in w for w in report.ai_assessment.critical_warnings)


def test_measured_weight_is_not_warned(trauma_incident):
    engine = engine_returning(assessment_with())

    report = asyncio.run(engine.process_incident(trauma_incident))

    assert not any("estimated" in w.lower() for w in report.ai_assessment.critical_warnings)


def test_blocked_medications_are_not_part_of_the_ai_schema():
    # The engine fills this list; the model must never be asked to.
    assert "blocked_medications" not in ClinicalAssessment.model_json_schema()["properties"]
