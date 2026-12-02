from pydantic import BaseModel, Field, model_validator, ConfigDict
from typing import Literal

# --- Local Constants ---
from app.core.constants import Flag, min_systolic_bp_for_age, vital_limits_for_age

# --- Local Models ---
from .patient import Patient
from .vitals import Vitals

# --- Example Data for Swagger UI ---
from app.models.examples import TRAUMA_INPUT_EXAMPLE

class IncidentState(BaseModel):
    """
    Represents the current state of a trauma incident, including patient information, 
    vital signs, and any relevant medical conditions.
    """
    patient: Patient = Field(
        ...,
        description="Detailed information about the patient involved in the trauma incident."
    )

    current_vitals: Vitals = Field(
        ...,
        description="Current vital signs of the patient, crucial for assessing their condition and guiding treatment decisions."
    )

    baseline_vitals: Vitals | None = Field(
        default=None,
        description="Initial vital signs recorded upon first patient contact (optional)."
    )
    
    administered_treatments: list[str] = Field(
        default_factory=list,
        description="Chronological list of treatments already administered (e.g., 'Ketamine 50mg IV at 14:05')."
    )
    
    # Additional fields
    incident_type: str | None = Field(
        default=None,
        description="Type of incident (e.g., MVA, fall, stab wound, crush, chest pain)."
    )
    time_since_incident: int | None = Field(
        default=None, ge=0, 
        description="Time in minutes since the incident occurred, important for prioritizing interventions."
    )
    free_text_notes: str | None = Field(
        default=None, 
        description="Any additional free-text notes or observations about the incident or patient condition."
    )

    vascular_access_established: Literal["IV", "IO", None] = Field(
        default=None, 
        description="Indicates whether vascular access has been established and the type of access (IV or IO)."
    )
    iv_attempts: int = Field(
        default=0, ge=0, 
        description="Number of attempts made to establish IV access."
    )

    @model_validator(mode='after')
    def validate_incident_context(self) -> 'IncidentState':
        """
        Cross-references patient demographics (like age) with current vitals and 
        scene protocols (like IV attempts) to refine clinical alerts.
        """
        age = self.patient.age

        # 1. Age-specific vital sign thresholds (Vitals itself only knows adult ones)
        if age is not None and age < 18:
            for vitals in (self.current_vitals, self.baseline_vitals):
                if vitals is not None:
                    self._apply_pediatric_thresholds(vitals, age)

        # 2. Vascular Access Protocol (ALS Rule)
        # If there is no venous access but there have been 2 or more attempts - a protocol alert is raised.
        if self.vascular_access_established is None and self.iv_attempts >= 2:
            self.current_vitals.add_system_flag(Flag.IV_FAILURE, "High", "General")

        return self

    @staticmethod
    def _apply_pediatric_thresholds(vitals: Vitals, age: int) -> None:
        """Replaces the adult HR, RR and SBP flags with ones based on the age-group table."""
        limits = vital_limits_for_age(age)
        vitals.remove_system_flags(
            Flag.TACHYCARDIA, Flag.BRADYCARDIA, Flag.ABNORMAL_RR,
            Flag.HYPOTENSION_DECOMPENSATED, Flag.PEDIATRIC_HYPOTENSION,
        )

        in_arrest = vitals.has_flag(Flag.CARDIAC_ARREST)
        if vitals.heart_rate is not None and not in_arrest:
            if vitals.heart_rate > limits.hr_max:
                vitals.add_system_flag(Flag.TACHYCARDIA, "High", "Cardiovascular")
            elif vitals.heart_rate < limits.hr_min:
                vitals.add_system_flag(Flag.BRADYCARDIA, "High", "Cardiovascular")

        if vitals.respiratory_rate is not None:
            if not limits.rr_min <= vitals.respiratory_rate <= limits.rr_max:
                vitals.add_system_flag(Flag.ABNORMAL_RR, "High", "Respiratory")

        if vitals.systolic_bp is not None and vitals.systolic_bp < min_systolic_bp_for_age(age):
            vitals.add_system_flag(Flag.PEDIATRIC_HYPOTENSION, "Critical", "Cardiovascular")

    # ---------------------------------------------------------
    # AI PROMPT BUILDERS 
    # ---------------------------------------------------------

    def to_ai_summary(self) -> str:
        """
        Generates the prompt body sent to the AI.
        Each section is built by a dedicated private helper for testability.
        """
        summary = []
        
        summary.extend(self._build_patient_block())
        summary.extend(self._build_incident_block())
        summary.extend(self._build_treatments_history_block())
        summary.extend(self._build_vitals_block())
        
        alarms = self._build_actionable_alerts()
        if alarms:
            summary.append("\n=== [ACTIONABLE ALERTS] ===")
            summary.extend(alarms)
        else:
            summary.append("\n=== [ACTIONABLE ALERTS] ===")
            summary.append("No critical alerts detected.")
            
        if self.free_text_notes:
            summary.append("\n=== FIELD NOTES ===")
            summary.append(self.free_text_notes)

        return "\n".join(summary)

    # --- Private Helpers ---

    def _build_patient_block(self) -> list[str]:
        p = self.patient
        block = ["=== PATIENT ==="]
        age_str = f"{p.age}y" if p.age is not None else "Unknown Age"
        gender_str = p.gender.value if p.gender else "unknown"
        if p.estimated_weight_kg is None:
            weight_str = "Unknown Weight"
        elif p.weight_imputed:
            weight_str = f"{p.estimated_weight_kg}kg (estimated, {p.weight_estimation_method})"
        else:
            weight_str = f"{p.estimated_weight_kg}kg"
        if p.height_cm is not None:
            weight_str += f", {p.height_cm}cm"

        block.append(f"{age_str}, {gender_str}, {weight_str}")
        block.append(f"Allergies: {', '.join(p.allergies) if p.allergies else 'None known'}")
        block.append(f"History: {', '.join(p.chronic_conditions) if p.chronic_conditions else 'None known'}")
        block.append(f"Regular medications: {', '.join(p.regular_medications) if p.regular_medications else 'None known'}")
        return block

    def _build_incident_block(self) -> list[str]:
        block = ["\n=== SCENE & INCIDENT ==="]
        block.append(f"Type: {self.incident_type or 'Unknown'}")
        time_str = f"{self.time_since_incident} minutes ago" if self.time_since_incident is not None else "Unknown"
        block.append(f"Time since incident: {time_str}")
        return block

    def _build_treatments_history_block(self) -> list[str]:
        block = []
        if self.administered_treatments:
            block.append("\n=== ADMINISTERED TREATMENTS (HISTORY) ===")
            for treatment in self.administered_treatments:
                block.append(f"- {treatment}")
        return block

    @staticmethod
    def _vitals_lines(v: Vitals) -> list[str]:
        def fmt(value):
            # 0 is a real reading (e.g. HR 0 in arrest), only None is missing
            return '-' if value is None else value

        lines = [
            f"HR: {fmt(v.heart_rate)} | BP: {fmt(v.systolic_bp)}/{fmt(v.diastolic_bp)} | "
            f"SpO2: {fmt(v.spo2)}% | RR: {fmt(v.respiratory_rate)} | GCS: {fmt(v.gcs)} | "
            f"Temp: {fmt(v.temperature)}C | Shock Index: {fmt(v.shock_index)}"
        ]
        if v.ecg_rhythm:
            lines.append(f"ECG Rhythm: {v.ecg_rhythm}")
        lines.append(
            f"Skin: {fmt(v.skin_perfusion)}, {fmt(v.skin_moisture)} | "
            f"Cap refill delayed: {'Yes' if v.capillary_refill_delay else 'No'} | Pupils: {fmt(v.pupils)}"
        )
        return lines

    def _build_vitals_block(self) -> list[str]:
        block = []
        # Baseline (if exists)
        if self.baseline_vitals:
            block.append("\n=== BASELINE VITALS (INITIAL) ===")
            block.extend(self._vitals_lines(self.baseline_vitals))

        # Current
        block.append("\n=== CURRENT VITALS ===")
        block.extend(self._vitals_lines(self.current_vitals))
        block.append(f"Vascular Access: {self.vascular_access_established or 'None'} ({self.iv_attempts} attempts made)")
        return block

    def _build_actionable_alerts(self) -> list[str]:
        alerts = []
        if self.current_vitals.clinical_flags:
            for flag in self.current_vitals.clinical_flags:
                alerts.append(f"[{flag.severity.upper()}] {flag.system}: {flag.name}")
        return alerts
    
    # ---------------------------------------------------------
    # Swagger UI Configuration 
    # ---------------------------------------------------------
    model_config = ConfigDict(
        json_schema_extra={
            "example": TRAUMA_INPUT_EXAMPLE
        }
    )