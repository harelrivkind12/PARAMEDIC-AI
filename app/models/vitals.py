from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.constants import CRITICAL_GCS_THRESHOLD, SHOCK_INDEX_CRITICAL_THRESHOLD, Flag

Severity = Literal["Warning", "High", "Critical"]
BodySystem = Literal["Cardiovascular", "Respiratory", "Neurological", "General"]


class ClinicalFlag(BaseModel):
    """
     Represents a clinical alert or flag generated based on the patient's vital signs, indicating potential abnormalities or critical conditions.
    """
    name: str = Field(
        ...,
        description="The name of the clinical flag (e.g., 'Tachycardia', 'Hypoxia', 'Critical Shock Index')"
    )
    severity: Severity = Field(
        ...,
        description="Severity level of the abnormality for triage prioritization"
    )
    system: BodySystem = Field(
        ...,
        description="The physiological system associated with this flag"
    )
    source: Literal["system", "provider"] = Field(
        default="system",
        description=(
            "'system' flags are recomputed from the vitals on every validation; "
            "'provider' flags are findings reported by the medic and are always kept. "
            "Flags sent in a request without a source are treated as 'provider'."
        )
    )


class Vitals(BaseModel):
    """
    Model representing the physiological vital signs of the patient and analyzing clinical abnormalities in real-time.

    Flags here use ADULT thresholds. IncidentState knows the patient's age and
    re-evaluates the age-dependent flags (HR, RR, SBP) for children.
    """
    heart_rate: int | None = Field(default=None, ge=0, description="Heart rate in beats per minute")
    systolic_bp: int | None = Field(default=None, ge=0, description="Systolic blood pressure in mmHg")
    diastolic_bp: int | None = Field(default=None, ge=0, description="Diastolic blood pressure in mmHg")
    spo2: int | None = Field(default=None, ge=0, le=100, description="Oxygen saturation percentage")
    respiratory_rate: int | None = Field(default=None, ge=0, description="Respiratory rate in breaths per minute")
    gcs: int | None = Field(default=None, ge=3, le=15, description="Glasgow Coma Scale score")
    ecg_rhythm: Literal["NSR", "SB", "ST", "AFib", "VFib", "Asystole", "PEA", "VTach"] | None = Field(
        default="NSR", description="ECG rhythm classification")
    temperature: float | None = Field(default=None, ge=30.0, le=45.0, description="Body temperature in Celsius")
    skin_perfusion: Literal["Normal", "Pale", "Cyanotic", "Mottled"] | None = Field(
        default="Normal", description="Skin perfusion status based on clinical assessment")
    skin_moisture: Literal["Dry", "Normal", "Diaphoretic"] | None = Field(
        default="Normal", description="Skin moisture status based on clinical assessment")
    capillary_refill_delay: bool | None = Field(default=False, description="Capillary refill delay (True if >2 seconds)")
    pupils: Literal["Normal", "Pinpoint", "Dilated", "Unequal"] | None = Field(
        default="Normal", description="Pupil response status based on clinical assessment")


    # Computed fields
    shock_index: float | None = Field(default=None, ge=0.0, description="Computed Shock Index (HR / SBP)")
    clinical_flags: list[ClinicalFlag] = Field(
        default_factory=list,
        description="Clinical alerts: findings reported by the provider plus alerts generated automatically from the vitals"
    )

    @field_validator("clinical_flags", mode="before")
    @classmethod
    def mark_incoming_flags_as_provider(cls, value):
        """Flags arriving as raw data without a source were reported by the provider."""
        if isinstance(value, list):
            return [
                {**item, "source": "provider"} if isinstance(item, dict) and "source" not in item else item
                for item in value
            ]
        return value

    # --- Flag helpers (also used by IncidentState) ---

    def has_flag(self, name: str) -> bool:
        return any(f.name.casefold() == name.casefold() for f in self.clinical_flags)

    def add_system_flag(self, name: str, severity: Severity, system: BodySystem) -> None:
        """Adds a system flag unless a flag with the same name is already present."""
        if not self.has_flag(name):
            self.clinical_flags.append(ClinicalFlag(name=name, severity=severity, system=system))

    def remove_system_flags(self, *names: str) -> None:
        """Removes system flags with these names. Provider flags are never removed."""
        drop = {n.casefold() for n in names}
        self.clinical_flags = [
            f for f in self.clinical_flags
            if f.source == "provider" or f.name.casefold() not in drop
        ]

    @model_validator(mode='after')
    def evaluate_clinical_state(self) -> 'Vitals':
        """
        Runs physiological threshold checks and updates the list of clinical flags and computed metrics.
        System flags are rebuilt from scratch on every run; provider flags are kept.
        """
        provider_flags = [f for f in self.clinical_flags if f.source == "provider"]
        self.clinical_flags = []

        # 1. Shock Index
        if self.heart_rate is not None and self.systolic_bp is not None and self.systolic_bp > 0:
            self.shock_index = round(self.heart_rate / self.systolic_bp, 2)
            if self.shock_index >= SHOCK_INDEX_CRITICAL_THRESHOLD:
                self.add_system_flag(Flag.CRITICAL_SHOCK_INDEX, "Critical", "Cardiovascular")

        # 2. Blood pressure and perfusion
        if self.systolic_bp is not None and self.systolic_bp >= 90:
            if self.skin_perfusion == "Pale" and self.skin_moisture == "Diaphoretic":
                self.add_system_flag(Flag.COMPENSATED_SHOCK, "High", "Cardiovascular")
            elif self.capillary_refill_delay and self.heart_rate and self.heart_rate > 100:
                self.add_system_flag(Flag.POOR_PERFUSION, "High", "Cardiovascular")
        elif self.systolic_bp is not None and self.systolic_bp < 90:
            # Flagged alongside Critical Shock Index, never replaced by it:
            # medication contraindications key on this flag.
            self.add_system_flag(Flag.HYPOTENSION_DECOMPENSATED, "High", "Cardiovascular")

        # 3. Cardiac arrest rhythms and heart rate
        if self.ecg_rhythm in ["VFib", "Asystole", "PEA"]:
            self.add_system_flag(Flag.CARDIAC_ARREST, "Critical", "Cardiovascular")
            if self.ecg_rhythm == "VFib":
                self.add_system_flag(Flag.VFIB, "Critical", "Cardiovascular")
        elif self.heart_rate is not None:
            if self.heart_rate > 100:
                self.add_system_flag(Flag.TACHYCARDIA, "High" if self.heart_rate > 130 else "Warning", "Cardiovascular")
            elif self.heart_rate < 50:
                self.add_system_flag(Flag.BRADYCARDIA, "High" if self.heart_rate < 40 else "Warning", "Cardiovascular")

        # 4. Respiratory system (oxygen saturation and respiratory rate)
        if self.skin_perfusion == "Cyanotic":
            self.add_system_flag(Flag.CYANOSIS, "Critical", "Respiratory")
        elif self.spo2 is not None and self.spo2 < 94:
            self.add_system_flag(Flag.HYPOXIA, "Critical" if self.spo2 < 88 else "High", "Respiratory")

        if self.respiratory_rate is not None:
            if self.respiratory_rate > 24 or self.respiratory_rate < 8:
                self.add_system_flag(Flag.ABNORMAL_RR, "High", "Respiratory")

        # 5. Neurological status (GCS)
        if self.gcs is not None:
            if self.gcs <= CRITICAL_GCS_THRESHOLD:
                self.add_system_flag(Flag.LOW_GCS, "Critical", "Neurological")

            # Pinpoint pupils + low GCS + hypoventilation: classic opioid toxicity
            if self.pupils == "Pinpoint" and self.gcs < 15:
                if self.respiratory_rate is not None and self.respiratory_rate < 10:
                    self.add_system_flag(Flag.OPIOID_TOXICITY, "Critical", "Neurological")

        # 6. Temperature
        if self.temperature is not None:
            if self.temperature > 38.5:
                self.add_system_flag(Flag.FEVER, "Warning", "General")
            elif self.temperature < 35.0:
                self.add_system_flag(Flag.HYPOTHERMIA, "High" if self.temperature < 32.0 else "Warning", "General")

        # 7. Provider-reported findings, skipping names the system already raised
        for flag in provider_flags:
            if not self.has_flag(flag.name):
                self.clinical_flags.append(flag)

        return self
