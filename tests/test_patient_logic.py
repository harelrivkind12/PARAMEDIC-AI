"""
Weight estimation in Patient.estimate_missing_weight (APLS for children,
BMI 22 from height for adults, 70 kg default).

These tests pin the current behavior. Step 2.8 of the fix plan changes the
adolescent rule and adds weight_imputed / weight_estimation_method.
"""
import pytest

from app.models.patient import Patient


def test_provided_weight_is_kept():
    assert Patient(age=4, estimated_weight_kg=20.0).estimated_weight_kg == 20.0


def test_infant_default_weight():
    assert Patient(age=0).estimated_weight_kg == 5.0


@pytest.mark.parametrize("age, expected", [(1, 10.0), (4, 16.0), (5, 18.0)])
def test_apls_ages_1_to_5(age, expected):
    # APLS: (age x 2) + 8
    assert Patient(age=age).estimated_weight_kg == expected


@pytest.mark.parametrize("age, expected", [(6, 25.0), (10, 37.0), (12, 43.0)])
def test_apls_ages_6_to_12(age, expected):
    # APLS: (age x 3) + 7
    assert Patient(age=age).estimated_weight_kg == expected


@pytest.mark.parametrize("age, expected", [(13, 46.0), (14, 49.0)])
def test_young_adolescent_extends_apls(age, expected):
    # Plan 2.8 (NEEDS_CLINICAL_REVIEW): (age x 3) + 7 up to age 14
    assert Patient(age=age).estimated_weight_kg == expected


def test_adolescent_default_weight():
    assert Patient(age=15).estimated_weight_kg == 50.0


def test_adolescent_with_height_uses_bmi_22():
    # 22 x 1.70^2 = 63.58 -> 63.6
    patient = Patient(age=16, height_cm=170.0)
    assert patient.estimated_weight_kg == 63.6
    assert patient.weight_estimation_method == "BMI"


# --- Imputation is recorded (plan 2.8) ----------------------------------------

def test_provided_weight_is_not_marked_imputed():
    patient = Patient(age=4, estimated_weight_kg=20.0)
    assert patient.weight_imputed is False
    assert patient.weight_estimation_method is None


@pytest.mark.parametrize("kwargs, method", [
    ({"age": 4}, "APLS"),
    ({"age": 10}, "APLS"),
    ({"age": 0}, "default"),
    ({"age": 15}, "default"),
    ({"age": 40}, "default"),
    ({"age": 40, "height_cm": 180.0}, "BMI"),
    ({}, "default"),
])
def test_estimated_weight_is_marked_with_method(kwargs, method):
    patient = Patient(**kwargs)
    assert patient.weight_imputed is True
    assert patient.weight_estimation_method == method


def test_adult_without_height_defaults_to_70kg():
    assert Patient(age=40).estimated_weight_kg == 70.0


def test_adult_with_height_uses_bmi_22():
    # 22 x 1.80^2 = 71.28 -> 71.3
    assert Patient(age=40, height_cm=180.0).estimated_weight_kg == 71.3


def test_unknown_age_with_height_uses_bmi_22():
    assert Patient(height_cm=160.0).estimated_weight_kg == 56.3


def test_no_age_height_or_weight_defaults_to_70kg():
    assert Patient().estimated_weight_kg == 70.0
