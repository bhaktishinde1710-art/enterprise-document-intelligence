import os
import json
import random
from pathlib import Path
from typing import List, Dict

from ml.classification.config import (
    DATA_RAW_DIR,
    DATA_PROCESSED_DIR,
    RANDOM_SEED,
    TRAIN_RATIO,
    VAL_RATIO,
    TEST_RATIO,
)
from ml.classification.preprocessing import clean_document_text

random.seed(RANDOM_SEED)

# Vocabulary & Template Components for High Variety
VENDORS = [
    ("Acme Industrial Solutions Inc.", "100 Industrial Pkwy, Cleveland, OH 44101", "US-8829104"),
    ("Global Cloud Tech LLC", "500 Silicon Way, San Jose, CA 95110", "US-9912044"),
    ("Nexus Logistics & Freight Corp", "742 Evergreen Blvd, Chicago, IL 60607", "US-1120394"),
    ("Pinnacle Legal Advisory LLP", "120 Wall Street, New York, NY 10005", "US-4439201"),
    ("Apex Hardware & Fasteners Ltd", "88 Mill Road, Detroit, MI 48202", "US-7718290"),
    ("Vanguard Enterprise Software Inc.", "1000 Tech Square, Cambridge, MA 02139", "US-3301928"),
    ("Omega Security & Cyber Systems", "450 Federal Center, Reston, VA 20190", "US-5540192"),
    ("Horizon Facility & Janitorial Services", "210 Commerce Dr, Atlanta, GA 30303", "US-6629103"),
    ("Starlight Marketing & Creative Agency", "350 Broadway, Seattle, WA 98101", "US-2291034"),
    ("Quantum Telecommunications Group", "1200 Telecom Way, Dallas, TX 75201", "US-9938210"),
]

CLIENTS = [
    ("Summit Financial Partners", "400 Financial Plaza, Charlotte, NC 28202"),
    ("Beacon Healthcare Systems", "1200 Medical Center Dr, Boston, MA 02115"),
    ("Atlas Manufacturing Group", "550 Riverfront Ave, Pittsburgh, PA 15222"),
    ("Blue Horizon Retail Inc.", "800 Retail Pkwy, Minneapolis, MN 55402"),
    ("Crestview Media & Entertainment", "9000 Sunset Blvd, Los Angeles, CA 90069"),
    ("Sterling Energy Technologies", "1500 Energy Blvd, Houston, TX 77002"),
    ("Meridian Logistics Corporation", "600 Port Terminal Rd, Savannah, GA 31404"),
    ("Olympus Bioscience Research Inc.", "200 Discovery Way, San Diego, CA 92121"),
]

INVOICE_ITEMS = [
    ("Enterprise Cloud Server Subscription - Tier 3", 1, 4500.00),
    ("Consulting Services - Senior Systems Architect (Hours)", 40, 175.00),
    ("Industrial Hydraulic Pump Model HP-90", 2, 3200.00),
    ("Data Warehouse ETL Pipeline Implementation", 1, 8500.00),
    ("Heavy Freight Ground Shipping - Zone 4", 3, 420.00),
    ("Annual Enterprise Software License Renewal", 1, 15000.00),
    ("Network Security Audit & Penetration Testing", 1, 9500.00),
    ("High-Performance Server Blade 64GB DDR5", 4, 1850.00),
    ("Facilities Routine Janitorial & HVAC Maintenance", 1, 2400.00),
    ("Digital Brand Campaign Management & Placement", 1, 6200.00),
    ("Fiber Optic Dedicated Bandwidth (10 Gbps) Monthly", 1, 1800.00),
    ("Staff Augmentation - DevOps Engineer (Hours)", 80, 110.00),
]

CONTRACT_TITLES = [
    ("MASTER SERVICES AGREEMENT", "MSA"),
    ("MUTUAL NON-DISCLOSURE AND CONFIDENTIALITY AGREEMENT", "NDA"),
    ("ENTERPRISE SOFTWARE LICENSE AND SLA AGREEMENT", "SLA"),
    ("COMMERCIAL REAL ESTATE LEASE AGREEMENT", "LEASE"),
    ("INDEPENDENT CONTRACTOR CONSULTING AGREEMENT", "ICA"),
    ("STRATEGIC VENDOR PARTNERSHIP AGREEMENT", "PARTNERSHIP"),
    ("STATEMENT OF WORK AND PROFESSIONAL SERVICES AGREEMENT", "SOW"),
    ("INTELLECTUAL PROPERTY ASSIGNMENT AGREEMENT", "IPAA"),
]

