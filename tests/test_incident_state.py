"""
Age-aware vital sign flags and scene protocol alerts in IncidentState
(plan step 2.6). Thresholds come from the age table in app.core.constants,
so these tests check the mechanism, not the clinical values themselves.
"""
from app.core.constants import Flag, min_systolic_bp_for_age, vital_limits_for_age
from app.models.api_schemas import IncidentState
from app.models.patient import Patient
from app.models.vitals import Vitals


def flags_for(age, **vitals) -> list[str]:
    state = IncidentState(patient=Patient(age=age), current_vitals=Vitals(**vitals))
    return [f.name for f in state.current_vitals.clinical_flags]


# --- Pediatric blood pressure -------------------------------------------------

def test_min_sbp_formula_for_a_4_year_old():
    assert min_systolic_bp_for_age(4) == 78  # 70 + 2 x age


def test_child_below_age_min_sbp_is_flagged_pediatric_hypotension():
    assert Flag.PEDIATRIC_HYPOTENSION in flags_for(4, heart_rate=110, systolic_bp=75)


def test_child_above_age_min_sbp_gets_no_hypotension_flag():
    flags = flags_for(4, heart_rate=110, systolic_bp=85)
    assert Flag.PEDIATRIC_HYPOTENSION not in flags
    assert Flag.HYPOTENSION_DECOMPENSATED not in flags  # adult SBP<90 rule must not apply


# --- Pediatric heart rate and respiratory rate --------------------------------

def test_child_hr_above_age_max_is_tachycardia():
    limits = vital_limits_for_age(4)
    assert Flag.TACHYCARDIA in flags_for(4, heart_rate=limits.hr_max + 1, systolic_bp=100)


def test_child_hr_at_age_max_is_not_tachycardia():
    limits = vital_limits_for_age(4)
    assert Flag.TACHYCARDIA not in flags_for(4, heart_rate=limits.hr_max, systolic_bp=100)


def test_infant_hr_below_age_min_is_bradycardia():
    limits = vital_limits_for_age(0)
    assert Flag.BRADYCARDIA in flags_for(0, heart_rate=limits.hr_min - 1, systolic_bp=90)


def test_child_rr_within_age_range_is_not_flagged():
    limits = vital_limits_for_age(1)
    assert Flag.ABNORMAL_RR not in flags_for(1, heart_rate=110, systolic_bp=100, respiratory_rate=limits.rr_max)


def test_adult_thresholds_apply_when_age_unknown():
    assert Flag.TACHYCARDIA in flags_for(None, heart_rate=101, systolic_bp=120)


# --- IV failure protocol ------------------------------------------------------

def test_iv_failure_protocol_trigger():
    state = IncidentState(
        patient=Patient(age=30),
        current_vitals=Vitals(heart_rate=90, systolic_bp=120),
        vascular_access_established=None,
        iv_attempts=2,
    )
    assert Flag.IV_FAILURE in [f.name for f in state.current_vitals.clinical_flags]


def test_no_iv_failure_when_access_established():
    state = IncidentState(
        patient=Patient(age=30),
        current_vitals=Vitals(heart_rate=90, systolic_bp=120),
        vascular_access_established="IV",
        iv_attempts=3,
    )
    assert Flag.IV_FAILURE not in [f.name for f in state.current_vitals.clinical_flags]
