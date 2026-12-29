# FlowBit Lead Engine

**Business Prospecting & Website Intelligence Platform**

FlowBit Lead Engine is a Python-based business prospecting and website intelligence tool designed to collect business information, inspect company websites, identify publicly available contact signals, and organize potential business opportunities.

The platform combines browser automation, website auditing, data processing, and CSV reporting into a practical prospecting workflow.

## Features

### Business Prospecting

- Automated business discovery through Google Maps using Playwright.
- Collection of business names, categories, phone numbers, ratings, websites, and Google Maps links.
- Configurable search queries and maximum results.

### Website Intelligence

- Website availability and HTTP status inspection.
- HTTPS and SSL certificate validation.
- Response time measurement.
- Public email and contact information detection.
- Contact form and contact link detection.
- Mobile viewport inspection.
- Basic HTTP security header analysis.
- Automated audit notes and opportunity signals.

### Lead Analysis

- Heuristic lead scoring.
- Prospect priority classification.
- Identification of websites requiring manual review.
- Separate experimental commercial prioritization rules for roofing businesses.

### Data Export

- CSV export of original business information.
- CSV export of website audit results.
- Preservation of dynamically generated audit fields.

## Technology Stack

- Python
- Playwright
- Chromium
- CSV
- urllib
- HTMLParser

## Project Structure

```text
flowbit-lead-engine/
├── data/
│   ├── raw/
│   └── processed/
├── src/
│   ├── auditors/
│   ├── exporters/
│   ├── models/
│   ├── processors/
│   ├── scrapers/
│   ├── main.py
│   └── prioritize.py
├── requirements.txt
└── README.md
```

## Installation

### 1. Clone the repository

```bash
git clone YOUR_REPOSITORY_URL
cd flowbit-lead-engine
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate it:

**macOS / Linux**

```bash
source .venv/bin/activate
```

**Windows**

```bash
.venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Install the Playwright browser

```bash
playwright install chromium
```

## Usage

Run the application from the project root:

```bash
python -m src.main
```

Specify a custom business search:

```bash
python -m src.main --query "roofing contractors Houston Texas" --max-results 20
```

View available options:

```bash
python -m src.main --help
```

## Output Files

| File                                       | Description                                             |
| ------------------------------------------ | ------------------------------------------------------- |
| `data/raw/prospects.csv`                   | Original business prospect data                         |
| `data/processed/prospects_audited.csv`     | Website audit results                                   |
| `data/processed/prospects_prioritized.csv` | Experimental roofing-specific commercial prioritization |

## Lead Scoring

The website audit generates heuristic scores and priority classifications based on observable website signals.

These scores are intended to support prospect research and manual review. They do not represent conversion probabilities, verified vulnerabilities, or guaranteed commercial opportunities.

The separate commercial prioritization module currently uses roofing-specific matching rules.

## Current Limitations

- Google Maps page structure and selectors may change.
- Some websites restrict automated requests or block inspection.
- Restricted websites cannot be fully inspected.
- Contact information detection is limited to publicly accessible content.
- Security header checks are basic indicators, not comprehensive security assessments.
- Commercial prioritization is currently specialized for roofing.
- The current release uses a command-line interface and CSV reporting.

## Responsible Use

Use this tool responsibly and comply with applicable laws, website terms of service, privacy requirements, and rate limits.

Only publicly accessible business information is targeted. Audit results should be manually verified before commercial outreach.

## Project Status

**Version 1.0 — Initial portfolio release**

Developed as a practical demonstration of Python automation, browser-based business discovery, website intelligence, and data processing.

---

**Developed by FlowBit**

Systems · Automation · Data · Software Engineering
