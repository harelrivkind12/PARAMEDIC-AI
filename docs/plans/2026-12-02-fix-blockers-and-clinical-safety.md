# תוכנית תיקון: באגים חוסמים (א׳) וחולשות בטיחות קליניות (ב׳)

> גרסה 2 (2026-12-02). עודכנה אחרי בדיקה מול הקוד. השינויים מגרסה 1 מסומנים ב־**[עדכון]**.

## הקשר
בניתוח של PARAMEDIC-AI נמצא שהפרויקט לא עולה בכלל: יש שגיאות תחביר, imports שבורים ו־requirements בקידוד UTF-16. נמצא גם ששכבת ה־guardrails התרופתית לא חוסמת שום contraindication.
התוכנית הזו מתמקדת **רק** בתיקון הליקויים האלה. שיפורי AI, אבטחה, CI ו־fallback לא נכללים בה.
**המטרה:** השרת עולה, הטסטים עוברים בלי מפתח OpenAI, וה־guardrails חוסמים בפועל תרופות מסוכנות.

**כללי עבודה:**
- העבודה נעשית בענף `claude/wizardly-fermat-p4cuoi`, שנוצר מ־`main`. **[עדכון]**
- את ה־commits וה־push מבצע המשתמש. Claude מכין את השינויים ומציע הודעת commit לכל שלב. **[עדכון]**
- ערכים קליניים (ספים, מינונים, contraindications) לא נקבעים על ידי Claude. הם מסומנים לבדיקה רפואית, והטסטים קוראים אותם מהקבועים ולא מקודדים אותם מחדש. **[עדכון]**

---

## שלב 1: באגים חוסמים (חלק א׳)

**1.1 שינויי שמות קבצים (`git mv`)**
- `app/agents/promts.py` → `app/agents/prompts.py`
- `app/models/madication.py` → `app/models/medication.py`
- `tests/confest.py` → `tests/conftest.py`
- מחיקת `app/agents/extraction.py` (ריק)

**1.2 `app/main.py`**
- שורה 32: הוספת הפסיק החסר. שורה 48: תיקון ההזחה של `except RateLimitError`.
- יצירת ה־engine ב־`lifespan` ושמירה ב־`app.state`, עם dependency `get_engine()`, כדי שהטסטים יוכלו לעשות `app.dependency_overrides[get_engine] = FakeEngine`.
- `/health` ישתמש ב־`get_settings().model_name`.
- `uvicorn.run("app.main:app", ...)`.
- הוספת `except AuthenticationError`, שמחזיר 503 עם הודעה ברורה.

**1.3 `app/agents/triage_engine.py`**
- import מ־`app.agents.prompts` (היום הוא מ־`app.core.prompts`, שלא קיים).
- מעבר מ־`client.beta.chat.completions.parse` ל־`client.chat.completions.parse`, ומ־`max_tokens` ל־`max_completion_tokens`. **[עדכון]** זה ניקוי ולא חוסם: ב־openai 2.37.0 `client.beta.chat` עדיין קיים.

**1.4 `app/agents/prompts.py`**
- הוספת ה־imports החסרים: `json`, `load_protocol_rules` מ־`app.models.medication`, `TRAUMA_INPUT_EXAMPLE` ו־`TRAUMA_ASSESSMENT_EXAMPLE` מ־`app.models.examples`, ו־`IncidentState`.

**1.5 `app/models/clinical_assessment.py`**
- import מ־`.medication`.
- הוספת `recommended_medications: list[MedicationCommand] = Field(default_factory=list, ...)`.

**1.6 `app/models/api_schemas.py`**
- import מ־`app.models.examples` עם `TRAUMA_INPUT_EXAMPLE` (במקום `INCIDENT_STATE_EXAMPLE` מ־`app.core.examples`, ששניהם לא קיימים).

