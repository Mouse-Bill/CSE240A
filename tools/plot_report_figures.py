"""Draw the report's PDF figures from measure_custom_banks.py JSON output."""

import argparse
import json
from math import log10
from pathlib import Path

from reportlab.lib import colors
from reportlab.pdfgen import canvas

INK = colors.HexColor("#202529")
GRID = colors.HexColor("#d0d5d9")
ACCENT = colors.HexColor("#17686b")
BASELINES = ("--gshare:13", "--tournament:9:10:10")


def label(pdf, x, y, text, size=9, align="left"):
    pdf.setFillColor(INK)
    pdf.setFont("Helvetica", size)
    if align == "center":
        pdf.drawCentredString(x, y, text)
    elif align == "right":
        pdf.drawRightString(x, y, text)
    else:
        pdf.drawString(x, y, text)


def marker(pdf, x, y, series):
    pdf.setLineWidth(0.9)
    pdf.setStrokeColor(INK if series < 2 else ACCENT)
    pdf.setFillColor(colors.white if series == 0 else INK if series == 1 else ACCENT)
    if series == 0:
        pdf.circle(x, y, 2.65, stroke=1, fill=1)
    elif series == 1:
        pdf.rect(x - 2.45, y - 2.45, 4.9, 4.9, stroke=1, fill=1)
    else:
        path = pdf.beginPath()
        path.moveTo(x, y + 3.9)
        path.lineTo(x + 3.15, y - 2.2)
        path.lineTo(x - 3.15, y - 2.2)
        path.close()
        pdf.drawPath(path, stroke=1, fill=1)


def rate_plot(rows, output):
    pdf = canvas.Canvas(str(output), pagesize=(242, 207), invariant=1)
    pdf.setTitle("Branch misprediction rates by trace")
    left, right = 35, 232

    def x(rate):
        return left + (right - left) * log10(rate / 0.05) / log10(20 / 0.05)

    for tick in (0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20):
        pdf.setStrokeColor(GRID)
        pdf.setLineWidth(0.4)
        pdf.line(x(tick), 40, x(tick), 175)
        label(pdf, x(tick), 27, f"{tick:g}", 8, "center")
    label(pdf, (left + right) / 2, 10, "Misprediction rate (%) on a log scale", 9, "center")

    for index, row in enumerate(rows):
        y = 164 - (index * 22)
        label(pdf, 29, y - 3, row["trace"], align="right")
        errors = row["baseline_comparison"]["baseline_errors"]
        counts = [errors[name] for name in BASELINES] + [row["misses"]]
        rates = [100 * count / row["branches"] for count in counts]
        for series, (rate, offset) in enumerate(zip(rates, (6, 0, -6))):
            marker(pdf, x(rate), y + offset, series)

    for series, (x_pos, name) in enumerate(
        ((38, "Gshare"), (99, "Tournament"), (174, "Custom"))
    ):
        marker(pdf, x_pos, 191, series)
        label(pdf, x_pos + 6, 188, name)
    pdf.save()


def history_plot(rows, output):
    pdf = canvas.Canvas(str(output), pagesize=(242, 181), invariant=1)
    pdf.setTitle("Use and impact of the 64- and 128-bit history banks")
    panels = (
        (37, 100, "Adoption (%)"),
        (138, 2.5, "Rate reduction (pp)"),
    )
    width = 72
    for panel_left, limit, title in panels:
        label(pdf, panel_left, 163, title)
        for fraction in (0, 0.5, 1):
            tick_x = panel_left + fraction * width
            pdf.setStrokeColor(GRID)
            pdf.setLineWidth(0.4)
            pdf.line(tick_x, 23, tick_x, 151)
            label(pdf, tick_x, 9, f"{fraction * limit:g}", 8, "center")

    for index, row in enumerate(rows):
        y = 140 - index * 22
        label(pdf, 30, y - 3, row["trace"], align="right")
        branches = row["branches"]
        adoption = 100 * sum(row["final"][5:]) / branches
        reduction = 100 * row["net"] / branches
        for (panel_left, limit, _), value, precision in zip(
            panels, (adoption, reduction), (2, 3)
        ):
            length = value / limit * width
            pdf.setFillColor(ACCENT)
            pdf.rect(panel_left, y - 3, length, 6, stroke=0, fill=1)
            label(pdf, panel_left + length + 3, y - 2.7, f"{value:.{precision}f}", 7.5)
    pdf.save()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("measurements", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = json.loads(args.measurements.read_text())
    args.output.mkdir(parents=True, exist_ok=True)
    rate_plot(rows, args.output / "trace-misprediction.pdf")
    history_plot(rows, args.output / "long-history.pdf")


if __name__ == "__main__":
    main()
