"""Render publication charts directly from results.csv with Pillow."""

import csv
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
rows = [
    {k: int(v) for k, v in row.items()}
    for row in csv.DictReader((HERE / "results.csv").open())
]
ink = "#102338"
blue = "#1554D1"
green = "#007763"
orange = "#BA441F"
muted = "#465A6B"
line = "#D6DEE5"
paper = "#F6F8FA"


def font(size, bold):
    name = "/System/Library/Fonts/HelveticaNeue.ttc"
    if Path(name).exists():
        return ImageFont.truetype(name, size, index=int(bold))
    return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", size)


def text(x, y, value, size=26, color=ink, bold=False, anchor="lm"):
    draw.text((x, y), str(value), fill=color, font=font(size, bold), anchor=anchor)


def start(number, title, subtitle, height):
    global image, draw
    image = Image.new("RGB", (1400, height), paper)
    draw = ImageDraw.Draw(image)
    text(55, 51, "SANDCASTLE     /     ROUTER STUDY", 21, blue, True)
    text(1345, 51, f"FIG.  0{number}", 21, blue, True, "rm")
    draw.line((55, 85, 1345, 85), line, 2)
    text(55, 144, title, 46, ink, True)
    text(55, 203, subtitle, 26, muted)


def save(name):
    image.save(HERE / (name + ".png"), optimize=True)


base = rows[3]
n = base["pools"]
reject = base["refusals"]
lower = base["cheaper"]
assert (
    base["baseline_ineligible"] == reject and lower == base["different_both_eligible"]
)
start(
    1,
    "When did the decision change?",
    f"{n} three-model pools  /  5¢ limit  /  complete metrics",
    546,
)
x = 55
for count, label, color in [
    (n - lower - reject, "Same choice", blue),
    (lower, "Cheaper choice", green),
    (reject, "Refusal", orange),
]:
    w = round(1290 * count / n)
    draw.rectangle((x, 269, x + w - 4, 350), fill=color)
    text(x + w / 2, 309, count, 37, "white", True, "mm")
    x += w
for i, (count, label, color) in enumerate(
    [
        (n - lower - reject, "Same choice", blue),
        (lower, "Cheaper choice", green),
        (reject, "Refusal", orange),
    ]
):
    x = 55 + i * 440
    text(x, 420, f"{count / n:.1%}", 49, color, True)
    text(x, 483, label, 27, ink, True)
save("decisions")

start(
    2,
    "How often could the strict router choose?",
    "Share of pools with at least one eligible model. Each bar starts at zero.",
    678,
)
for col, (heading, group) in enumerate(
    [
        ("Price cap  /  complete metrics", rows[:5]),
        ("Missing data  /  5¢ cap", [base] + rows[5:]),
    ]
):
    x = 55 + col * 665
    text(x, 278, heading, 29, ink, True)
    for i, r in enumerate(group):
        y = 350 + 62 * i
        v = 1 - r["refusals"] / r["pools"]
        text(x, y, f"{r['missing']} of 3" if col else f"{r['cap_cents']}¢", 25)
        left = x + 100
        draw.rectangle((left, y - 15, left + 365, y + 15), fill=line)
        if v:
            draw.rectangle(
                (left, y - 15, left + round(365 * v), y + 15),
                fill=blue if col == 0 else green,
            )
        text(x + 590, y, f"{v:.1%}", 27, ink, True, "rm")
save("coverage")

common = n - reject
before = base["baseline_cents_both_eligible"]
after = before - base["saved_cents"]
start(
    3,
    "What did the selected models cost?",
    f"Sum of input prices across {common} pools where both choices qualified. Each counts once.",
    570,
)
for i, (name, amount, color) in enumerate(
    [("Sandcastle", before, blue), ("Strict router", after, green)]
):
    y = 300 + i * 96
    text(55, y, name, 29, ink, True)
    draw.rectangle(
        (301, y - 27, 301 + round(800 * amount / before), y + 27), fill=color
    )
    text(1338, y, f"${amount / 100:.2f}", 40, color, True, "rm")
draw.line((55, 466, 1345, 466), line, 2)
text(
    55,
    512,
    f"${(before - after) / 100:.2f} lower ({1 - after / before:.1%}) in this synthetic mix. No billing data was used.",
    27,
    muted,
    True,
)
save("cost")