**1.7 `app/models/examples.py`**: התאמת כל 4 התרחישים לסכמה
- `dbp` → `diastolic_bp`. מחיקת `scene`, `incident_id` ו־`timestamp`. ערך `incident_type` עובר לשדה העליון.
- `gender` באותיות קטנות. `mechanism_of_injury` ו־`chief_complaint` עוברים ל־`free_text_notes`, כי השדות לא קיימים ב־`Patient`.
- הסרת `etco2` ו־`pain_scale` (לא קיימים).
- `clinical_flags` של מחרוזות: ממצאים שהמערכת מחשבת בעצמה (Hypotension, Tachycardia, Pediatric Hypotension, IV FAILURE) יוסרו. ממצאים קליניים של המטפל (Active bleeding, Angioedema וכו׳) יומרו לאובייקטי `ClinicalFlag`. עד שלב 2.6 ה־validator ימחק אותם, ואחריו הם יישמרו.
- דוגמאות הפלט: קטגוריות רק מתוך ה־Literal (`Airway`, `Breathing`, `Circulation/Hemorrhage`, `Transport/Evacuation`...), routes בודדים (`IV`, לא `IV/IO`), ושמות תרופות רק מהפורמולרי. Normal Saline ו־Ceftriaxone יוסרו מ־`recommended_medications` ויעברו ל־`recommended_actions`.
- כל `ClinicalAssessment` לדוגמה חייב לעבור ולידציה.

**1.8 תלויות וקונפיגורציה**
- `requirements.txt` ייכתב מחדש ב־UTF-8, עם התלויות בשימוש בלבד: `fastapi`, `uvicorn`, `pydantic`, `pydantic-settings`, `openai`, `httpx`, `pytest`. בלי langchain.
- `.env.example`: `BA_OPENAI_API_KEY=...`, `BA_MODEL_NAME=gpt-4o`, `BA_DEBUG=false`.
- `config.py`: `debug: bool = False`.
- `.gitignore`: הוספת `.pytest_cache/`.

**1.9 טסטים**
- `conftest.py`: `from app.main import app`, ו־examples מ־`app.models.examples` (היום מ־`app.core.examples`). **[עדכון]**
- env var דמה ל־`BA_OPENAI_API_KEY` **לפני כל import של `app`**: `logger.py` קורא ל־`get_settings()` כבר בזמן import, ולכן כל import של מודול באפליקציה דורש את המפתח. **[עדכון]**
- fixture של `FakeEngine` שמחזיר `FieldReport` קבוע. `copy.deepcopy` של ה־payloads, כי `.copy()` הנוכחי מזהם את הדוגמאות בין טסטים.
- `test_patient_logic.py` ו־`test_incident_state.py` זהים לגמרי. `test_incident_state.py` יכיל את ה־IncidentState, ו־`test_patient_logic.py` יבדוק הערכת משקל (APLS ו־BMI).
- טסט חדש `test_examples.py`: כל דוגמת קלט עוברת `IncidentState.model_validate`, וכל דוגמת פלט עוברת `ClinicalAssessment.model_validate`.

---

## שלב 2: חולשות בטיחות קליניות (חלק ב׳)

**2.1 Flags קנוניים (בסיס לכל השאר)**: `app/core/constants.py`
- `class Flag(StrEnum)` עם כל שמות ה־flags שהקוד מייצר: `HYPOTENSION_DECOMPENSATED`, `CRITICAL_SHOCK_INDEX`, `TACHYCARDIA`, `BRADYCARDIA`, `LOW_GCS`, `HYPOXIA`, `PEDIATRIC_HYPOTENSION`, `CARDIAC_ARREST`, `OPIOID_TOXICITY` וכו׳. בנוסף flags נגזרים של מצב: `CHF`, `ASTHMA`, `RECENT_MI` (מ־`chronic_conditions`), `ACTIVE_BLEEDING`, `SUSPECTED_TBI` (מ־flags של הלקוח), ו־`TXA_WINDOW_EXPIRED` (מ־`time_since_incident > 180`).
- `vitals.py` ו־`api_schemas.py` ישתמשו ב־`Flag.X` במקום מחרוזות חופשיות.
- **Critical Shock Index לא יחליף יותר את Hypotension** (`vitals.py:82`). שניהם יסומנו כשמתאים. גם הסרת Tachycardia בגלל flag שהשם שלו מכיל "Shock" תבוטל (`vitals.py:99`).

