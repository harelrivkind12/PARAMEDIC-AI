"""
The prompt sent to the AI (plan step 2.7): a readable summary that keeps every
clinically relevant field, and shows zero values instead of hiding them.
"""
import copy

from app.agents.prompts import build_system_prompt, build_user_prompt
from app.models.api_schemas import IncidentState
from app.models.examples import TRAUMA_INPUT_EXAMPLE
from app.models.patient import Patient
from app.models.vitals import Vitals


def trauma_prompt() -> str:
    return build_user_prompt(IncidentState.model_validate(copy.deepcopy(TRAUMA_INPUT_EXAMPLE)))


def test_user_prompt_uses_the_readable_summary():
    prompt = trauma_prompt()
    assert "=== CURRENT VITALS ===" in prompt
    assert "[CRITICAL] Cardiovascular: Critical Shock Index" in prompt


def test_user_prompt_keeps_provider_flags_and_notes():
    prompt = trauma_prompt()
    assert "Active bleeding" in prompt
    assert "Blast Injury" in prompt


def test_user_prompt_includes_fields_the_summary_used_to_drop():
    state = IncidentState(
        patient=Patient(
            age=70,
            regular_medications=["Anticoagulants / Blood Thinners (e.g., Eliquis, Coumadin, Xarelto, Plavix)"],
        ),
        current_vitals=Vitals(heart_rate=80, temperature=35.8, pupils="Unequal", skin_perfusion="Pale"),
    )
    prompt = build_user_prompt(state)
    assert "Anticoagulants" in prompt
    assert "35.8" in prompt
    assert "Unequal" in prompt
    assert "Pale" in prompt


def test_zero_values_are_shown_not_replaced_with_dash():
    state = IncidentState(patient=Patient(age=0), current_vitals=Vitals(heart_rate=0, systolic_bp=0))
    prompt = build_user_prompt(state)
    assert "HR: 0 " in prompt
    assert "BP: 0/" in prompt
    assert "0y" in prompt


def test_estimated_weight_is_marked_in_prompt():
    state = IncidentState(patient=Patient(age=4), current_vitals=Vitals(heart_rate=110))
    assert "16.0kg (estimated, APLS)" in build_user_prompt(state)


def test_system_prompt_example_uses_the_same_summary_format():
    assert "=== CURRENT VITALS ===" in build_system_prompt()
