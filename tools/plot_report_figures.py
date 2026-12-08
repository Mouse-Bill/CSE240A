"""Draw report and draft figures from measure_custom_banks.py JSON output."""

import argparse
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.pdfgen import canvas

INK = colors.HexColor("#202529")
GRID = colors.HexColor("#d0d5d9")
ACCENT = colors.HexColor("#17686b")
BASELINES = ("--gshare:13", "--tournament:9:10:10")
SERIES = ("Gshare", "Tournament", "Custom")
BAR_COLORS = ("#aeb9c4", "#657789", "#17686b")


def label(pdf, x, y, text, size=9, align="left"):
    pdf.setFillColor(INK)
    pdf.setFont("Helvetica", size)
    if align == "center":
        pdf.drawCentredString(x, y, text)
    elif align == "right":
        pdf.drawRightString(x, y, text)
    else:
        pdf.drawString(x, y, text)


def misprediction_rates(row):
    errors = row["baseline_comparison"]["baseline_errors"]
    counts = [errors[name] for name in BASELINES] + [row["misses"]]
    return [100 * count / row["branches"] for count in counts]


def rate_plot(rows, output):
    pdf = canvas.Canvas(str(output), pagesize=(242, 190), invariant=1)
    pdf.setTitle("Branch misprediction rates by trace")
    left, right, bottom = 25, 235, 23
    points_per_percent = 9
    group_width = (right - left) / len(rows)
    label(pdf, left, 161, "Misprediction rate (%)")
    for tick in range(0, 15, 2):
        y = bottom + tick * points_per_percent
        pdf.setStrokeColor(GRID)
        pdf.setLineWidth(0.4)
        pdf.line(left, y, right, y)
        label(pdf, left - 5, y - 2.7, str(tick), 8, "right")

    for index, row in enumerate(rows):
        center = left + group_width * (index + 0.5)
        for offset, rate, color in zip((-8, 0, 8), misprediction_rates(row), BAR_COLORS):
            pdf.setFillColor(colors.HexColor(color))
            pdf.rect(center + offset - 3.5, bottom, 7, rate * points_per_percent,
                     stroke=0, fill=1)
        label(pdf, center, 10, row["trace"], 9, "center")

    for x, name, color in zip((36, 95, 174), SERIES, BAR_COLORS):
        pdf.setFillColor(colors.HexColor(color))
        pdf.rect(x, 177, 8, 8, stroke=0, fill=1)
        label(pdf, x + 12, 176.5, name)
    pdf.save()


def draft_rate_plot(rows, output):
    """Regenerate the original Chinese draft chart."""
    draft_colors = ("#67748b", "#3479a5", "#197354")
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 750 370" role="img" aria-labelledby="title desc">',
        '  <title id="title">六个课程 trace 的分支误预测率</title>',
        '  <desc id="desc">每组从左到右为 Gshare、Tournament 和 Custom。六组中 Custom 的柱均最低，int_1 整体误预测率最高。</desc>',
        '  <rect width="750" height="370" fill="white"/>',
        '  <g font-family="system-ui, sans-serif" font-size="14" fill="#182535">',
        '    <text x="55" y="25" font-weight="600">误预测率（%）</text>',
    ]
    for tick in range(0, 15, 2):
        y = 301 - tick * 17
        svg.append(f'    <path d="M55 {y}H724" stroke="#dbe3eb"/>')
        svg.append(f'    <text x="45" y="{y + 5}" text-anchor="end">{tick}</text>')
    for index, row in enumerate(rows):
        center = 110 + 112 * index
        for offset, rate, color in zip((-32, -10, 12), misprediction_rates(row), draft_colors):
            height = rate * 17
            svg.append(f'    <rect x="{center + offset}" y="{301 - height:.3f}" '
                       f'width="20" height="{height:.3f}" fill="{color}"/>')
        svg.append(f'    <text x="{center}" y="324" text-anchor="middle">{row["trace"]}</text>')
    for x, name, color in zip((179, 318, 457), SERIES, draft_colors):
        svg.append(f'    <rect x="{x}" y="343" width="13" height="13" fill="{color}"/>')
        svg.append(f'    <text x="{x + 20}" y="355">{name}</text>')
    svg.extend(('  </g>', '</svg>'))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(svg) + "\n", encoding="utf-8")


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
    parser.add_argument("--draft-svg", type=Path, help="Also export the Chinese draft chart")
    args = parser.parse_args()
    rows = json.loads(args.measurements.read_text())
    args.output.mkdir(parents=True, exist_ok=True)
    rate_plot(rows, args.output / "trace-misprediction.pdf")
    history_plot(rows, args.output / "long-history.pdf")
    if args.draft_svg is not None:
        draft_rate_plot(rows, args.draft_svg)


if __name__ == "__main__":
    main()