**2.2 תיקון ההשוואה ב־guardrail**: `triage_engine.py` ו־`medication.py`
- בניית `active_flags: set[str]` מ־`{f.name for f in clinical_flags}`, יחד עם flags נגזרים מ־`chronic_conditions` לפי מיפוי (`"Heart Failure (CHF)"` → `Flag.CHF`, `"COPD / Asthma"` → `Flag.ASTHMA`, `"Past MI (History of Heart Attack)"` → `Flag.RECENT_MI`), ו־`Flag.TXA_WINDOW_EXPIRED` לפי הזמן.
- פונקציה `build_patient_context(incident) -> PatientContext` (dataclass) ב־`app/models/medication.py`.

**2.3 הפרדת ה־guardrail מה־parse**
- `MedicationCommand` נשאר מודל נקי, בלי `model_validator`, ולכן OpenAI parse לא נכשל על תרופה לא מוכרת.
- פונקציה טהורה `evaluate_medication(med, ctx, rules) -> str | None`, שמחזירה סיבת חסימה או None. היא כוללת את כל הבדיקות הקיימות (פורמולרי, route, unit, contraindications, ילדים, מינון) ואת הבדיקות החדשות.
- **[עדכון]** `blocked_medications: list[BlockedMedication]` (`medication` + `reason`) נכנס ל־**`FieldReport`**, ולא ל־`ClinicalAssessment`. `ClinicalAssessment` הוא ה־`response_format` שנשלח ל־OpenAI, ושדה שם היה מבקש מהמודל למלא בעצמו את רשימת החסימות. בנוסף נשארת הודעת `SYSTEM SAFETY OVERRIDE` ב־`critical_warnings`.
- `load_protocol_rules()` עם `@lru_cache`, ומקור נתיב אחד (`constants.PROTOCOLS_FILE_PATH`).

**2.4 נרמול יחידות**
- המרה ל־base unit לפני השוואה: `{"g": 1000, "mg": 1, "mcg": 0.001}`. `max_single_dose` ו־`max_dose_per_kg` יוגדרו ב־JSON עם `max_dose_unit` מפורש לכל תרופה.
- יחידות שלא ניתנות להמרה (`units`, `mEq`) מושוות רק אם היחידה זהה ל־`max_dose_unit`.
- **[עדכון]** יחידות קצב (`mcg/kg/min`, למשל dopamine) לא עוברות את חישוב ה־per-kg בכלל, כי הכפלה של קצב במשקל לא נותנת מספר בעל משמעות. הן מושוות ישירות ל־`max_single_dose` כשהיחידה זהה.

**2.5 בדיקת אלרגיות**
- מיפוי ב־`guidelines.json`: שדה `allergy_classes` לכל תרופה (Aspirin → `"NSAIDs / Aspirin"`, optalgine → `"NSAIDs / Aspirin"`). תרופה נחסמת אם יש חיתוך עם `patient.allergies`.

