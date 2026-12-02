"""
Pharmacology guardrails (plan steps 2.2-2.5, 2.9, 2.10).

evaluate_medication returns the reason a medication is blocked, or None.
unverified_contraindication_warnings lists contraindications nothing in the
input can confirm or rule out.
"""
import pytest

from app.core.constants import Flag
from app.models.api_schemas import IncidentState
from app.models.medication import (
    CONTRAINDICATION_SOURCES,
    PROTOCOL_DRUGS_NOT_IN_FORMULARY,
    MedicationCommand,
    build_patient_context,
    evaluate_medication,
    load_protocol_rules,
    unverified_contraindication_warnings,
)
from app.models.patient import Patient
from app.models.vitals import Vitals

RULES = load_protocol_rules()


def ctx_for(age=30, weight=80.0, vitals=None, flags=(), chronic=(), allergies=(), minutes=30):
    vitals = dict(vitals or {"heart_rate": 90, "systolic_bp": 120, "gcs": 15})
    vitals["clinical_flags"] = [
        {"name": name, "severity": "High", "system": "General"} for name in flags
    ]
    incident = IncidentState.model_validate({
        "patient": {
            "age": age,
            "estimated_weight_kg": weight,
            "chronic_conditions": list(chronic),
            "allergies": list(allergies),
        },
        "current_vitals": vitals,
        "time_since_incident": minutes,
    })
    return build_patient_context(incident)


def med(name, dose, unit, route):
    return MedicationCommand(name=name, dose=dose, unit=unit, route=route)


def blocked(medication, ctx):
    return evaluate_medication(medication, ctx, RULES)


FENTANYL = med("Fentanyl", 50, "mcg", "IV")


# --- 2.2 contraindications now actually match --------------------------------

def test_fentanyl_blocked_in_hypotensive_shock():
    reason = blocked(FENTANYL, ctx_for(vitals={"heart_rate": 135, "systolic_bp": 85, "gcs": 15}))
    assert reason is not None
    assert Flag.HYPOTENSION_DECOMPENSATED in reason


def test_fentanyl_allowed_with_normal_vitals():
    assert blocked(FENTANYL, ctx_for()) is None


def test_fentanyl_blocked_in_child_with_pediatric_hypotension():
    # Children get the pediatric hypotension flag, not the adult one; it must still block.
    ctx = ctx_for(age=4, weight=None, vitals={"heart_rate": 150, "systolic_bp": 70, "gcs": 15})
    assert blocked(med("Fentanyl", 10, "mcg", "IV"), ctx) is not None


def test_ketamine_blocked_at_gcs_7():
    ctx = ctx_for(vitals={"heart_rate": 90, "systolic_bp": 120, "gcs": 7})
    assert blocked(med("Ketamine", 50, "mg", "IV"), ctx) is not None


def test_txa_blocked_after_200_minutes():
    assert blocked(med("Hexakapron (TXA)", 1, "g", "IV"), ctx_for(minutes=200)) is not None


def test_txa_allowed_inside_window():
    assert blocked(med("Hexakapron (TXA)", 1, "g", "IV"), ctx_for(minutes=60)) is None


def test_chf_history_becomes_an_active_flag():
    assert Flag.CHF in ctx_for(chronic=["Heart Failure (CHF)"]).active_flags


def test_provider_reported_flag_blocks():
    ctx = ctx_for(flags=["Severe Tachycardia"])
    assert blocked(med("Adrenaline (Epinephrine)", 0.3, "mg", "IM"), ctx) is not None


def test_provider_flag_matching_ignores_case():
    ctx = ctx_for(flags=["active BLEEDING"])
    assert blocked(med("Aspirin", 300, "mg", "PO"), ctx) is not None


# --- 2.3 guardrail separate from parsing --------------------------------------

def test_unknown_drug_can_be_parsed_and_is_blocked():
    unknown = MedicationCommand(name="Ceftriaxone", dose=800, unit="mg", route="IV")  # no exception
    assert "formulary" in blocked(unknown, ctx_for()).lower()