FORM_TYPES = [
    ("FORM W-9: REQUEST FOR TAXPAYER IDENTIFICATION NUMBER AND CERTIFICATION", "W9"),
    ("FORM I-9: EMPLOYMENT ELIGIBILITY VERIFICATION", "I9"),
    ("CORPORATE EMPLOYEE EXPENSE REIMBURSEMENT CLAIM FORM", "EXPENSE"),
    ("CAPITAL EXPENDITURE PURCHASE REQUISITION FORM", "REQUISITION"),
    ("NEW VENDOR ONBOARDING & COMPLIANCE ACCREDITATION FORM", "VENDOR_REG"),
    ("WORKPLACE SAFETY INCIDENT AND INJURY REPORT FORM", "INCIDENT"),
    ("EMPLOYEE PAID TIME OFF (PTO) & MEDICAL LEAVE REQUEST FORM", "LEAVE"),
    ("DIRECT DEPOSIT ENROLLMENT & AUTHORIZATION FORM", "DIRECT_DEPOSIT"),
]


def generate_invoice_sample(idx: int) -> str:
    vendor, vendor_addr, vendor_tax = random.choice(VENDORS)
    client, client_addr = random.choice(CLIENTS)
    inv_num = f"INV-2026-{1000 + idx}"
    po_num = f"PO-{random.randint(50000, 99999)}"
    inv_date = f"2026-0{random.randint(1, 9)}-{random.randint(10, 28)}"
    due_date = f"2026-0{random.randint(1, 9)}-{random.randint(10, 28)}"
    terms = random.choice(["Net 30 Days", "Net 15 Days", "Due Upon Receipt", "2% 10 Net 30"])

    selected_items = random.sample(INVOICE_ITEMS, k=random.randint(2, 5))
    lines = []
    subtotal = 0.0
    for desc, qty, unit_price in selected_items:
        # slightly jitter qty
        actual_qty = qty * random.randint(1, 3)
        total_price = actual_qty * unit_price
        subtotal += total_price
        lines.append(f"  - {desc} | Qty: {actual_qty} | Unit: ${unit_price:,.2f} | Total: ${total_price:,.2f}")

    tax_rate = 0.0825
    tax_amount = subtotal * tax_rate
    shipping = random.choice([0.0, 150.0, 320.0])
    total_due = subtotal + tax_amount + shipping

    text = f"""
{vendor.upper()}
{vendor_addr}
Tax ID / Federal EIN: {vendor_tax}
Official Billing Contact: billing@{vendor.lower().split()[0].replace(',', '')}.com | Phone: (800) 555-0199

COMMERCIAL INVOICE
Invoice Number: {inv_num}
Purchase Order Reference: {po_num}
Invoice Issue Date: {inv_date}
Payment Due Date: {due_date}
Payment Terms: {terms}
Currency: USD ($)

BILLED TO (CUSTOMER):
{client}
{client_addr}
Attn: Accounts Payable Department

ITEMIZED CHARGES AND SERVICES:
--------------------------------------------------------------------------------
Item Description                                Qty     Unit Price      Amount
--------------------------------------------------------------------------------
""" + "\n".join(lines) + f"""
--------------------------------------------------------------------------------
Subtotal Amount:                                        ${subtotal:,.2f}
Applicable Sales Tax / VAT (8.25%):                     ${tax_amount:,.2f}
Shipping & Handling Freight:                            ${shipping:,.2f}
TOTAL AMOUNT DUE:                                       ${total_due:,.2f}
--------------------------------------------------------------------------------

REMITTANCE INSTRUCTIONS:
Please remit payment via ACH Direct Deposit or Wire Transfer:
Bank Name: Chase Enterprise Commercial Banking
Account Name: {vendor}
Routing / ABA Number: 021000021
Account Number: 98402918402
SWIFT / BIC Code: CHASUS33XXX
Payment Reference: {inv_num}

Late Payment Clause: Invoices unpaid after {due_date} are subject to a 1.5% monthly late finance fee.
Thank you for your business and partnership!
"""
    return clean_document_text(text)