**2.6 ספי ילדים ומיזוג flags**
- קבוע אחד: `PEDIATRIC_AGE_THRESHOLD = 18` לתרופות. **[עדכון]** היום הקבוע הוא 14 והוא משמש גם את לוגיקת ה־vitals ב־`api_schemas.py`, כך שהשינוי משפיע גם שם. טבלת הגילים למטה מחליפה את השימוש הזה.
- לספי vitals יש טבלה לפי קבוצת גיל ב־`constants.py`: תינוק (פחות משנה), פעוט (1 עד 5), ילד (6 עד 12), מתבגר (13 עד 17), מבוגר. כל קבוצה עם HR min/max, RR min/max ו־SBP min. ה־SBP min לילדים לפי `70 + 2×age` (בגילים 1 עד 10).
- **[עדכון]** ערכי הטבלה מסומנים `NEEDS_CLINICAL_REVIEW` ונבדקים על ידך או על ידי גורם מוסמך לפני merge, כמו ב־2.9. לפי טבלאות PALS נפוצות, HR 135 בגיל 4 מעל הטווח התקין, בניגוד להנחה בגרסה 1 של התוכנית.
- `Vitals` לא מכיר גיל, ולכן הערכת הספים עוברת ל־`IncidentState.validate_incident_context`: `Vitals` ישמור flags גנריים, ו־`IncidentState` יחשב מחדש את flags ה־HR, RR ו־SBP לפי קבוצת הגיל. כך הסרת Tachycardia תהיה לפי סף ולא לפי מחרוזת, ו־`Hypotension (Decompensated)` של מבוגרים לא יופיע אצל ילד.
- `vitals.py:55`: במקום `self.clinical_flags = []`, שמירת flags שהגיעו מהלקוח (שמסומנים כ־`source="provider"`, שדה חדש ב־`ClinicalFlag` עם ברירת מחדל `"system"`) ואיפוס רק של ה־flags מסוג `"system"`. מניעת כפילויות לפי שם.

**2.7 ה־prompt ובאגי falsy** **[עדכון]**
- `to_ai_summary()` לא נקרא היום בשום מקום: `build_user_prompt` שולח `model_dump_json()`. `build_user_prompt` יעבור להשתמש ב־`to_ai_summary()`, שנבנה בדיוק בשביל זה ומציג את ה־flags כהתראות.
- `_fmt(v)`: מחזירה `'-' if v is None else v`, לכל הוויטלים. `age_str` ו־`weight_str` יבדקו `is not None`.

**2.8 הערכת משקל**: `patient.py`
- שדה `weight_imputed: bool = False` ו־`weight_estimation_method: str | None` (`"APLS"`, `"BMI"`, `"default"`), שמסומנים בכל מסלול הערכה.
- מתבגרים (13 עד 17): עד גיל 14 `age×3+7`, ואחר כך 50 ק״ג, או BMI אם יש גובה. **הערך הסופי יאושר מול מקור קליני.**
- אזהרה אוטומטית ב־`critical_warnings` כשהמשקל הוא אומדן.

**2.9 `guidelines.json`: תיקונים טכניים בלבד, ותוכן קליני מסומן לבדיקה**
- איחוד שמות: מפתחות בפורמט אחיד. `"Epinephrine 1:10,000"` ב־`protocols` → `"Adrenaline (Epinephrine)"`. הוספת `"Hartmann's Solution"` ו־`"Normal Saline"` לפורמולרי, או הסרתם מהפרוטוקולים.
- `Lidocaine.is_pediatric_approved`: null → false (ברירת המחדל הבטוחה).
- **[עדכון] מדיניות ל־contraindications שאין מי שיזהה.** רוב השמות ב־`contraindications_flags` לא נוצרים היום בשום מקום: `Severe Tachycardia`, `Prolonged QT`, `Heart block`, `High-degree heart block`, `Septic shock (relative)`, `Recent ED meds use`, `Hypovolemia`, `Hypovolemic Shock (uncorrected)`, `Recent trauma`, `Severe liver disease`. גם `VFib` לא יתאים, כי הקוד מייצר `CARDIAC ARREST (VFib)`. כל שם יסווג לאחד משלושה:
  - **system**: הקוד מזהה אותו מה־vitals או מהזמן (למשל VFib, מה־`ecg_rhythm`).
  - **provider**: מגיע מ־flag של המטפל או מ־`chronic_conditions`.
  - **unverifiable**: אין לו מקור נתונים. תרופה עם contraindication כזה לא נחסמת, אבל הפלט מקבל אזהרה מפורשת: `"Contraindication '<X>' for <drug> could not be verified — confirm manually."`.
