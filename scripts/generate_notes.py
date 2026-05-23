"""Generate synthetic clinical notes as .txt and .pdf files.

Usage:
    python scripts/generate_notes.py --count 500 --seed 42
"""
from __future__ import annotations

import argparse
import random
import textwrap
import uuid
from datetime import date, timedelta
from pathlib import Path

from faker import Faker
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

OUTPUT_DIR = Path("data/raw/notes")

CONDITIONS = [
    ("Type 2 diabetes mellitus", "E11.9"),
    ("Essential hypertension", "I10"),
    ("Acute bronchitis", "J20.9"),
    ("Chronic kidney disease, stage 3", "N18.3"),
    ("Atrial fibrillation", "I48.91"),
    ("Chronic obstructive pulmonary disease", "J44.1"),
    ("Major depressive disorder, single episode", "F32.9"),
    ("Hypothyroidism", "E03.9"),
    ("Osteoarthritis of right knee", "M17.11"),
    ("Mild intermittent asthma", "J45.909"),
]

MEDICATIONS = [
    {"name": "Metformin", "dosages": ["500mg", "1000mg"], "frequency": "twice daily", "route": "oral"},
    {"name": "Lisinopril", "dosages": ["10mg", "20mg"], "frequency": "once daily", "route": "oral"},
    {"name": "Atorvastatin", "dosages": ["20mg", "40mg"], "frequency": "once daily at bedtime", "route": "oral"},
    {"name": "Amlodipine", "dosages": ["5mg"], "frequency": "once daily", "route": "oral"},
    {"name": "Albuterol", "dosages": ["90mcg/actuation"], "frequency": "as needed", "route": "inhaled"},
    {"name": "Levothyroxine", "dosages": ["50mcg"], "frequency": "once daily on empty stomach", "route": "oral"},
    {"name": "Sertraline", "dosages": ["50mg", "100mg"], "frequency": "once daily", "route": "oral"},
    {"name": "Omeprazole", "dosages": ["20mg"], "frequency": "once daily before breakfast", "route": "oral"},
]

PROCEDURES = [
    ("Hemoglobin A1c measurement", "83036"),
    ("Chest X-ray, 2 views", "71046"),
    ("Electrocardiogram (ECG), routine", "93000"),
    ("Spirometry", "94010"),
    ("Urinalysis", "81001"),
    ("Lipid panel", "80061"),
    ("Thyroid stimulating hormone (TSH)", "84443"),
    ("Knee X-ray, 2 views", "73560"),
    ("Comprehensive metabolic panel", "80053"),
    ("Complete blood count (CBC)", "85025"),
]

PHYSICIANS = [
    "Dr. Sarah Chen, MD", "Dr. James Okonkwo, MD", "Dr. Maria Rodriguez, MD",
    "Dr. David Kim, DO", "Dr. Aisha Patel, MD", "Dr. Robert Thompson, MD",
]


def random_date(rng: random.Random, days_back: int = 365) -> date:
    return date.today() - timedelta(days=rng.randint(0, days_back))


def pick_conditions(rng: random.Random, count: int) -> list[tuple[str, str]]:
    return rng.sample(CONDITIONS, min(count, len(CONDITIONS)))


def pick_medications(rng: random.Random, count: int) -> list[dict]:
    choices = rng.sample(MEDICATIONS, min(count, len(MEDICATIONS)))
    result = []
    for m in choices:
        med = dict(m)
        med["dosage"] = rng.choice(med["dosages"])
        result.append(med)
    return result


def pick_procedures(rng: random.Random, count: int) -> list[tuple[str, str]]:
    if count == 0:
        return []
    return rng.sample(PROCEDURES, min(count, len(PROCEDURES)))


