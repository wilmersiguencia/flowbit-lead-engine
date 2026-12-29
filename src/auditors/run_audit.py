import csv
import sys
from pathlib import Path

from src.auditors.website_auditor import audit_leads

ROOT = Path(__file__).resolve().parents[2]

entrada = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "raw" / "prospects.csv"
salida = ROOT / "data" / "processed" / "leads_auditados.csv"

with open(entrada, newline="", encoding="utf-8-sig") as f:
    leads = list(csv.DictReader(f))

resultado = audit_leads(leads)

campos = []
for fila in resultado:
    for campo in fila:
        if campo not in campos:
            campos.append(campo)

with open(salida, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=campos)
    writer.writeheader()
    writer.writerows(resultado)

print(f"\nListo: {len(resultado)} leads guardados en {salida}")