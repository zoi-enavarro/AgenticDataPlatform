"""Writes tests/eval/goes_sample.xlsx: a made-up GOES master file in the layout of the real one (knowledge/goes_prices.yaml).

The eval (and `adk web` on a laptop) read it when SGB_GOES_FILE is not set, so the pipeline's eval gate can run the
full negotiation case without the confidential master file. Every mill, price and volume here is invented.

    uv run python tests/eval/make_goes_sample.py
"""

from __future__ import annotations

from pathlib import Path

import openpyxl

OUT = Path(__file__).resolve().parent / "goes_sample.xlsx"
HEADER = [None, "Year", "Semester", "Steel Mill", "Supply Chain", "Destination", "Mill Grade", "Contract NO", "Grade",
          "Harmonized Grade", "Trading House", "Width", "Contracted (MT)", "Currency", "Price", "Price in EUR",
          "Spend\n(local currency)", "Spend\n(EUR)"]
HALVES = ["2024H2", "2025H1", "2025H2", "2026H1", "2026H2"]
# (mill, harmonized grade, mill grade, base price EUR/t, change per half-year, tonnes)
SERIES = [
    ("TKES", "M070", "S-70", 3000, 40, 100),
    ("BAO", "M070", "S-70", 2400, -30, 200),
    ("JFE", "M070", "S-70", 2900, 20, 500),
    ("BAO", "M120", "S-120", 1900, -50, 200),
]


def main() -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "GOES Contract"
    ws.cell(row=2, column=3, value="Sample GOES pricing (made-up data)")
    for c, h in enumerate(HEADER, start=1):
        ws.cell(row=4, column=c, value=h)
    r = 5
    for mill, grade, mill_grade, base, step, tonnes in SERIES:
        for i, half in enumerate(HALVES):
            price = base + step * i
            values = [None, int(half[:4]), half, mill, mill, "DT Neumark", mill_grade, f"{half}-{mill}", f"{grade}-20", grade,
                      "No", "FW", tonnes, "EUR", price, price, price * tonnes, price * tonnes]
            for c, v in enumerate(values, start=1):
                ws.cell(row=r, column=c, value=v)
            r += 1
    wb.save(OUT)


if __name__ == "__main__":
    main()
