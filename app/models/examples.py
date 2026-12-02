"""
Few-shot examples for the Triage AI Engine.
These dictionaries are injected into the LLM system prompt to demonstrate
the expected input states and the rigorous, protocol-aligned outputs required.

Every *_INPUT_EXAMPLE must validate as an IncidentState and every
*_ASSESSMENT_EXAMPLE as a ClinicalAssessment (see tests/test_examples.py).

clinical_flags in the inputs hold only findings the provider observed. Flags the
system derives from vitals (hypotension, tachycardia, IV failure, ...) are
computed by the validators and are left out here.
"""

# =============================================================================
# SCENARIO 1: MASSIVE HEMORRHAGE (TRAUMA)
# =============================================================================

TRAUMA_INPUT_EXAMPLE = {
    "incident_type": "Combat/Kinetic",
    "patient": {
        "age": 25,
        "gender": "male",
        "estimated_weight_kg": 80.0
    },
    "current_vitals": {
        "heart_rate": 135,
        "systolic_bp": 85,
        "diastolic_bp": 40,
        "respiratory_rate": 28,
        "spo2": 95,
        "gcs": 13,
        "temperature": 35.8,
        "clinical_flags": [
            {"name": "Active bleeding", "severity": "Critical", "system": "Cardiovascular"},
            {"name": "Altered Mental Status", "severity": "High", "system": "Neurological"}
        ]
    },
    "free_text_notes": (
        "Mechanism: Blast Injury / Shrapnel. "
        "Chief complaint: Amputated right leg below knee, altered mental status."
    )
}

TRAUMA_ASSESSMENT_EXAMPLE = {
    "triage_level": "Red",
    "main_threat": "Exsanguination and decompensated hemorrhagic shock.",
    "recommended_actions": [
        {
            "action_category": "Circulation/Hemorrhage",
            "intervention": "Apply high-and-tight mechanical tourniquet to right lower extremity.",
            "urgency": "Immediate",
            "clinical_rationale": "Active bleeding from blast amputation must be controlled before any other intervention per MARCH protocol."
        },
        {
            "action_category": "Circulation/Hemorrhage",
            "intervention": "Establish large-bore IV or IO access.",
            "urgency": "High",
            "clinical_rationale": "Required for immediate administration of TXA and analgesic control."
        },
        {
            "action_category": "Exposure/Environment",
            "intervention": "Initiate active warming measures (blankets, heated fluids if available).",
            "urgency": "High",
            "clinical_rationale": "Patient temperature is 35.8C. Hypothermia exacerbates the lethal triad of trauma (coagulopathy)."
        }
    ],
    "recommended_medications": [
        {
            "name": "Hexakapron (TXA)",
            "dose": 1.0,
            "unit": "g",
            "route": "IV",
            "special_instructions": "Push slowly over 10 minutes. Administer ASAP within 3 hours of injury."
        },
        {
            "name": "Ketamine",
            "dose": 50.0,
            "unit": "mg",
            "route": "IV",
            "special_instructions": "Administer for pain control. Chosen over Fentanyl due to decompensated hypotension."
        }
    ],
    "critical_warnings": [
        "Fentanyl is CONTRAINDICATED due to active 'Hypotension (Decompensated)' flag.",
        "Maintain permissive hypotension (target SBP ~90mmHg or palpable radial pulse). Do not over-resuscitate with fluids to avoid popping clots."
    ],
    "confidence_score": 98
}

# =============================================================================
# SCENARIO 2: SEVERE ANAPHYLAXIS (MEDICAL)
# =============================================================================

ANAPHYLAXIS_INPUT_EXAMPLE = {
    "incident_type": "Civilian Emergency",
    "patient": {
        "age": 42,
        "gender": "female",
        "estimated_weight_kg": 65.0
    },
    "current_vitals": {
        "heart_rate": 118,
        "systolic_bp": 95,
        "diastolic_bp": 60,
        "respiratory_rate": 32,
        "spo2": 89,
        "gcs": 15,
        "temperature": 37.1,
        "clinical_flags": [
            {"name": "Respiratory distress", "severity": "High", "system": "Respiratory"},
            {"name": "Urticaria", "severity": "Warning", "system": "General"},
            {"name": "Wheezing", "severity": "High", "system": "Respiratory"},
            {"name": "Angioedema", "severity": "Critical", "system": "Respiratory"}
        ]
    },
    "free_text_notes": (
        "Mechanism: Medical Emergency. "
        "Chief complaint: Severe shortness of breath, facial swelling after bee sting."
    )
}

ANAPHYLAXIS_ASSESSMENT_EXAMPLE = {
    "triage_level": "Red",
    "main_threat": "Anaphylactic shock with impending airway compromise.",
    "recommended_actions": [
        {
            "action_category": "Airway",
            "intervention": "Position patient upright and apply high-flow oxygen via Non-Rebreather Mask (15 LPM).",
            "urgency": "Immediate",
            "clinical_rationale": "SpO2 is 89% with visible angioedema. Maximizing oxygenation is critical before potential airway loss."
        },
        {
            "action_category": "Circulation/Hemorrhage",
            "intervention": "Establish IV access.",
            "urgency": "High",
            "clinical_rationale": "Required for secondary fluid resuscitation and IV antihistamines/corticosteroids."
        },
        {
            "action_category": "Airway",
            "intervention": "Prepare advanced airway equipment (Intubation/Cricothyrotomy kit).",
            "urgency": "High",
            "clinical_rationale": "Facial swelling indicates high risk of rapid airway occlusion if epinephrine fails."
        }
    ],
    "recommended_medications": [
        {
            "name": "Adrenaline (Epinephrine)",
            "dose": 0.3,
            "unit": "mg",
            "route": "IM",
            "special_instructions": "Administer immediately into the anterolateral thigh. Do not delay for IV access. Repeat in 5-15 mins if no improvement."
        },
        {
            "name": "ventolin",
            "dose": 5.0,
            "unit": "mg",
            "route": "INH",
            "special_instructions": "Administer via nebulizer to treat severe bronchospasm and wheezing."
        },
        {
            "name": "solumedrol",
            "dose": 125.0,
            "unit": "mg",
            "route": "IV",
            "special_instructions": "Administer to prevent secondary/biphasic anaphylactic reactions."
        }
    ],
    "critical_warnings": [
        "Epinephrine is the absolute first-line treatment. DO NOT delay IM administration to establish IV access or administer secondary drugs."
    ],
    "confidence_score": 95
}