def generate_contract_sample(idx: int) -> str:
    title, doc_code = random.choice(CONTRACT_TITLES)
    party_a, addr_a, _ = random.choice(VENDORS)
    party_b, addr_b = random.choice(CLIENTS)
    effective_date = f"October {random.randint(1, 28)}, 2026"
    state = random.choice(["Delaware", "New York", "California", "Texas", "Illinois"])
    term_years = random.randint(1, 5)

    text = f"""
{title}
Document Identification: {doc_code}-2026-{2000 + idx}

THIS {title} (the "Agreement") is entered into and made effective as of {effective_date} (the "Effective Date"),
BY AND BETWEEN:

{party_a}, a corporation organized and existing under the laws of {state}, having its principal place of business at {addr_a} ("First Party" or "Disclosing Party"),
AND
{party_b}, a corporation organized and existing under the laws of {state}, having its principal place of business at {addr_b} ("Second Party" or "Receiving Party").

RECITALS (WHEREAS):
WHEREAS, First Party provides specialized professional enterprise technology, operational software and proprietary systems; and
WHEREAS, Second Party desires to retain and engage First Party to perform certain professional services and deliverables; and
WHEREAS, both parties desire to establish the general terms and conditions governing their business relationship and obligations;

NOW, THEREFORE, in consideration of the mutual covenants, representations, warranties, and obligations herein contained, the parties agree as follows:

SECTION 1. DEFINITIONS AND INTERPRETATION
"Confidential Information" shall mean all non-public, proprietary information disclosed by either party to the other, including trade secrets, software code, customer data, pricing, and business plans.
"Deliverables" shall mean all documents, software, architecture specifications, reports, and tangible work product created under this Agreement.

SECTION 2. TERM AND TERMINATION
2.1 Term: This Agreement shall commence on the Effective Date and shall continue in full force for a period of {term_years} year(s) unless earlier terminated.
2.2 Termination for Cause: Either party may terminate this Agreement immediately upon written notice if the other party breaches any material term and fails to cure such breach within thirty (30) days of receiving written notice.
2.3 Termination for Convenience: Either party may terminate without cause upon sixty (60) days advance written notice.

SECTION 3. CONFIDENTIALITY AND NON-DISCLOSURE
Each party agrees to maintain in strict confidence all Confidential Information of the other party using at least the same degree of care it uses to protect its own proprietary materials of like nature, but no less than reasonable care.

SECTION 4. INTELLECTUAL PROPERTY RIGHTS AND OWNERSHIP
All pre-existing intellectual property of each party shall remain the sole and exclusive property of such party. All newly created Deliverables specifically commissioned under Statements of Work shall be deemed "work made for hire" owned by Second Party upon full payment.

SECTION 5. REPRESENTATIONS, WARRANTIES AND DISCLAIMERS
First Party represents and warrants that all services performed shall be conducted in a professional and workmanlike manner adhering to highest industry standards. EXCEPT AS EXPRESSLY SET FORTH HEREIN, ALL OTHER WARRANTIES, EXPRESS OR IMPLIED, ARE HEREBY DISCLAIMED.

SECTION 6. INDEMNIFICATION AND LIMITATION OF LIABILITY
Each party shall indemnify, defend, and hold harmless the other party and its officers, directors, and employees from and against any third-party claims arising out of gross negligence or willful misconduct. IN NO EVENT SHALL EITHER PARTY BE LIABLE FOR INDIRECT, SPECIAL, INCIDENTAL, OR CONSEQUENTIAL DAMAGES.

SECTION 7. GOVERNING LAW AND DISPUTE RESOLUTION
This Agreement shall be construed, interpreted, and governed in accordance with the laws of the State of {state}, without giving effect to conflict of law principles. Any dispute arising hereunder shall be resolved by binding arbitration in {state}.

SECTION 8. MISCELLANEOUS
This Agreement constitutes the entire understanding between the parties and supersedes all prior proposals, negotiations, and agreements. No amendment or modification shall be valid unless in writing and signed by authorized representatives of both parties.

IN WITNESS WHEREOF, the parties hereto have executed this Agreement by their duly authorized representatives as of the Effective Date written above.

FIRST PARTY: {party_a}
By: _____________________________________________
Name: Robert C. Sterling, Jr.
Title: Executive Vice President & Chief Legal Officer
Date: {effective_date}

SECOND PARTY: {party_b}
By: _____________________________________________
Name: Elena Rodriguez-Vance
Title: Chief Operating Officer & Managing Director
Date: {effective_date}
"""
    return clean_document_text(text)


