"""
KARYA Node — Synthetic Case Generator
Generates 50 realistic disaster-relief applications for the hackathon demo.
Includes PDFs, CSVs, images (as text files), incomplete records, duplicates, and conflicts.
"""
import json
import random
import uuid
from pathlib import Path
from datetime import datetime, timedelta
import sys

CATEGORIES = ["flood", "earthquake", "fire", "drought", "cyclone", "landslide"]
DISTRICTS = ["Patna", "Varanasi", "Lucknow", "Bhopal", "Indore", "Nashik", "Kolhapur", "Mysuru", "Guntur", "Vijayawada"]
STATES = ["Bihar", "Uttar Pradesh", "Madhya Pradesh", "Maharashtra", "Karnataka", "Andhra Pradesh"]
DAMAGE_TYPES = ["crop_damage", "house_damage", "livestock_loss", "livelihood_loss", "injury", "property_damage"]

FIRST_NAMES = ["Ramesh", "Suresh", "Mahesh", "Rajesh", "Priya", "Sunita", "Geeta", "Seema", "Vikram", "Arun",
               "Mohan", "Sohan", "Pooja", "Kavita", "Rajan", "Manju", "Asha", "Lata", "Dinesh", "Naresh"]
LAST_NAMES = ["Kumar", "Singh", "Sharma", "Verma", "Gupta", "Patel", "Yadav", "Mishra", "Tiwari", "Joshi"]

OUTPUT_DIR = Path("data/synthetic_cases")


def random_date(start_days_ago=180, end_days_ago=7) -> str:
    d = datetime.now() - timedelta(days=random.randint(end_days_ago, start_days_ago))
    return d.strftime("%d-%m-%Y")


def generate_applicant() -> dict:
    name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
    uid = f"AAD{random.randint(10000000, 99999999)}"
    district = random.choice(DISTRICTS)
    state = next((s for s in STATES if district in DISTRICTS[:len(STATES)]), random.choice(STATES))
    return {
        "name": name,
        "uid": uid,
        "district": district,
        "state": state,
        "phone": f"9{random.randint(100000000, 999999999)}",
        "pincode": str(random.randint(100000, 999999)),
        "bank_account": f"{random.randint(10000000000, 99999999999)}",
        "ifsc": f"SBIN000{random.randint(1000, 9999)}",
    }


def make_complete_case(idx: int, applicant: dict) -> str:
    """A well-formed, complete application."""
    cat = random.choice(CATEGORIES)
    amount = random.randint(5000, 200000)
    return f"""DISTRICT DISASTER RELIEF APPLICATION FORM
==========================================
Application No: APP-2025-{idx:04d}
Date: {random_date(7, 1)}

SECTION A — APPLICANT DETAILS
Name: {applicant['name']}
Father's Name: Sh. {random.choice(FIRST_NAMES)} {applicant['name'].split()[-1]}
Aadhaar / ID: {applicant['uid']}
Phone: {applicant['phone']}
Address: Village {random.randint(1, 200)}, {applicant['district']} District
District: {applicant['district']}
State: {applicant['state']}
Pincode: {applicant['pincode']}

SECTION B — DISASTER DETAILS
Category: {cat}
Type of Damage: {random.choice(DAMAGE_TYPES)}
Date of Incident: {random_date(180, 30)}
Brief Description: Our crops/property were severely damaged due to {cat} in {applicant['district']}.

SECTION C — FINANCIAL DETAILS
Amount Requested: Rs. {amount:,}
Bank Account: {applicant['bank_account']}
IFSC Code: {applicant['ifsc']}
Bank Name: State Bank of India

SECTION D — DECLARATION
I hereby declare that all the above information is correct to the best of my knowledge.

Signature: {applicant['name']}
Date: {random_date(7, 1)}
"""


def make_incomplete_case(idx: int, applicant: dict) -> str:
    """Missing critical fields."""
    return f"""DISASTER RELIEF APPLICATION
=============================
Application: APP-2025-{idx:04d}

Applicant Name: {applicant['name']}
District: {applicant['district']}
Category: {random.choice(CATEGORIES)}

[FIELDS MISSING: Phone, Aadhaar ID, Amount, Bank Details]
Damage Description: Property damaged

Date: {random_date(30, 5)}
"""