# =============================================================================
# SCENARIO 3: PEDIATRIC SHOCK (TESTING WEIGHT IMPUTATION & PEDIATRIC LIMITS)
# =============================================================================

PEDIATRIC_SHOCK_INPUT_EXAMPLE = {
    "incident_type": "Civilian Emergency",
    "patient": {
        "age": 4,
        "gender": "male",
        "estimated_weight_kg": None  # Intentionally left blank to trigger APLS imputation (4*2+8 = 16kg)
    },
    "current_vitals": {
        "heart_rate": 165,
        "systolic_bp": 68,
        "diastolic_bp": 35,
        "respiratory_rate": 45,
        "spo2": 92,
        "gcs": 11,
        "temperature": 40.1,
        "clinical_flags": [
            {"name": "Altered Mental Status", "severity": "High", "system": "Neurological"}
        ]
    },
    "free_text_notes": (
        "Mechanism: Medical / Suspected Sepsis. "
        "Chief complaint: Lethargic, extremely hot to touch, not responding to parents."
    )
}

PEDIATRIC_SHOCK_ASSESSMENT_EXAMPLE = {
    "triage_level": "Red",
    "main_threat": "Decompensated pediatric shock (likely septic) with critical hypotension.",
    "recommended_actions": [
        {
            "action_category": "Breathing",
            "intervention": "Administer high-flow oxygen via pediatric NRB mask.",
            "urgency": "High",
            "clinical_rationale": "High metabolic demand and poor perfusion require maximizing oxygen delivery."
        },
        {
            "action_category": "Circulation/Hemorrhage",
            "intervention": "Establish IV or IO access immediately. Administer Normal Saline fluid bolus 20ml/kg (320ml total for 16kg patient), pushed rapidly over 5-10 minutes.",
            "urgency": "Immediate",
            "clinical_rationale": "First-line treatment for pediatric shock is aggressive fluid resuscitation. Reassess lung sounds and BP after bolus."
        },
        {
            "action_category": "Medication",
            "intervention": "Ceftriaxone (Rocephin) 800 mg (50mg/kg for 16kg) IV/IO.",
            "urgency": "High",
            "clinical_rationale": "Administer early if sepsis is suspected. Not in the field formulary."
        }
    ],
    "recommended_medications": [],
    "critical_warnings": [
        "Patient weight was imputed as 16kg using APLS formula. Verify weight if possible.",
        "Monitor closely for signs of fluid overload (crackles in lungs) during rapid fluid bolus."
    ],
    "confidence_score": 96
}

# =============================================================================
# SCENARIO 4: TACTICAL MCI & IV FAILURE PROTOCOL
# =============================================================================

TACTICAL_IV_FAILURE_INPUT_EXAMPLE = {
    "incident_type": "Combat/Kinetic",
    "patient": {
        "age": 28,
        "gender": "male",
        "estimated_weight_kg": 85.0
    },
    "current_vitals": {
        "heart_rate": 140,
        "systolic_bp": 80,
        "diastolic_bp": 45,
        "respiratory_rate": 24,
        "spo2": 94,
        "gcs": 14,
        "temperature": 36.2
    },
    "vascular_access_established": None,
    "iv_attempts": 2,
    "free_text_notes": (
        "Scene NOT safe (Care Under Fire / Tactical Field Care). Mass casualty incident. "
        "Mechanism: Gunshot Wound (GSW) to abdomen. "
        "Chief complaint: Severe abdominal pain, pale, diaphoretic."
    )
}

TACTICAL_IV_FAILURE_ASSESSMENT_EXAMPLE = {
    "triage_level": "Red",
    "main_threat": "Non-compressible torso hemorrhage. Hemorrhagic shock.",
    "recommended_actions": [
        {
            "action_category": "Circulation/Hemorrhage",
            "intervention": "STOP IV attempts. Establish Humeral or Tibial Intraosseous (IO) access immediately.",
            "urgency": "Immediate",
            "clinical_rationale": "Protocol limits IV attempts to 2 in critical trauma to prevent treatment delay."
        },
        {
            "action_category": "Transport/Evacuation",
            "intervention": "Rapid evacuation to surgical facility.",
            "urgency": "Immediate",
            "clinical_rationale": "Non-compressible hemorrhage cannot be definitively treated in the field."
        }
    ],
    "recommended_medications": [
        {
            "name": "Hexakapron (TXA)",
            "dose": 1.0,
            "unit": "g",
            "route": "IO",
            "special_instructions": "Administer via IO once established. Flush IO line well."
        },
        {
            "name": "Ketamine",
            "dose": 50.0,
            "unit": "mg",
            "route": "IO",
            "special_instructions": "Analgesia of choice for hypotensive trauma patient."
        }
    ],
    "critical_warnings": [
        "SCENE IS NOT SAFE. Prioritize basic hemorrhage control and move to cover before advanced interventions.",
        "Do not delay evacuation for further access attempts."
    ],
    "confidence_score": 99
}
