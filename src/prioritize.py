import csv
from pathlib import Path


SOURCE = Path("data/processed/prospects_audited.csv")
DESTINATION = Path("data/processed/prospects_prioritized.csv")

FIELDS = [
    "company_name",
    "category",
    "phone",
    "website",
    "website_status",
    "http_status",
    "contact_email",
    "has_contact_form",
    "has_contact_link",
    "is_sponsored",
    "niche_match",
    "lead_score",
    "commercial_priority",
    "qualification_reason",
    "google_maps_url",
]


def as_bool(value):
    return str(value).strip().lower() in {"true", "1", "yes", "si", "sí"}


def matches_roofing(category, company_name):
    text = f"{category or ''} {company_name or ''}".lower()

    roofing_terms = (
        "roof",
        "roofing",
        "roofer",
        "cubierta",
        "cubiertas",
        "tejado",
        "techado",
        "techo",
    )

    return any(term in text for term in roofing_terms)


def prioritize(row):
    company = row.get("company_name", "")
    category = row.get("category", "")
    website_status = (row.get("website_status") or "").lower()
    sponsored = as_bool(row.get("is_sponsored"))
    niche_match = matches_roofing(category, company)

    score = 0
    reasons = []

    if sponsored:
        return {
            **row,
            "niche_match": niche_match,
            "lead_score": 0,
            "commercial_priority": "exclude_sponsored",
            "qualification_reason": "Sponsored result; excluded from organic shortlist.",
        }

    if not niche_match:
        return {
            **row,
            "niche_match": False,
            "lead_score": 0,
            "commercial_priority": "exclude_out_of_niche",
            "qualification_reason": "Roofing relevance not established from name/category.",
        }

    score += 50
    reasons.append("Matches roofing niche")

    if website_status == "no_website":
        score += 20
        reasons.append(
            "No website URL was captured; confirm manually before outreach"
        )
        priority = "verify_first"

    elif website_status in {
        "connection_error",
        "not_found",
        "server_error",
        "restricted",
        "http_error",
    }:
        score += 15
        reasons.append(
            f"Website check returned {website_status}; retry and verify manually"
        )
        priority = "verify_first"

    elif website_status == "online":
        has_email = bool((row.get("contact_email") or "").strip())
        has_form = as_bool(row.get("has_contact_form"))
        has_link = as_bool(row.get("has_contact_link"))

        if not has_email and not has_form and not has_link:
            score += 15
            reasons.append(
                "No contact option detected on inspected page; inspect manually"
            )
            priority = "review_opportunity"
        else:
            reasons.append(
                "Website responded and at least one contact signal was detected"
            )
            priority = "lower_priority"

    else:
        reasons.append("Website status needs manual verification")
        priority = "verify_first"

    return {
        **row,
        "niche_match": niche_match,
        "lead_score": score,
        "commercial_priority": priority,
        "qualification_reason": "; ".join(reasons),
    }


def main():
    if not SOURCE.exists():
        raise SystemExit(
            f"Missing {SOURCE}. Run the website audit first."
        )

    with SOURCE.open(newline="", encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))

    results = [prioritize(row) for row in rows]

    priority_order = {
        "verify_first": 0,
        "review_opportunity": 1,
        "lower_priority": 2,
        "exclude_out_of_niche": 3,
        "exclude_sponsored": 4,
    }

    results.sort(
        key=lambda row: (
            priority_order.get(row["commercial_priority"], 99),
            -int(row["lead_score"]),
            row.get("company_name", "").lower(),
        )
    )

    DESTINATION.parent.mkdir(parents=True, exist_ok=True)

    with DESTINATION.open(
        "w", newline="", encoding="utf-8-sig"
    ) as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()

        for row in results:
            writer.writerow({
                field: row.get(field, "")
                for field in FIELDS
            })

    print("\n===== LEAD ENGINE: PRIORITIZATION =====")
    print(f"Records processed: {len(results)}")

    for status in priority_order:
        count = sum(
            row["commercial_priority"] == status
            for row in results
        )
        print(f"{status}: {count}")

    print("\n===== FIRST PROSPECTS TO REVIEW =====")
    for row in results:
        if row["commercial_priority"] in {
            "verify_first",
            "review_opportunity",
        }:
            print(
                f"- {row.get('company_name')} | "
                f"score={row['lead_score']} | "
                f"{row['commercial_priority']} | "
                f"{row['qualification_reason']}"
            )

    print(f"\nCSV saved: {DESTINATION}")


if __name__ == "__main__":
    main()