def generate_soap_note(
    fake: Faker,
    rng: random.Random,
    patient_id: str,
    visit_date: date,
    note_id: str,
) -> str:
    conditions = pick_conditions(rng, rng.randint(1, 3))
    meds = pick_medications(rng, rng.randint(1, 4))
    procs = pick_procedures(rng, rng.randint(0, 2))
    physician = rng.choice(PHYSICIANS)

    subjective_complaints = {
        "E11.9": "increased thirst and frequent urination over the past 2 weeks",
        "I10": "occasional headaches and dizziness in the mornings",
        "J20.9": "productive cough and mild shortness of breath for 5 days",
        "N18.3": "fatigue and decreased urine output",
        "I48.91": "palpitations and mild exertional dyspnea",
        "J44.1": "worsening shortness of breath and chronic cough with sputum",
        "F32.9": "persistent low mood, insomnia, and loss of interest for 3 weeks",
        "E03.9": "fatigue, weight gain, and cold intolerance",
        "M17.11": "right knee pain worsening with activity, stiffness in the morning",
        "J45.909": "episodic wheezing and chest tightness triggered by exercise",
    }

    primary_icd = conditions[0][1]
    complaint = subjective_complaints.get(primary_icd, "generalized discomfort and fatigue")

    cond_list = "\n".join(
        f"  {i+1}. {name} ({icd})" for i, (name, icd) in enumerate(conditions)
    )
    med_list = "\n".join(
        f"  - {m['name']} {m['dosage']} {m['frequency']} by {m['route']} route"
        for m in meds
    )
    proc_list = "\n".join(
        f"  - {name} (CPT {cpt})" for name, cpt in procs
    ) if procs else "  None ordered today"

    bp = f"{rng.randint(110, 155)}/{rng.randint(68, 95)}"
    hr = rng.randint(58, 105)
    temp = round(rng.uniform(36.4, 37.8), 1)
    weight = rng.randint(55, 120)

    note = textwrap.dedent(f"""\
        SOAP NOTE
        Note ID: {note_id}
        Patient ID: {patient_id}
        Date of Visit: {visit_date.strftime('%Y-%m-%d')}
        Attending Physician: {physician}

        SUBJECTIVE:
        Patient presents with {complaint}. Reports compliance with current medications.
        Denies fever, chills, or recent travel. No known drug allergies.

        OBJECTIVE:
        Vital Signs:
          Blood Pressure: {bp} mmHg
          Heart Rate: {hr} bpm
          Temperature: {temp} °C
          Weight: {weight} kg
        General: Alert and oriented, no acute distress.
        Physical exam findings consistent with presenting complaints.

        ASSESSMENT:
        {cond_list}

        PLAN:
        Medications:
        {med_list}

        Procedures / Diagnostics Ordered:
        {proc_list}

        Follow-up in 4 weeks or sooner if symptoms worsen.
        Patient educated on medication adherence and lifestyle modifications.
    """)
    return note


def generate_discharge_summary(
    fake: Faker,
    rng: random.Random,
    patient_id: str,
    visit_date: date,
    note_id: str,
) -> str:
    conditions = pick_conditions(rng, rng.randint(1, 3))
    meds = pick_medications(rng, rng.randint(2, 4))
    procs = pick_procedures(rng, rng.randint(1, 2))
    physician = rng.choice(PHYSICIANS)
    admit_date = visit_date - timedelta(days=rng.randint(2, 7))
    los = (visit_date - admit_date).days

    diag_list = "\n".join(
        f"  {i+1}. {name} — ICD-10: {icd}" for i, (name, icd) in enumerate(conditions)
    )
    med_list = "\n".join(
        f"  - {m['name']} {m['dosage']} {m['frequency']}"
        for m in meds
    )
    proc_list = "\n".join(
        f"  - {name} (CPT {cpt}) performed on {admit_date + timedelta(days=1)}"
        for name, cpt in procs
    )

    note = textwrap.dedent(f"""\
        DISCHARGE SUMMARY
        Note ID: {note_id}
        Patient ID: {patient_id}
        Admission Date: {admit_date.strftime('%Y-%m-%d')}
        Discharge Date: {visit_date.strftime('%Y-%m-%d')}
        Length of Stay: {los} days
        Attending Physician: {physician}

        CHIEF COMPLAINT:
        {conditions[0][0]} requiring inpatient management.

        HOSPITAL COURSE:
        Patient was admitted for management of {conditions[0][0]}. During hospitalization,
        the patient underwent evaluation and treatment. Clinical status improved with
        initiation and optimization of the treatment regimen. Patient remained hemodynamically
        stable throughout the stay. Vital signs normalized prior to discharge.

        PROCEDURES PERFORMED:
        {proc_list}

        DISCHARGE DIAGNOSES:
        {diag_list}

        DISCHARGE MEDICATIONS:
        {med_list}

        DISCHARGE INSTRUCTIONS:
        Patient instructed to take all medications as prescribed. Return to ED immediately
        for chest pain, severe dyspnea, or worsening symptoms.

        FOLLOW-UP:
        Primary care physician within 7 days of discharge.
        Specialist follow-up as appropriate.
    """)
    return note