def test_wrong_route_blocked():
    assert blocked(med("Fentanyl", 50, "mcg", "PO"), ctx_for()) is not None


def test_wrong_unit_blocked():
    assert blocked(med("Fentanyl", 50, "mg", "IV"), ctx_for()) is not None


# --- 2.4 unit normalization ---------------------------------------------------

def test_txa_2_g_blocked():
    assert blocked(med("Hexakapron (TXA)", 2, "g", "IV"), ctx_for()) is not None


def test_txa_1_g_allowed():
    assert blocked(med("Hexakapron (TXA)", 1, "g", "IV"), ctx_for()) is None


def test_adrenaline_300_mcg_allowed():
    assert blocked(med("Adrenaline (Epinephrine)", 300, "mcg", "IM"), ctx_for()) is None


def test_adrenaline_2_mg_blocked():
    assert blocked(med("Adrenaline (Epinephrine)", 2, "mg", "IM"), ctx_for()) is not None


def test_rate_unit_compared_directly():
    child = ctx_for(age=4, weight=None)
    assert blocked(med("dopamine", 20, "mcg/kg/min", "IV"), child) is None
    assert blocked(med("dopamine", 25, "mcg/kg/min", "IV"), child) is not None


# --- Pediatric dosing ---------------------------------------------------------

def test_per_kg_ceiling_uses_estimated_weight_for_4_year_old():
    child = ctx_for(age=4, weight=None)  # APLS: 16 kg -> ketamine ceiling 3 mg/kg = 48 mg
    assert child.weight_kg == 16.0
    assert blocked(med("Ketamine", 48, "mg", "IV"), child) is None
    assert blocked(med("Ketamine", 50, "mg", "IV"), child) is not None


def test_aspirin_blocked_for_child():
    assert blocked(med("Aspirin", 100, "mg", "PO"), ctx_for(age=10, weight=None)) is not None


# --- 2.5 allergies ------------------------------------------------------------

def test_aspirin_blocked_for_nsaid_allergy():
    reason = blocked(med("Aspirin", 300, "mg", "PO"), ctx_for(allergies=["NSAIDs / Aspirin"]))
    assert reason is not None
    assert "allerg" in reason.lower()


def test_aspirin_allowed_without_allergy():
    assert blocked(med("Aspirin", 300, "mg", "PO"), ctx_for()) is None


# --- 2.9 contraindications nothing can verify --------------------------------

def test_unreported_provider_contraindication_produces_warning():
    warnings = unverified_contraindication_warnings(
        med("Adrenaline (Epinephrine)", 0.3, "mg", "IM"), ctx_for(), RULES
    )
    assert any("Severe Tachycardia" in w and "could not be verified" in w for w in warnings)


def test_txa_with_unknown_time_produces_warning():
    warnings = unverified_contraindication_warnings(
        med("Hexakapron (TXA)", 1, "g", "IV"), ctx_for(minutes=None), RULES
    )
    assert any(Flag.TXA_WINDOW_EXPIRED in w for w in warnings)


def test_every_contraindication_has_a_source():
    used = {f for rule in RULES.values() for f in rule.get("contraindications_flags", [])}
    assert used - set(CONTRAINDICATION_SOURCES) == set()


def test_every_drug_has_a_max_dose_unit_it_allows():
    for name, rule in RULES.items():
        assert rule["max_dose_unit"] in rule["allowed_units"], name


def test_lidocaine_not_pediatric_approved():
    assert RULES["Lidocaine"]["is_pediatric_approved"] is False


def test_every_protocol_drug_is_in_formulary_or_listed_for_review():
    import json
    from app.core.constants import PROTOCOLS_FILE_PATH

    protocols = json.loads(PROTOCOLS_FILE_PATH.read_text(encoding="utf-8"))["protocols"]
    names = {m["name"] for p in protocols for m in p.get("medications", [])}
    assert names - set(RULES) - set(PROTOCOL_DRUGS_NOT_IN_FORMULARY) == set()
