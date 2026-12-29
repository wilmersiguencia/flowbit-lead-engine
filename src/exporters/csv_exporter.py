import csv
from pathlib import Path


PREFERRED_FIELDS = [
    "company_name",
    "industry",
    "category",
    "city",
    "state",
    "address",
    "website",
    "website_status",
    "http_status",
    "final_url",
    "uses_https",
    "ssl_valid",
    "response_ms",
    "page_title",
    "contact_email",
    "has_contact_form",
    "has_contact_link",
    "has_click_to_call",
    "mobile_friendly",
    "missing_security_headers",
    "pitch_angle",
    "lead_score",
    "audit_notes",
    "priority",
    "phone",
    "rating",
    "review_count",
    "google_maps_url",
    "is_sponsored",
    "status",
]


def save_leads_to_csv(leads, filepath="data/raw/prospects.csv"):
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)

    rows = []

    for lead in leads:
        row = dict(lead)
        row.setdefault("status", "new")
        rows.append(row)

    available_fields = {
        field
        for row in rows
        for field in row
    }

    ordered_fields = [
        field for field in PREFERRED_FIELDS
        if field in available_fields
    ]

    extra_fields = sorted(
        available_fields - set(ordered_fields)
    )

    fieldnames = ordered_fields + extra_fields

    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames,
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nCSV saved: {path}")
    print(f"Leads saved: {len(rows)}")
    print(f"Fields exported: {len(fieldnames)}")
