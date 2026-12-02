"""
The examples are sent to the LLM as few-shot anchors and shown in Swagger, so
each one must match the schema it claims to illustrate.
"""
import pytest

from app.models import examples
from app.models.api_schemas import IncidentState
from app.models.clinical_assessment import ClinicalAssessment

SCENARIOS = ["TRAUMA", "ANAPHYLAXIS", "PEDIATRIC_SHOCK", "TACTICAL_IV_FAILURE"]


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_input_example_validates_as_incident_state(scenario):
    IncidentState.model_validate(getattr(examples, f"{scenario}_INPUT_EXAMPLE"))


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_assessment_example_validates_as_clinical_assessment(scenario):
    ClinicalAssessment.model_validate(getattr(examples, f"{scenario}_ASSESSMENT_EXAMPLE"))


def test_pediatric_example_triggers_weight_imputation():
    state = IncidentState.model_validate(examples.PEDIATRIC_SHOCK_INPUT_EXAMPLE)
    assert state.patient.estimated_weight_kg == 16.0
