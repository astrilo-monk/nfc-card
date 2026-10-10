"""CSV export, PDF reports, QR codes and printable QR posters."""

import csv
import io
from datetime import datetime
from pathlib import Path

import segno
from fpdf import FPDF
from fpdf.fonts import FontFace

from app.db import utcnow
from app.models import Business, Review
from app.services.analysis import THEME_LABELS, theme_summary, top_terms
from app.services.stats import overview

FONT_DIR = Path(__file__).resolve().parent.parent / "fonts"
BRAND = "ReviewPilot"
INK, MUTED, ACCENT = (24, 32, 38), (100, 110, 118), (15, 118, 110)

# --- CSV ----------------------------------------------------------------------------------------------

CSV_COLUMNS = ["review_id", "source", "location", "author", "rating", "sentiment", "themes", "ticked", "review_date",
               "text", "owner_reply", "owner_reply_date"]


def _safe(value) -> str:
    """Neutralise spreadsheet formula injection (=, +, -, @ at the start of a cell)."""
    s = "" if value is None else str(value)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def reviews_csv(reviews: list[Review]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_COLUMNS)
    for r in reviews:
        w.writerow([_safe(v) for v in (
            r.id, r.source, r.location.name, r.author_name, r.rating, r.sentiment,
            "; ".join(THEME_LABELS.get(t["theme"], t["theme"]) + f" ({t['polarity']})" for t in r.themes or []),
            ", ".join(r.issues or []),
            r.review_created_at.isoformat(), r.text, r.owner_reply_text or "",
            r.owner_reply_at.isoformat() if r.owner_reply_at else "")])
    return "﻿" + buf.getvalue()  # BOM so Excel opens UTF-8 (Hindi/Bengali) correctly


# --- PDF base -------------------------------------------------------------------------------------------


class _PDF(FPDF):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.add_font("Noto", "", FONT_DIR / "NotoSans-Regular.ttf")
        self.add_font("Noto", "B", FONT_DIR / "NotoSans-Bold.ttf")
        self.add_font("NotoDeva", "", FONT_DIR / "NotoSansDevanagari-Regular.ttf")
        self.add_font("NotoBeng", "", FONT_DIR / "NotoSansBengali-Regular.ttf")
        self.set_fallback_fonts(["NotoDeva", "NotoBeng"], exact_match=False)
        self.set_text_shaping(True)  # correct Devanagari/Bengali conjuncts (uses uharfbuzz)
        self.set_font("Noto", size=10)
        self.set_text_color(*INK)