def generate_form_sample(idx: int) -> str:
    title, code = random.choice(FORM_TYPES)
    emp_name = random.choice([
        "Alexander J. Mercer", "Dr. Sarah Lin-Chen", "Marcus A. Washington",
        "Priya Sundaram", "Carlos E. Gomez", "Hannah M. Schmidt"
    ])
    dept = random.choice(["Engineering & Platform", "Finance & Corporate Audit", "Enterprise Operations", "Human Resources", "Global Sales"])
    ein = f"{random.randint(10, 99)}-{random.randint(1000000, 9999999)}"
    ssn_last4 = f"{random.randint(1000, 9999)}"
    claim_id = f"FORM-{code}-2026-{3000 + idx}"
    date_filled = f"2026-0{random.randint(1, 9)}-{random.randint(10, 28)}"

    if code == "W9":
        text = f"""
DEPARTMENT OF THE TREASURY - INTERNAL REVENUE SERVICE
{title}
Form W-9 (Rev. October 2024) | Tracking Code: {claim_id}

PART I: TAXPAYER IDENTIFICATION AND REGISTRATION
1. Name (as shown on your income tax return): {emp_name}
2. Business name / disregarded entity name: Mercer Consulting Associates
3. Check appropriate box for federal tax classification (required):
   [ ] Individual/sole proprietor  [X] C Corporation  [ ] S Corporation  [ ] Partnership  [ ] Trust/estate
   [ ] Limited liability company. Enter tax classification (C=C corporation, S=S corporation, P=Partnership): [ C ]
4. Exemptions (codes apply only to certain entities):
   Exempt payee code (if any): [ 3 ] | Exemption from FATCA reporting code (if any): [ A ]
5. Address (number, street, and apt. or suite no.): 425 Federal Way, Suite 300
6. City, state, and ZIP code: Austin, TX 78701
7. List account number(s) here (optional): ACC-9920194

PART II: TAXPAYER IDENTIFICATION NUMBER (TIN)
Enter your TIN in the appropriate box. The TIN provided must match the name given on line 1.
Social Security Number: [   ] [   ] [   ] - [   ] [   ] - [ {ssn_last4} ]
Employer Identification Number (EIN): [ {ein} ]

PART III: CERTIFICATION
Under penalties of perjury, I certify that:
1. The number shown on this form is my correct taxpayer identification number (or I am waiting for a number to be issued to me); and
2. I am not subject to backup withholding because: (a) I am exempt from backup withholding, or (b) I have not been notified by the IRS; and
3. I am a U.S. citizen or other U.S. person (defined below); and
4. The FATCA code(s) entered on this form (if any) indicating that I am exempt from FATCA reporting is correct.

Certification Instructions: You must cross out item 2 above if you have been notified by the IRS that you are currently subject to backup withholding.

SIGN HERE:
Signature of U.S. Person: _____________________________________   Date: {date_filled}
Print Full Name: {emp_name}
Official Title / Capacity: Principal Managing Director
"""
    elif code == "EXPENSE":
        amount1 = random.randint(45, 350)
        amount2 = random.randint(120, 850)
        total_exp = amount1 + amount2
        text = f"""
ENTERPRISE SERVICES CORPORATION
{title}
Form Reference: {claim_id} | Filing Date: {date_filled}

SECTION A: EMPLOYEE & DEPARTMENT INFORMATION
Employee Full Name: {emp_name}
Employee ID Number: EMP-{random.randint(10000, 99999)}
Department / Cost Center: {dept} (Cost Code: CC-{random.randint(100, 999)})
Direct Supervisor / Manager: Jennifer Hastings, VP Operations
Business Purpose of Travel/Expense: Q3 Client Architecture Review & System Deployment

SECTION B: ITEMIZED EXPENSE SCHEDULE
--------------------------------------------------------------------------------
Expense Date    Category / Description                      Receipt Attached?   Amount
--------------------------------------------------------------------------------
2026-08-12      Commercial Airline Travel - Flight Leg 1    [X] YES  [ ] NO     ${amount2}.00
2026-08-13      Lodging & Hotel Accommodations              [X] YES  [ ] NO     ${amount1}.00
--------------------------------------------------------------------------------
TOTAL EXPENSE REIMBURSEMENT CLAIMED:                                    ${total_exp}.00
--------------------------------------------------------------------------------

SECTION C: EMPLOYEE DECLARATION & SIGNATURE
I hereby certify that all listed expenses were incurred by me exclusively in the performance of official company duties and that all attached receipts are genuine and unaltered.

Employee Signature: ____________________________________    Date: {date_filled}

SECTION D: MANAGEMENT APPROVAL & AUDIT USE ONLY
Supervisor Review Decision: [X] APPROVED  [ ] REJECTED  [ ] REQUEST MORE INFO
Supervisor Signature: __________________________________    Approval Date: 2026-09-02
Accounts Payable Processing: Payment Voucher #PV-88192 | Disbursed via Direct Deposit
"""
    else:
        text = f"""
OFFICIAL ADMINISTRATIVE OPERATIONS DIVISION
{title}
Document Control Identification: {claim_id}

SECTION 1: APPLICANT / REQUESTER GENERAL INFORMATION
Full Legal Name: {emp_name}
Corporate Identification Code: EMP-{random.randint(10000, 99999)}
Assigned Department: {dept}
Submission Date: {date_filled}
Contact Phone: (555) 014-9920 | Internal Email: {emp_name.lower().replace(' ', '.')}@enterprise.internal

SECTION 2: QUESTIONNAIRE & REGULATORY CHECKLIST
Please review each statement and mark the applicable checkbox:
1. Is this an initial application or an amendment?
   [X] Initial Submission     [ ] Annual Amendment     [ ] Renewal
2. Have all prerequisites and required background documents been attached?
   [X] YES - All attached    [ ] NO - Pending review
3. Request Type Classification:
   [ ] General Administrative [X] Specialized Operations [ ] Compliance Review

SECTION 3: MANDATORY APPLICANT CERTIFICATION
I acknowledge and certify under penalty of administrative disciplinary action that all declarations and information provided herein are accurate, verifiable, and made in good faith.

Applicant Signature: ___________________________________    Date: {date_filled}
Print Full Name: {emp_name}

SECTION 4: OFFICIAL AUDIT AND COMPLIANCE USE ONLY
Reviewer Verification Status:
[X] APPROVED FOR PROCESSING    [ ] REJECTED / NON-COMPLIANT    [ ] AUDIT HOLD
Compliance Officer Signature: ___________________________    Date: {date_filled}
Notes / Operational Conditions: Application verified against internal records. Cleared for processing.
"""
    return clean_document_text(text)


