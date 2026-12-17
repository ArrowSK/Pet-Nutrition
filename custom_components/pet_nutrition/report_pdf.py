"""Generate self-contained A4 reports in memory, on a worker thread."""

from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from threading import Lock
from zoneinfo import ZoneInfo
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

_LOCK = Lock()
INK = "#14323A"
GREEN = "#006D62"
MUTED = "#49626A"
PALE = "#E8F4F1"
LINE = "#CFDFDE"
WHITE = "#FFFFFF"
OCHRE = "#914817"
WIDTH, HEIGHT = A4
LEFT, RIGHT = 38, WIDTH - 38


def fmt(value):
    return "—" if value is None else f"{value:.2f}".rstrip("0").rstrip(".")


def day(value):
    return date.fromisoformat(value).strftime("%d %b %Y")


def make_pdf(data, appendix=False):
    """ReportLab font registration and subsetting are process-global."""
    with _LOCK:
        for face in ("Regular", "Bold"):
            if "PN" + face not in pdfmetrics.getRegisteredFontNames():
                path = Path(__file__).parent / "fonts" / f"Roboto-{face}.ttf"
                pdfmetrics.registerFont(TTFont("PN" + face, str(path)))
        return _render(data, appendix)


def _render(data, appendix):
    stream = BytesIO()
    c = Canvas(stream, pagesize=A4, pageCompression=1)
    c.setTitle("Nutrition and weight | " + data["pet"])
    c.setAuthor("Pet Nutrition")
    rows = data["rows"]
    start, end = rows[0]["day"], rows[-1]["day"]
    span = day(start) + " – " + day(end)
    generated = datetime.now(ZoneInfo(data["timezone"])).strftime("%d %b %Y %H:%M")

    def text(x, y, value, size=10, color=INK, bold=False, width=515, right=False):
        face = "PNBold" if bold else "PNRegular"
        value = " ".join(str(value).split())
        if pdfmetrics.stringWidth(value, face, size) > width:
            value = value[: int(width * 3 / size)]
            while value and pdfmetrics.stringWidth(value + "…", face, size) > width:
                value = value[:-1]
            value += "…"
        c.setFillColor(color)
        c.setFont(face, size)
        (c.drawRightString if right else c.drawString)(x, HEIGHT - y, value)

    def box(x, y, w, h, color, radius=0):
        c.setFillColor(color)
        c.roundRect(x, HEIGHT - y - h, w, h, radius, fill=1, stroke=0)

    def rule(y):
        box(LEFT, y, RIGHT - LEFT, 0.65, LINE)

    def header(title):
        box(LEFT, 32, 5, 16, GREEN, 2)
        text(51, 44, "PET NUTRITION    /    VETERINARY REPORT", 10, GREEN, True)
        text(RIGHT, 44, span, 10, MUTED, True, right=True)
        text(LEFT, 83, title, 26, INK, True, RIGHT - LEFT)
        rule(797)
        text(
            LEFT,
            815,
            f"Prepared {generated}   ·   {data['timezone']}   ·   Owner and device records",
            8.5,
            MUTED,
            width=460,
        )
        text(RIGHT, 815, f"{c.getPageNumber():02d}", 9, GREEN, True, right=True)

    def total(group, key):
        values = [r[key] for r in group if r[key] is not None]
        return sum(values) if values else None

    def chart(key, top, color):
        values = [(i, r[key]) for i, r in enumerate(rows) if r[key] is not None]
        if not values:
            box(LEFT, top, 519, 68, "#F3F7F7", 7)
            text(
                52,
                top + 29,
                "No dated weigh-ins in this period."
                if key == "weight"
                else "No calorie estimates in this period.",
                11,
                INK,
                True,
            )
            text(
                52,
                top + 48,
                "Profile weight is excluded."
                if key == "weight"
                else "Missing and overlapping records are excluded.",
                10,
                MUTED,
            )
            return
        high = max(v for _, v in values)
        low = min(v for _, v in values)
        if key == "weight":
            high, low = high + 0.05, low - 0.05
        else:
            high, low = max(1, high), 0
        for n in (0, 0.5, 1):
            y = top + 60 * n
            box(88, y, 469, 0.6, LINE)
            text(81, y + 3, fmt(high - (high - low) * n), 8.5, MUTED, right=True)
        step = 469 / len(rows)
        for i, v in values:
            x = 88 + (i + 0.5) * step
            y = top + 60 * (high - v) / (high - low)
            if key == "weight":
                c.setFillColor(color)
                c.circle(x, HEIGHT - y, 2.7, fill=1, stroke=0)
            else:
                w = min(27, step * 0.78)
                box(x - w / 2, y, w, max(1, top + 60 - y), color)
        text(88, top + 76, day(start), 8.5, MUTED)
        text(RIGHT, top + 76, day(end), 8.5, MUTED, right=True)

    header(data["pet"] + "   /   Nutrition and weight")
    logged = sum(r["diary"] is not None or r["feeder"] is not None for r in rows)
    usable = sum(r["estimate"] is not None for r in rows)
    overlaps = sum(r["overlap"] for r in rows)
    weights = [r for r in rows if r["weight"] is not None]
    avg = total(rows, "estimate") / usable if usable else None
    box(LEFT, 103, 519, 78, PALE, 10)
    for x, label, value, caption in (
        (
            51,
            "Days with food records",
            f"{logged} / {len(rows)}",
            "Partial days included",
        ),
        (
            219,
            "Mean estimated energy",
            fmt(avg) + " kcal/day" if usable else "—",
            f"Based on {usable} days",
        ),
        (
            399,
            "Last measured weight",
            fmt(weights[-1]["weight"]) + " kg" if weights else "—",
            day(weights[-1]["day"]) if weights else "No dated measurement",
        ),
    ):
        text(x, 124, label, 9, MUTED, True)
        text(x, 149, value, 17, GREEN, True, 150)
        text(x, 168, caption, 9, MUTED)
    text(LEFT, 211, "Daily energy estimate", 15, INK, True)
    text(
        RIGHT,
        211,
        "kcal   /   Blank dates have no usable estimate",
        9,
        MUTED,
        right=True,
    )
    chart("estimate", 232, GREEN)
    text(LEFT, 343, "Measured weight", 15, INK, True)
    text(
        RIGHT,
        343,
        "Daily median in kg   ·   Target "
        + (fmt(data["target"]) + " kg" if data["target"] else "not set"),
        9,
        MUTED,
        right=True,
    )
    chart("weight", 364, "#315A93")
    text(LEFT, 478, "Food records", 15, INK, True)
    text(RIGHT, 478, "Totals for selected dates", 9, MUTED, right=True)
    box(LEFT, 491, 519, 23, PALE, 4)
    for x, label in [
        (48, "Source"),
        (345, "Days"),
        (445, "Grams"),
        (546, "Energy (kcal)"),
    ]:
        text(x, 507, label, 9, GREEN, True, right=x != 48)
    for i, (label, key) in enumerate(
        [
            ("Feeder · dry food", "feeder"),
            ("Diary · dry food", "dry"),
            ("Diary · wet food", "wet"),
            ("Diary · treats", "treat"),
        ]
    ):
        y = 531 + i * 23
        text(48, y, label)
        text(345, y, sum(r[key] is not None for r in rows), right=True)
        text(445, y, fmt(total(rows, key)), right=True)
        text(546, y, fmt(total(rows, key + "_kcal")), right=True)
        rule(y + 7)
    names = list(dict.fromkeys(label for row in rows for label in row["labels"]))
    text(LEFT, 629, "Recorded foods", 10, INK, True)
    for i, label in enumerate(names[:3] or ["No named diary entries in this period."]):
        text(LEFT, 645 + i * 14, label, 9, MUTED, width=500)
    if len(names) > 3:
        text(
            LEFT,
            687,
            f"+ {len(names) - 3} more foods. See the detailed export for all entries.",
            9,
            MUTED,
        )
    box(LEFT, 701, 519, 82, "#FCF3E9", 8)
    text(50, 720, "How to interpret this report", 10, OCHRE, True)
    text(
        50,
        736,
        f"Feeder calories use the current dry food setting ({fmt(data['density'])} kcal/100 g). Diary meals use saved labels.",
        9,
    )
    text(
        50,
        751,
        f"{overlaps} days with possible dry food overlap excluded from energy estimates. Source totals stay separate.",
        9,
    )
    text(
        50,
        766,
        "Counter estimates on days without events. Intake unverified. Missing days excluded from mean."
        if any(r.get("source") == "counter" for r in rows) else
        "Intake is unverified. Missing days are excluded from the mean. Feeder history may be incomplete.",
        9,
    )
    c.showPage()
    if appendix:
        # Keep small weekly and monthly tables together. Repeat column headings
        # on each page when exporting up to 400 days of observations.
        def history_page():
            header(data["pet"] + "   /   Food and energy")
            text(
                LEFT,
                107,
                "Weeks start on Monday. Dates are limited to the selected range. Partial days count.",
                9,
                MUTED,
            )
            text(
                LEFT,
                122,
                "Days = included / selected. Averages exclude missing days and possible dry food overlaps.",
                9,
                MUTED,
            )
            return 151

        y = history_page()
        for mode, title in (("month", "Monthly"), ("week", "Weekly")):
            for index, period in enumerate(data["periods"][mode]):
                new_page = y > 748 or (index == 0 and y > 686)
                if new_page:
                    c.showPage()
                    y = history_page()
                if index == 0 or new_page:
                    text(LEFT, y, title + " totals", 13, INK, True)
                    box(LEFT, y + 9, 519, 22, PALE, 4)
                    for x, label in zip(
                        (46, 239, 306, 380, 462, 548),
                        ("Period", "Days", "Food g", "g/day", "Est. kcal", "kcal/day"),
                    ):
                        text(x, y + 24, label, 9, GREEN, True, right=x != 46)
                    y += 48
                start_label, end_label = day(period["start"]), day(period["end"])
                label = (
                    start_label
                    if start_label == end_label
                    else start_label + " – " + end_label
                )
                text(46, y, label, 9)
                text(
                    239,
                    y,
                    f"{period['included']}/{period['days']}",
                    9,
                    MUTED,
                    right=True,
                )
                for x, key in zip(
                    (306, 380, 462, 548), ("grams", "avg_g", "estimate", "avg_kcal")
                ):
                    text(
                        x,
                        y,
                        fmt(period[key]),
                        9,
                        GREEN if key in ("grams", "estimate") else INK,
                        True,
                        right=True,
                    )
                rule(y + 7)
                y += 22
            y += 20
        c.showPage()
        for offset in range(0, len(rows), 23):
            header(data["pet"] + "   /   Daily records")
            text(
                LEFT,
                106,
                "Mass in grams · Energy in kcal · Weight in kg · * Possible dry food overlap · — Missing",
                9,
                MUTED,
            )
            box(LEFT, 120, 519, 24, PALE, 4)
            points = (46, 168, 228, 280, 332, 404, 474, 548)
            for x, label in zip(
                points,
                (
                    "Date",
                    "Feeder",
                    "Diary dry",
                    "Wet",
                    "Treats",
                    "Total g",
                    "Est. kcal",
                    "Weight",
                ),
            ):
                text(x, 136, label, 9, GREEN, True, right=x != 46)
            for i, r in enumerate(rows[offset : offset + 23]):
                y = 162 + 27 * i
                text(46, y, day(r["day"]), 9)
                for x, key in zip(
                    points[1:],
                    ("feeder", "dry", "wet", "treat", "grams", "estimate", "weight"),
                ):
                    text(
                        x,
                        y,
                        "*"
                        if key in ("grams", "estimate") and r["overlap"]
                        else fmt(r[key]),
                        9,
                        right=True,
                    )
                rule(y + 8)
            c.showPage()
        for offset in range(0, len(names), 25):
            header(data["pet"] + "   /   Diary foods")
            text(LEFT, 107, "Food name, category and label energy density", 10, MUTED)
            for i, label in enumerate(names[offset : offset + 25]):
                text(LEFT, 135 + i * 26, label, 10)
                rule(143 + i * 26)
            c.showPage()
    c.save()
    return stream.getvalue()