- טסט שמוודא שכל `contraindications_flags` מסווג, וכל תרופה ב־`protocols` קיימת ב־`medication_rules`.
- **סימון לבדיקה רפואית, בלי שינוי אוטומטי:** contraindications של CHF ו־MI לאדרנלין באנפילקסיס ובדום לב. Claude יוסיף שדה `"needs_clinical_review": true` ו־TODO, אבל ההחלטה הקלינית היא שלך או של גורם מוסמך.

**2.10 סוויטת טסטים חדשה `tests/test_guardrails.py`**
- פנטניל נחסם ב־SBP 85 ו־HR 135 (Shock Index וגם Hypotension).
- 2 g TXA נחסם, ו־1 g עובר. אדרנלין 300 mcg עובר, ו־2 mg נחסם.
- תרופה שלא בפורמולרי מגיעה ל־`blocked_medications` בלי 500.
- אספירין נחסם לאלרגי ל־NSAIDs ולילד.
- כטמין נחסם ב־GCS 7. TXA נחסם אחרי 200 דקות.
- מינון לפי ק״ג לילד בן 4 במשקל מוערך (16 ק״ג).
- dopamine ב־`mcg/kg/min` לא עובר הכפלה במשקל. **[עדכון]**
- תרופה עם contraindication מסוג unverifiable מקבלת אזהרה בפלט. **[עדכון]**
- ילד בן 4 (הסף `70+2×4=78`): SBP 75 מסומן כהיפוטנסיבי, ו־SBP 85 לא מסומן וגם לא מקבל את flag ההיפוטנסיה של מבוגרים. **[עדכון]** בדיקות HR נגזרות מערכי הטבלה (`HR max של הקבוצה ± 1`) ולא ממספר קבוע.
- flag מהלקוח (`Angioedema`) נשמר אחרי ולידציה.
- טסט integration של `TriageEngine.process_incident` עם `AsyncOpenAI` מדומה שמחזיר assessment עם תרופה אסורה, שבודק שהיא חסומה בפלט.

---

## קבצים לשינוי
`app/main.py`, `app/agents/triage_engine.py`, `app/agents/prompts.py`, `app/models/medication.py`, `app/models/clinical_assessment.py`, `app/models/vitals.py`, `app/models/patient.py`, `app/models/api_schemas.py`, `app/models/report.py`, `app/models/examples.py`, `app/core/constants.py`, `app/core/config.py`, `app/protocols/guidelines.json`, `requirements.txt`, `.env.example`, `.gitignore`, `README.md` (מבנה הקבצים, שמות env vars, הסרת האזכור של LangChain), `tests/*`.

## סדר עבודה ו־commits
ה־commits נעשים על ידי המשתמש. Claude עוצר בסוף כל שלב ומציע הודעת commit.
1. "Fix startup blockers" (שלב 1.1 עד 1.8). בסופו `uvicorn` עולה.
2. "Fix test infrastructure" (שלב 1.9).
3. Commit לכל תת־שלב 2.1 עד 2.10, לפי TDD: קודם טסט שנכשל ואחר כך התיקון.
4. Push ל־`claude/wizardly-fermat-p4cuoi`.

## אימות
- `pip install -r requirements.txt` בסביבה נקייה.
- `pytest tests/ -v`: הכול עובר **בלי** מפתח OpenAI אמיתי.
- `BA_OPENAI_API_KEY=dummy uvicorn app.main:app`: השרת עולה, `/health` מחזיר 200, ו־`/docs` מציג דוגמה שעוברת ולידציה. POST עם engine מדומה מחזיר 200.
- **[עדכון]** בדיקה שה־schema הקפדני (strict) של openai מקבל את `ClinicalAssessment` עם השדות שיש להם ברירת מחדל: `openai.lib._pydantic.to_strict_json_schema(ClinicalAssessment)` לא זורק שגיאה.
- הרצה מול OpenAI אמיתי אפשרית רק אם תספק מפתח. היא לא חלק מהאימות האוטומטי.
