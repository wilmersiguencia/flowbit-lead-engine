import argparse

from src.scrapers.google_maps import search_google_maps
from src.auditors.website_auditor import audit_leads
from src.exporters.csv_exporter import save_leads_to_csv


def main():
    parser = argparse.ArgumentParser(
        description="FlowBit Lead Engine - Business prospecting and website auditing"
    )

    parser.add_argument(
        "--query",
        default="cleaning services Houston Texas",
        help="Business search query",
    )

    parser.add_argument(
        "--max-results",
        type=int,
        default=20,
        help="Maximum number of businesses to collect",
    )

    args = parser.parse_args()

    print("================================")
    print("      FLOWBIT LEAD ENGINE")
    print("================================")
    print(f"Search query: {args.query}")
    print(f"Maximum results: {args.max_results}")

    leads = search_google_maps(
        query=args.query,
        max_results=args.max_results,
    )

    print(f"\nBusinesses found: {len(leads)}")

    if not leads:
        print("No businesses found. Check the search query or scraper.")
        return

    save_leads_to_csv(
        leads,
        filepath="data/raw/prospects.csv",
    )

    print("\nStarting website audit...")
    audited_leads = audit_leads(leads)

    save_leads_to_csv(
        audited_leads,
        filepath="data/processed/prospects_audited.csv",
    )

    print("\n========== AUDIT SUMMARY ==========")

    status_counts = {}
    priority_counts = {}

    for lead in audited_leads:
        status = lead.get("website_status", "unknown")
        priority = lead.get("priority", "unknown")

        status_counts[status] = status_counts.get(status, 0) + 1
        priority_counts[priority] = priority_counts.get(priority, 0) + 1

    print("\nWebsite status:")
    for status, count in sorted(status_counts.items()):
        print(f"  {status}: {count}")

    print("\nLead priority:")
    for priority, count in sorted(priority_counts.items()):
        print(f"  {priority}: {count}")

    print("\n========== PROSPECTS TO REVIEW ==========")

    review_priorities = {
        "hot",
        "warm",
        "find_email",
        "retry",
        "find_website",
        "phone_only",
    }

    for lead in audited_leads:
        if lead.get("priority") in review_priorities:
            print(
                f"- {lead.get('company_name')} | "
                f"{lead.get('priority')} | "
                f"{lead.get('website_status')} | "
                f"{lead.get('website') or 'No website listed'}"
            )

    print("\nAudit completed.")
    print("Raw data: data/raw/prospects.csv")
    print("Audited data: data/processed/prospects_audited.csv")


if __name__ == "__main__":
    main()