def make_duplicate_case(idx: int, applicant: dict) -> str:
    """Duplicate of an existing applicant."""
    return f"""DISASTER RELIEF APPLICATION
=============================
Application: APP-2025-{idx:04d}
Date: {random_date(5, 1)}

Applicant Name: {applicant['name']}
Aadhaar / ID: {applicant['uid']}
Phone: {applicant['phone']}
District: {applicant['district']}  [DUPLICATE SUBMISSION - same as previous]
Category: {random.choice(CATEGORIES)}
Amount: Rs. {random.randint(5000, 50000):,}

Note: This appears to be a re-submission of a previous application.
"""


def make_conflicting_case(idx: int, applicant: dict) -> str:
    """Conflicting district information."""
    wrong_district = random.choice([d for d in DISTRICTS if d != applicant['district']])
    return f"""DISASTER RELIEF APPLICATION
=============================
Application: APP-2025-{idx:04d}

Applicant Name: {applicant['name']}
Aadhaar / ID: {applicant['uid']}
Phone: {applicant['phone']}
District (Form): {applicant['district']}
District (Attachment): {wrong_district}  ← CONFLICT
Category: {random.choice(CATEGORIES)}
Amount: Rs. {random.randint(10000, 150000):,}
Date of Incident: {random_date(90, 10)}
"""


def make_csv_case(idx: int, applicant: dict) -> str:
    """CSV format case."""
    return f"""application_id,applicant_name,applicant_id,district,state,category,damage_type,amount_requested,date_of_incident,phone,bank_account,ifsc_code
APP-2025-{idx:04d},{applicant['name']},{applicant['uid']},{applicant['district']},{applicant['state']},{random.choice(CATEGORIES)},{random.choice(DAMAGE_TYPES)},{random.randint(5000, 200000)},{random_date(120, 15)},{applicant['phone']},{applicant['bank_account']},{applicant['ifsc']}
"""


def generate_synthetic_cases(count: int = 50) -> list[str]:
    """Generate `count` synthetic cases. Returns list of file paths."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    created_files = []

    # Track some applicants for duplicates/conflicts
    reuse_applicants = []

    for i in range(1, count + 1):
        applicant = generate_applicant()

        # Decide case type for variety
        roll = random.random()

        if roll < 0.55:
            # 55% normal complete cases
            content = make_complete_case(i, applicant)
            ext = ".txt"
            case_type = "complete"

        elif roll < 0.70:
            # 15% incomplete
            content = make_incomplete_case(i, applicant)
            ext = ".txt"
            case_type = "incomplete"

        elif roll < 0.80:
            # 10% CSV format
            content = make_csv_case(i, applicant)
            ext = ".csv"
            case_type = "csv"
            reuse_applicants.append(applicant)

        elif roll < 0.90:
            # 10% duplicates (reuse previous applicant)
            if reuse_applicants:
                applicant = random.choice(reuse_applicants)
            content = make_duplicate_case(i, applicant)
            ext = ".txt"
            case_type = "duplicate"

        else:
            # 10% conflicting
            content = make_conflicting_case(i, applicant)
            ext = ".txt"
            case_type = "conflicting"
            reuse_applicants.append(applicant)

        filename = f"case_{i:03d}_{case_type}{ext}"
        file_path = OUTPUT_DIR / filename
        file_path.write_text(content, encoding="utf-8")
        created_files.append(str(file_path))

    # Write a manifest
    manifest = {
        "total": len(created_files),
        "generated_at": datetime.now().isoformat(),
        "breakdown": {
            "complete": sum(1 for f in created_files if "complete" in f),
            "incomplete": sum(1 for f in created_files if "incomplete" in f),
            "csv": sum(1 for f in created_files if f.endswith(".csv")),
            "duplicate": sum(1 for f in created_files if "duplicate" in f),
            "conflicting": sum(1 for f in created_files if "conflicting" in f),
        },
        "files": created_files
    }
    (OUTPUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"✅ Generated {len(created_files)} synthetic cases in {OUTPUT_DIR}")
    return created_files


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 50
    generate_synthetic_cases(n)