class ReportPDF(_PDF):
    def footer(self):
        self.set_y(-12)
        self.set_font("Noto", size=8)
        self.set_text_color(*MUTED)
        self.cell(0, 6, f"{BRAND} report  ·  Page {self.page_no()}/{{nb}}", align="C")

    def h2(self, text: str):
        self.ln(4)
        self.set_font("Noto", "B", 13)
        self.set_text_color(*INK)
        self.cell(0, 8, text, new_x="LMARGIN", new_y="NEXT")
        self.set_font("Noto", size=10)

    def para(self, text: str, color=INK, size=10):
        self.set_font("Noto", size=size)
        self.set_text_color(*color)
        self.multi_cell(0, 5.2, text, new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(*INK)

    def grid(self, rows: list[list], widths: tuple, header=True):
        with self.table(col_widths=widths, line_height=6, first_row_as_headings=header,
                           headings_style=FontFace(emphasis="BOLD", color=MUTED), borders_layout="HORIZONTAL_LINES") as t:
            for row in rows:
                r = t.row()
                for v in row:
                    r.cell(str(v))


def _fmt_date(d: datetime | None) -> str:
    return d.strftime("%d %b %Y") if d else "—"


def build_report_pdf(business: Business, reviews: list[Review], date_from: datetime | None,
                     date_to: datetime | None, insight: dict | None, google_connected: bool) -> bytes:
    pdf = ReportPDF(format="A4")
    pdf.set_auto_page_break(True, margin=16)
    pdf.set_margins(16, 16, 16)
    pdf.add_page()

    pdf.set_font("Noto", "B", 20)
    pdf.cell(0, 10, business.name, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Noto", size=11)
    pdf.set_text_color(*MUTED)
    period = f"{_fmt_date(date_from)} – {_fmt_date(date_to)}" if date_from or date_to else "All time"
    pdf.cell(0, 6, f"Review & reputation report  ·  Period: {period}  ·  Generated {_fmt_date(utcnow())}",
             new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(*INK)

    stats = overview(reviews)
    src = stats["sources"]
    pdf.h2("Data coverage")
    parts = [f"{src.get('qr', 0)} from your QR page", f"{src.get('google', 0)} synced from Google",
             f"{src.get('csv', 0)} imported from CSV"]
    if src.get("sample"):
        parts.append(f"{src['sample']} SAMPLE reviews (demo data, not real customers)")
    coverage = f"{stats['total']} reviews in this period: " + ", ".join(parts) + "."
    if stats["total"]:
        coverage += f" Earliest {_fmt_date(reviews[0].review_created_at)}, latest {_fmt_date(reviews[-1].review_created_at)}."
    if not google_connected:
        coverage += " Google Business Profile is not connected, so live Google data is not included."
    pdf.para(coverage, MUTED)

    if not reviews:
        pdf.h2("No reviews in this period")
        pdf.para("There is nothing to analyse for the selected dates. Try a wider date range, connect Google "
                 "Business Profile, or import reviews from a CSV file.")
        return bytes(pdf.output())

    pos_pct = round(100 * stats["sentiment"]["positive"] / stats["total"])
    pdf.h2("Summary")
    pdf.grid([["Total reviews", "Average rating", "Positive sentiment", "Google reply rate"],
               [stats["total"], f"{stats['average_rating']:.2f} / 5", f"{pos_pct}%",
                f"{stats['response_rate']}%" if stats["response_rate"] is not None else "n/a"]], (1, 1, 1, 1))

    pdf.h2("Rating distribution")
    maxc = max(stats["rating_distribution"].values()) or 1
    for star in ("5", "4", "3", "2", "1"):
        c = stats["rating_distribution"][star]
        y = pdf.get_y()
        pdf.cell(18, 6, f"{star} star")
        pdf.set_fill_color(*ACCENT)
        if c:
            pdf.rect(pdf.l_margin + 20, y + 1.2, 120 * c / maxc, 3.6, style="F")
        pdf.set_x(pdf.l_margin + 145)
        pdf.cell(0, 6, f"{c}  ({round(100 * c / stats['total'])}%)", new_x="LMARGIN", new_y="NEXT")
    pdf.set_fill_color(255, 255, 255)

    s = stats["sentiment"]
    pdf.h2("Sentiment breakdown")
    pdf.para(f"Positive {s['positive']}  ·  Neutral {s['neutral']}  ·  Negative {s['negative']}   "
             "(keyword- and rating-based classification)", MUTED)
    if stats["sentiment_change"]:
        ch = stats["sentiment_change"]
        pdf.para(f"Average rating moved from {ch['earlier_avg_rating']} (earlier half of the period) to "
                 f"{ch['recent_avg_rating']} (recent half); positive share {ch['earlier_positive_pct']}% to "
                 f"{ch['recent_positive_pct']}%.")

    pdf.h2(f"Trend by {stats['series_granularity']}")
    pdf.grid([["Period", "Reviews", "Avg rating", "Positive"]] +
              [[p["period"], p["count"], p["avg_rating"] or "—", f"{p['positive_pct']}%" if p["positive_pct"] is not None else "—"]
               for p in stats["series"][-12:]],
              (2, 1, 1, 1))

    themes = theme_summary(reviews)
    if themes:
        pdf.h2("Common themes (observed keyword mentions)")
        pdf.grid([["Theme", "Mentions", "Positive", "Negative"]] +
                  [[t["label"], t["mentions"], t["positive"], t["negative"]] for t in themes], (3, 1, 1, 1))
        pdf.h2("Representative excerpts")
        for t in themes[:4]:
            pdf.set_font("Noto", "B", 10)
            pdf.cell(0, 6, t["label"], new_x="LMARGIN", new_y="NEXT")
            for ex in (t["positive_examples"][:1] + t["negative_examples"][:1]):
                pdf.para(f"{ex['rating']}/5  “{ex['text']}”", MUTED, 9.5)

    terms = top_terms(reviews, 10)
    if terms:
        pdf.h2("Frequently mentioned words")
        pdf.para(", ".join(f"{t['term']} ({t['reviews']})" for t in terms))

    pdf.h2("Recommended actions")
    if insight and insight.get("recommendations"):
        pdf.para(f"AI interpretation generated {insight['generated_at'][:10]} from the reviews above. "
                 "Check it against the excerpts before acting.", MUTED, 9)
        for rec in insight["recommendations"]:
            pdf.para(f"• [{rec['priority']}] {rec['action']} — {rec['rationale']}")
    else:
        negatives = [t for t in themes if t["negative"]]
        if negatives:
            pdf.para("Based on the themes customers complained about most (no AI insight generated for this period):", MUTED, 9)
            for t in sorted(negatives, key=lambda t: -t["negative"])[:4]:
                pdf.para(f"• {t['label']}: {t['negative']} negative mention(s). Review these with your team.")
        else:
            pdf.para("No recurring complaints were found in this period.")
    return bytes(pdf.output())


# --- QR codes ------------------------------------------------------------------------------------------


def qr_png(url: str, scale: int = 10) -> bytes:
    buf = io.BytesIO()
    segno.make(url, error="m").save(buf, kind="png", scale=scale, border=2)
    return buf.getvalue()


def qr_svg(url: str) -> bytes:
    buf = io.BytesIO()
    segno.make(url, error="m").save(buf, kind="svg", scale=10, border=2, xmldecl=True)
    return buf.getvalue()


_POSTER_TEXT = {
    "en": ("Enjoyed your visit?", "Scan to share your experience on Google"),
    "hi": ("आपका अनुभव कैसा रहा?", "स्कैन करें और Google पर अपना अनुभव साझा करें"),
    "bn": ("আপনার অভিজ্ঞতা কেমন ছিল?", "স্ক্যান করে Google-এ আপনার অভিজ্ঞতা জানান"),
}


def qr_poster_pdf(business: Business, location_name: str, url: str) -> bytes:
    """A5 counter card for printing."""
    pdf = _PDF(format="A5")
    pdf.set_auto_page_break(False)
    pdf.add_page()
    w = pdf.w
    pdf.set_fill_color(*_hex(business.brand_color))
    pdf.rect(0, 0, w, 6, style="F")
    pdf.set_y(16)
    pdf.set_font("Noto", "B", 22)
    pdf.multi_cell(0, 10, business.name, align="C", new_x="LMARGIN", new_y="NEXT")
    if location_name and location_name != business.name:
        pdf.set_font("Noto", size=11)
        pdf.set_text_color(*MUTED)
        pdf.cell(0, 6, location_name, align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(*INK)
    langs = ["en"] + ([business.default_language] if business.default_language != "en" else [])
    pdf.ln(4)
    for lang in langs:
        title, sub = _POSTER_TEXT[lang]
        pdf.set_font("Noto", "B", 15)
        pdf.cell(0, 8, title, align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Noto", size=11)
        pdf.cell(0, 6, sub, align="C", new_x="LMARGIN", new_y="NEXT")
    size = 80
    pdf.image(io.BytesIO(qr_png(url, 12)), x=(w - size) / 2, y=pdf.get_y() + 6, w=size, h=size)
    pdf.set_y(pdf.get_y() + size + 10)
    pdf.set_font("Noto", size=9)
    pdf.set_text_color(*MUTED)
    pdf.cell(0, 5, url, align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 5, "You post the review yourself on Google. Every rating is welcome.", align="C")
    return bytes(pdf.output())


def _hex(color: str) -> tuple[int, int, int]:
    c = color.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
