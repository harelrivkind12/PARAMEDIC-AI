"""
Flag generation in Vitals (plan steps 2.1 and 2.6): canonical names, no flag
hiding another, and provider-reported flags surviving validation.
"""
from app.core.constants import Flag
from app.models.vitals import ClinicalFlag, Vitals


def names(vitals: Vitals) -> list[str]:
    return [f.name for f in vitals.clinical_flags]


def test_flag_values_match_the_names_used_in_guidelines():
    assert Flag.HYPOTENSION_DECOMPENSATED == "Hypotension (Decompensated)"
    assert Flag.LOW_GCS == "Severe Neurological Impairment (Low GCS)"


def test_critical_shock_index_does_not_hide_hypotension():
    flags = names(Vitals(heart_rate=135, systolic_bp=85))
    assert Flag.CRITICAL_SHOCK_INDEX in flags
    assert Flag.HYPOTENSION_DECOMPENSATED in flags


def test_shock_flags_do_not_hide_tachycardia():
    assert Flag.TACHYCARDIA in names(Vitals(heart_rate=135, systolic_bp=85))


def test_vfib_sets_cardiac_arrest_and_vfib_flags():
    flags = names(Vitals(ecg_rhythm="VFib"))
    assert Flag.CARDIAC_ARREST in flags
    assert Flag.VFIB in flags


def test_provider_flag_from_json_survives_validation():
    vitals = Vitals.model_validate({
        "heart_rate": 118,
        "clinical_flags": [{"name": "Angioedema", "severity": "Critical", "system": "Respiratory"}],
    })
    angioedema = [f for f in vitals.clinical_flags if f.name == "Angioedema"]
    assert len(angioedema) == 1
    assert angioedema[0].source == "provider"


def test_system_flags_are_recomputed_not_trusted_from_input():
    # A stale system flag passed in is dropped when the vitals no longer support it.
    vitals = Vitals(
        heart_rate=80,
        systolic_bp=120,
        clinical_flags=[ClinicalFlag(name=Flag.TACHYCARDIA, severity="High", system="Cardiovascular")],
    )
    assert Flag.TACHYCARDIA not in names(vitals)


def test_revalidation_does_not_duplicate_flags():
    vitals = Vitals.model_validate({
        "heart_rate": 135,
        "systolic_bp": 85,
        "clinical_flags": [{"name": "Active bleeding", "severity": "Critical", "system": "Cardiovascular"}],
    })
    again = Vitals.model_validate(vitals.model_dump())
    assert len(names(again)) == len(set(names(again)))
    assert "Active bleeding" in names(again)