def generate_and_save_all(samples_per_class: int = 120):
    print("=" * 60)
    print(f"GENERATING ENTERPRISE DOCUMENT DATASET ({samples_per_class} samples/class)...")
    print("=" * 60)

    # Ensure directories exist
    invoices_dir = DATA_RAW_DIR / "invoices"
    contracts_dir = DATA_RAW_DIR / "contracts"
    forms_dir = DATA_RAW_DIR / "forms"

    for d in [invoices_dir, contracts_dir, forms_dir, DATA_PROCESSED_DIR]:
        d.mkdir(parents=True, exist_ok=True)

    all_data = []

    # 1. Invoices
    print(f"Generating {samples_per_class} INVOICE samples...")
    for i in range(samples_per_class):
        text = generate_invoice_sample(i + 1)
        doc_id = f"inv_{i + 1:03d}"
        file_path = invoices_dir / f"{doc_id}.txt"
        file_path.write_text(text, encoding="utf-8")
        all_data.append({"id": doc_id, "label": "INVOICE", "text": text, "source": f"raw/invoices/{doc_id}.txt"})

    # 2. Contracts
    print(f"Generating {samples_per_class} CONTRACT samples...")
    for i in range(samples_per_class):
        text = generate_contract_sample(i + 1)
        doc_id = f"contract_{i + 1:03d}"
        file_path = contracts_dir / f"{doc_id}.txt"
        file_path.write_text(text, encoding="utf-8")
        all_data.append({"id": doc_id, "label": "CONTRACT", "text": text, "source": f"raw/contracts/{doc_id}.txt"})

    # 3. Forms
    print(f"Generating {samples_per_class} FORM samples...")
    for i in range(samples_per_class):
        text = generate_form_sample(i + 1)
        doc_id = f"form_{i + 1:03d}"
        file_path = forms_dir / f"{doc_id}.txt"
        file_path.write_text(text, encoding="utf-8")
        all_data.append({"id": doc_id, "label": "FORM", "text": text, "source": f"raw/forms/{doc_id}.txt"})

    print(f"\nTotal raw samples generated: {len(all_data)}")

    # Stratified Split: 70% train, 15% val, 15% test
    # Per class: 84 train, 18 val, 18 test
    train_data = []
    val_data = []
    test_data = []

    for label in ["INVOICE", "CONTRACT", "FORM"]:
        class_samples = [d for d in all_data if d["label"] == label]
        random.shuffle(class_samples)

        n_total = len(class_samples)
        n_train = int(n_total * TRAIN_RATIO)
        n_val = int(n_total * VAL_RATIO)
        # remainder to test
        train_split = class_samples[:n_train]
        val_split = class_samples[n_train:n_train + n_val]
        test_split = class_samples[n_train + n_val:]

        train_data.extend(train_split)
        val_data.extend(val_split)
        test_data.extend(test_split)

    # Shuffle each split
    random.shuffle(train_data)
    random.shuffle(val_data)
    random.shuffle(test_data)

    # Save to processed JSONL
    def save_jsonl(filepath: Path, items: List[Dict]):
        with open(filepath, "w", encoding="utf-8") as f:
            for item in items:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")

    train_file = DATA_PROCESSED_DIR / "train.jsonl"
    val_file = DATA_PROCESSED_DIR / "val.jsonl"
    test_file = DATA_PROCESSED_DIR / "test.jsonl"

    save_jsonl(train_file, train_data)
    save_jsonl(val_file, val_data)
    save_jsonl(test_file, test_data)

    # Save dataset manifest
    manifest = {
        "dataset_name": "enterprise-document-classification",
        "version": "1.0.0",
        "random_seed": RANDOM_SEED,
        "classes": ["INVOICE", "CONTRACT", "FORM"],
        "class_distribution": {
            "INVOICE": samples_per_class,
            "CONTRACT": samples_per_class,
            "FORM": samples_per_class,
        },
        "total_samples": len(all_data),
        "splits": {
            "train": {
                "count": len(train_data),
                "by_class": {lbl: sum(1 for d in train_data if d["label"] == lbl) for lbl in ["INVOICE", "CONTRACT", "FORM"]},
                "ratio": TRAIN_RATIO,
                "file": str(train_file),
            },
            "validation": {
                "count": len(val_data),
                "by_class": {lbl: sum(1 for d in val_data if d["label"] == lbl) for lbl in ["INVOICE", "CONTRACT", "FORM"]},
                "ratio": VAL_RATIO,
                "file": str(val_file),
            },
            "test": {
                "count": len(test_data),
                "by_class": {lbl: sum(1 for d in test_data if d["label"] == lbl) for lbl in ["INVOICE", "CONTRACT", "FORM"]},
                "ratio": TEST_RATIO,
                "file": str(test_file),
            },
        },
    }
    manifest_path = DATA_PROCESSED_DIR / "dataset_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print("\nDataset generation and splitting complete!")
    print(f"  Train:      {len(train_data)} samples ({manifest['splits']['train']['by_class']})")
    print(f"  Validation: {len(val_data)} samples ({manifest['splits']['validation']['by_class']})")
    print(f"  Test:       {len(test_data)} samples ({manifest['splits']['test']['by_class']})")
    print(f"  Manifest:   {manifest_path}")


if __name__ == "__main__":
    generate_and_save_all(120)
