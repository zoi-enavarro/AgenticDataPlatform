"""Writes tests/eval/rfq_sample.xlsx: a made-up RFQ workbook in the layout of the real one (knowledge/rfq.yaml).

The eval (and `adk web` on a laptop) read it when SGB_RFQ_FILE is not set, so the pipeline's eval gate can run the
full negotiation case without the confidential workbook. Every supplier, price and volume here is invented.

    uv run python tests/eval/make_rfq_sample.py
"""

from __future__ import annotations

from pathlib import Path

import openpyxl

OUT = Path(__file__).resolve().parent / "rfq_sample.xlsx"
HEADER = ["Region", "SSG-BU", "SSG-Plant", "Period", "Supplier", "Core", "Grade", "Nego Start-Price\n(per kg)",
          "CBAM incl. in Price", "Price \n(per kg)", "Incoterm", "Price  Basis", "Allocated\n(kg)", "Actual\n(kg)"]
PERIODS = ["2024Q4", "2025Q1", "2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3", "2026Q4"]
GRADES = {"M080": 0.40, "M095": 0.20, "M120": 0.0}  # grade premium over M120, EUR per kg
# (supplier, base price EUR/kg for M120, change per quarter, plant, allocated kg per quarter)
SUPPLIERS = [
    ("Sample Steel A, IT", 3.40, 0.03, "SGB-DE", 120_000),
    ("Sample Steel B, DE", 3.55, 0.02, "SGB-DE", 90_000),
    ("Sample Steel C, CN", 2.30, -0.01, "SGB-DE", 150_000),
    ("Sample Steel D, CN", 2.45, 0.00, "SGB-CZ", 80_000),
    ("Sample Steel E, SK", 3.10, 0.02, "SGB-CZ", 60_000),
    ("Sample Steel F, JP", 3.70, 0.01, "SGB-DE", 40_000),
]


def rows() -> list[list]:
    out = []
    for q, period in enumerate(PERIODS):
        for supplier, base, step, plant, allocated in SUPPLIERS:
            for grade, premium in GRADES.items():
                price = round(base + premium + step * q, 2)
                out.append(["EU", "DRY", plant, period, supplier, "Assembled Core", grade, round(price + 0.08, 2),
                            "yes" if supplier.endswith(("CN", "SK", "JP")) else "n/a", price, "DAP",
                            "Date of Delivery", allocated // 3, 0])
    return out


def main() -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Cores_Data"
    ws.cell(row=2, column=4, value="SAMPLE DATA - made-up suppliers, prices and volumes (eval only)")
    for c, h in enumerate(HEADER, start=1):
        ws.cell(row=16, column=c, value=h)
    for r, values in enumerate(rows(), start=17):
        for c, v in enumerate(values, start=1):
            ws.cell(row=r, column=c, value=v)
    wb.save(OUT)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
