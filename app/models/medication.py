"""
Medication commands and the pharmacology guardrails that check them.

The guardrail is deliberately NOT a Pydantic validator on MedicationCommand:
the model is also the schema OpenAI fills in, and a validator there would make
a single unknown drug fail the whole response. Instead the engine calls
evaluate_medication() for every recommended drug after parsing.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field

from app.core.constants import PEDIATRIC_AGE_THRESHOLD, PROTOCOLS_FILE_PATH, TXA_WINDOW_MINUTES, Flag

if TYPE_CHECKING:
    from app.models.api_schemas import IncidentState


@lru_cache
def load_protocol_rules() -> dict[str, Any]:
    """
    Loads the medication_rules section of guidelines.json (read once, then cached).
    Callers must not modify the returned dict.
    """
    if not PROTOCOLS_FILE_PATH.exists():
        raise FileNotFoundError(f"Critical configuration missing: {PROTOCOLS_FILE_PATH} not found.")
    with open(PROTOCOLS_FILE_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("medication_rules", {})


class MedicationCommand(BaseModel):
    """
    A medication administration command as recommended by the AI.
    It is checked against the formulary and the patient by evaluate_medication().
    """
    name: str = Field(
        ...,
        description="The exact name of the medication from the approved formulary."
    )
    dose: float = Field(
        ...,
        gt=0,
        description="The numerical dose to be administered."
    )
    unit: str = Field(
        ...,
        description="Unit of measurement (e.g., mg, mcg, g, mEq, units)."
    )
    route: str = Field(
        ...,
        description="Route of administration (e.g., IV, IO, IM, IN, PO, SL, INH)."
    )
    special_instructions: str | None = Field(
        None,
        description="Specific deployment directives like push rates or dilutions."
    )


class BlockedMedication(BaseModel):
    """A medication the AI recommended that the guardrails removed, and why."""
    medication: MedicationCommand
    reason: str


# =============================================================================
# Patient context
# =============================================================================

# Chronic conditions (Patient.chronic_conditions) that count as active
# contraindication flags. "Past MI" maps to "Recent MI" on purpose: the history
# does not say how recent, so the guardrail takes the cautious reading.
CHRONIC_CONDITION_FLAGS: dict[str, Flag] = {
    "Heart Failure (CHF)": Flag.CHF,
    "COPD / Asthma": Flag.ASTHMA,
    "Past MI (History of Heart Attack)": Flag.RECENT_MI,
}


@dataclass(frozen=True)
class PatientContext:
    """Everything the guardrail needs to know about the patient."""
    age: int | None
    weight_kg: float | None
    active_flags: frozenset[str]
    allergies: frozenset[str]
    time_since_incident: int | None

    def has_flag(self, name: str) -> bool:
        return name.casefold() in {f.casefold() for f in self.active_flags}

    @property
    def is_pediatric(self) -> bool:
        return self.age is not None and self.age < PEDIATRIC_AGE_THRESHOLD


def build_patient_context(incident: IncidentState) -> PatientContext:
    flags = {f.name for f in incident.current_vitals.clinical_flags}

    # Children get the pediatric hypotension flag instead of the adult one;
    # drugs contraindicated in hypotension must still be blocked.
    if Flag.PEDIATRIC_HYPOTENSION in flags:
        flags.add(Flag.HYPOTENSION_DECOMPENSATED)

    for condition in incident.patient.chronic_conditions:
        if condition in CHRONIC_CONDITION_FLAGS:
            flags.add(CHRONIC_CONDITION_FLAGS[condition])

    if incident.time_since_incident is not None and incident.time_since_incident > TXA_WINDOW_MINUTES:
        flags.add(Flag.TXA_WINDOW_EXPIRED)

    return PatientContext(
        age=incident.patient.age,
        weight_kg=incident.patient.estimated_weight_kg,
        active_flags=frozenset(str(f) for f in flags),
        allergies=frozenset(incident.patient.allergies),
        time_since_incident=incident.time_since_incident,
    )


# =============================================================================
# Where each contraindication in guidelines.json can come from
# =============================================================================
# system   - computed from vitals, history or timing; absence means "not present".
# time     - computed from time_since_incident; unknown time is reported as unverified.
# allergy  - covered by the drug's allergy_classes check.
# provider - only known if the medic reports it as a clinical flag. When it is
#            not reported the drug is NOT blocked, but the output says the
#            contraindication could not be verified.
ContraindicationSource = Literal["system", "time", "allergy", "provider"]

CONTRAINDICATION_SOURCES: dict[str, ContraindicationSource] = {
    Flag.HYPOTENSION_DECOMPENSATED: "system",
    Flag.LOW_GCS: "system",
    Flag.BRADYCARDIA: "system",
    Flag.VFIB: "system",
    Flag.CHF: "system",
    Flag.RECENT_MI: "system",
    Flag.ASTHMA: "system",
    Flag.TXA_WINDOW_EXPIRED: "time",
    "True allergy": "allergy",
    Flag.ACTIVE_BLEEDING: "provider",
    Flag.SUSPECTED_TBI: "provider",
    Flag.SEVERE_TACHYCARDIA: "provider",
    Flag.PROLONGED_QT: "provider",
    Flag.HEART_BLOCK: "provider",
    Flag.HIGH_DEGREE_HEART_BLOCK: "provider",
    Flag.SEVERE_LIVER_DISEASE: "provider",
    Flag.RECENT_ED_MEDS: "provider",
    Flag.SEPTIC_SHOCK: "provider",
    Flag.HYPOVOLEMIA: "provider",
    Flag.HYPOVOLEMIC_SHOCK_UNCORRECTED: "provider",
    Flag.RECENT_TRAUMA: "provider",
}

# NEEDS_CLINICAL_REVIEW: drugs named in guidelines.json "protocols" that have no
# entry in the formulary. Adding them needs clinical dosing data, so they are
# listed here until a clinician decides to add them or drop them from the protocols.
PROTOCOL_DRUGS_NOT_IN_FORMULARY: frozenset[str] = frozenset({
    "Hartmann's Solution",
    "Diphenhydramine",
    "Diltiazem",
    "mannitol",
})


# =============================================================================
# The guardrail
# =============================================================================

# Mass units, expressed in mg
MASS_UNITS_IN_MG = {"g": 1000.0, "mg": 1.0, "mcg": 0.001}
# Rate units are already per kg; multiplying them by body weight is meaningless
RATE_UNITS = {"mcg/kg/min"}

_FLOAT_TOLERANCE = 1e-9


def _convert(dose: float, from_unit: str, to_unit: str) -> float | None:
    """Converts between mass units; returns None if the units are not convertible."""
    if from_unit == to_unit:
        return dose
    if from_unit in MASS_UNITS_IN_MG and to_unit in MASS_UNITS_IN_MG:
        return dose * MASS_UNITS_IN_MG[from_unit] / MASS_UNITS_IN_MG[to_unit]
    return None


def evaluate_medication(med: MedicationCommand, ctx: PatientContext, rules: dict[str, Any]) -> str | None:
    """
    Returns the reason this medication must be blocked for this patient, or None if it passes.
    Pure function: no I/O, no side effects.
    """
    rule = rules.get(med.name)
    if rule is None:
        return f"NOT IN FORMULARY: '{med.name}' is not an approved protocol medication."

    if med.route not in rule["allowed_routes"]:
        return (
            f"PROHIBITED ROUTE: {med.name} cannot be given via '{med.route}'. "
            f"Allowed routes: {rule['allowed_routes']}"
        )

    if med.unit not in rule["allowed_units"]:
        return (
            f"INVALID UNIT: '{med.unit}' is incorrect for {med.name}. "
            f"Allowed units: {rule['allowed_units']}"
        )

    allergy_hits = sorted(set(rule.get("allergy_classes", [])) & ctx.allergies)
    if allergy_hits:
        return f"ALLERGY: Cannot administer {med.name}; patient is allergic to {', '.join(allergy_hits)}."

    for contraindication in rule.get("contraindications_flags", []):
        if ctx.has_flag(contraindication):
            return (
                f"CONTRAINDICATION TRIGGERED: Cannot administer {med.name} "
                f"due to active clinical condition: '{contraindication}'."
            )

    if ctx.is_pediatric and not rule.get("is_pediatric_approved", False):
        return f"PROHIBITED MEDICATION: {med.name} is not approved for pediatric patients."

    max_unit = rule["max_dose_unit"]
    limit = rule["max_single_dose"]
    per_kg = rule.get("max_dose_per_kg")
    if ctx.is_pediatric and ctx.weight_kg and per_kg and med.unit not in RATE_UNITS:
        limit = min(limit, per_kg * ctx.weight_kg)

    dose_in_max_unit = _convert(med.dose, med.unit, max_unit)
    if dose_in_max_unit is None:
        return f"INVALID UNIT: cannot compare '{med.unit}' with the {med.name} limit in '{max_unit}'."

    if dose_in_max_unit > limit + _FLOAT_TOLERANCE:
        return (
            f"DOSAGE OVERLOAD: {med.dose:g} {med.unit} exceeds the maximum safe single dose "
            f"of {limit:g} {max_unit} for this patient."
        )

    return None


def unverified_contraindication_warnings(
    med: MedicationCommand, ctx: PatientContext, rules: dict[str, Any]
) -> list[str]:
    """Contraindications of this drug that nothing in the input can confirm or rule out."""
    rule = rules.get(med.name)
    if rule is None:
        return []

    warnings = []
    for contraindication in rule.get("contraindications_flags", []):
        source = CONTRAINDICATION_SOURCES.get(contraindication, "provider")
        unknown = (
            (source == "provider" and not ctx.has_flag(contraindication))
            or (source == "time" and ctx.time_since_incident is None)
        )
        if unknown:
            warnings.append(
                f"Contraindication '{contraindication}' for {med.name} could not be verified — confirm manually."
            )
    return warnings