def generate_prescription_record(
    fake: Faker,
    rng: random.Random,
    patient_id: str,
    visit_date: date,
    note_id: str,
) -> str:
    conditions = pick_conditions(rng, rng.randint(1, 2))
    meds = pick_medications(rng, rng.randint(1, 3))
    physician = rng.choice(PHYSICIANS)

    diag_list = "\n".join(
        f"  - {name} ({icd})" for name, icd in conditions
    )
    med_list = "\n".join(
        f"  Rx: {m['name']} {m['dosage']}\n"
        f"      Sig: {m['frequency']} by {m['route']} route\n"
        f"      Disp: 90-day supply, 3 refills"
        for m in meds
    )

    note = textwrap.dedent(f"""\
        PRESCRIPTION RECORD
        Note ID: {note_id}
        Patient ID: {patient_id}
        Prescription Date: {visit_date.strftime('%Y-%m-%d')}
        Prescribing Physician: {physician}
        DEA Number: {fake.bothify(text='??#######').upper()}

        ACTIVE DIAGNOSES:
        {diag_list}

        MEDICATIONS PRESCRIBED:
        {med_list}

        CLINICAL NOTES:
        Medications reviewed and reconciled. Patient counseled on proper administration,
        potential side effects, and importance of adherence.
        No drug-drug interactions identified.
    """)
    return note


def save_as_pdf(text: str, path: Path) -> None:
    doc = SimpleDocTemplate(str(path), pagesize=letter)
    styles = getSampleStyleSheet()
    story = []
    for line in text.split("\n"):
        if line.strip():
            story.append(Paragraph(line.replace("&", "&amp;"), styles["Normal"]))
            story.append(Spacer(1, 4))
        else:
            story.append(Spacer(1, 12))
    doc.build(story)


def main(count: int = 500, seed: int = 42) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    fake = Faker()
    Faker.seed(seed)
    rng = random.Random(seed)

    note_types = ["soap", "discharge", "prescription"]
    weights = [0.5, 0.3, 0.2]

    for i in range(count):
        note_id = f"note_{str(uuid.UUID(int=rng.getrandbits(128))).replace('-', '')[:12]}_{i:04d}"
        patient_id = str(uuid.UUID(int=rng.getrandbits(128)))
        visit_date = random_date(rng, days_back=365)
        note_type = rng.choices(note_types, weights=weights, k=1)[0]

        generators = {
            "soap": generate_soap_note,
            "discharge": generate_discharge_summary,
            "prescription": generate_prescription_record,
        }
        text = generators[note_type](fake, rng, patient_id, visit_date, note_id)

        txt_path = OUTPUT_DIR / f"{note_id}.txt"
        txt_path.write_text(text, encoding="utf-8")

        pdf_path = OUTPUT_DIR / f"{note_id}.pdf"
        try:
            save_as_pdf(text, pdf_path)
        except Exception:
            pass

        if (i + 1) % 50 == 0:
            print(f"Generated {i + 1}/{count} notes")

    print(f"Done. {count} notes saved to {OUTPUT_DIR}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=500)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    main(args.count, args.seed)
