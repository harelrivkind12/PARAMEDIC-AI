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


def test_adolescent_default_weight():
    assert Patient(age=15).estimated_weight_kg == 50.0


def test_adult_without_height_defaults_to_70kg():
    assert Patient(age=40).estimated_weight_kg == 70.0


def test_adult_with_height_uses_bmi_22():
    # 22 x 1.80^2 = 71.28 -> 71.3
    assert Patient(age=40, height_cm=180.0).estimated_weight_kg == 71.3


def test_unknown_age_with_height_uses_bmi_22():
    assert Patient(height_cm=160.0).estimated_weight_kg == 56.3


def test_no_age_height_or_weight_defaults_to_70kg():
    assert Patient().estimated_weight_kg == 70.0
