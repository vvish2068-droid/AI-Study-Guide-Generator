"""Step 5 - Turn a study pack into a formatted PDF and a flashcard CSV."""
import csv
import io
from datetime import date
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (KeepTogether, ListFlowable, ListItem, PageBreak,
                                Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)

LETTERS = "ABCD"
ACCENT = colors.HexColor("#2F5D8A")


def _p(text: str, style) -> Paragraph:
    return Paragraph(escape(str(text)), style)


# ---------------------------------------------------------------- CSV
def mcqs_to_csv(mcqs: list[dict], include_header: bool = False) -> str:
    """Front/Back/Tags CSV. Works with Anki (File > Import) and Quizlet (paste/import).

    Anki: leave 'include header' OFF so the header isn't imported as a card.
    """
    buf = io.StringIO()
    w = csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator="\n")
    if include_header:
        w.writerow(["Front", "Back", "Tags"])
    for q in mcqs:
        front = q["question"] + "\n\n" + "\n".join(
            f"{LETTERS[i]}) {o}" for i, o in enumerate(q["options"]))
        k = q["correct_index"]
        back = f"{LETTERS[k]}) {q['options'][k]}\n\n{q['explanation']}"
        tag = q.get("topic", "").strip().replace(" ", "_")
        w.writerow([front, back, tag])
    return buf.getvalue()


# ---------------------------------------------------------------- PDF
def _styles():
    ss = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=ss["Title"], textColor=ACCENT, fontSize=22,
                                alignment=TA_LEFT, spaceAfter=4),
        "meta": ParagraphStyle("m", parent=ss["Normal"], textColor=colors.grey, fontSize=9,
                               spaceAfter=10),
        "h1": ParagraphStyle("h1", parent=ss["Heading1"], textColor=ACCENT, fontSize=15,
                             spaceBefore=14, spaceAfter=6),
        "h2": ParagraphStyle("h2", parent=ss["Heading2"], fontSize=11.5, spaceBefore=8,
                             spaceAfter=3),
        "body": ParagraphStyle("b", parent=ss["Normal"], fontSize=10, leading=14),
        "q": ParagraphStyle("q", parent=ss["Normal"], fontSize=10, leading=14,
                            fontName="Helvetica-Bold", spaceBefore=8, spaceAfter=2),
        "opt": ParagraphStyle("o", parent=ss["Normal"], fontSize=10, leading=13,
                              leftIndent=14),
        "small": ParagraphStyle("s", parent=ss["Normal"], fontSize=9.5, leading=13,
                                textColor=colors.HexColor("#333333")),
    }


def _bullets(items, style):
    return ListFlowable(
        [ListItem(_p(i, style), leftIndent=12) for i in items],
        bulletType="bullet", start="\u2022", leftIndent=12)


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.grey)
    canvas.drawString(18 * mm, 10 * mm, "Study Guide Generator")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


def build_pdf(pack: dict) -> bytes:
    s = _styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=18 * mm, title=pack["title"])
    st = []
    st.append(_p(pack["title"], s["title"]))
    st.append(_p(f"{pack['difficulty'].title()} level  |  Source: {pack['source_name']}  |  "
                 f"{date.today():%d %b %Y}", s["meta"]))

    # 1. Summary
    st.append(_p("1. Summary Notes", s["h1"]))
    for sec in pack["summary_sections"]:
        st.append(KeepTogether([_p(sec["heading"], s["h2"]), _bullets(sec["points"], s["body"])]))

    # 2. Study order
    st.append(_p("2. Suggested Study Order", s["h1"]))
    rows = [[_p("#", s["small"]), _p("Topic", s["small"]), _p("Why", s["small"]),
             _p("Min", s["small"])]]
    for i, step in enumerate(pack["study_order"], 1):
        rows.append([_p(i, s["small"]), _p(step["topic"], s["small"]),
                     _p(step["reason"], s["small"]), _p(step["minutes"], s["small"])])
    t = Table(rows, colWidths=[9 * mm, 48 * mm, 100 * mm, 14 * mm], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E3ECF5")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BBBBBB")),
        ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    st.append(t)

    # 3. Glossary
    st.append(_p("3. Key Terms Glossary", s["h1"]))
    rows = [[_p(g["term"], ParagraphStyle("gt", parent=s["small"], fontName="Helvetica-Bold")),
             _p(g["definition"], s["small"])]
            for g in sorted(pack["glossary"], key=lambda g: g["term"].lower())]
    t = Table(rows, colWidths=[45 * mm, 126 * mm])
    t.setStyle(TableStyle([
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, colors.HexColor("#F4F7FA")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    st.append(t)

    # 4. MCQs (questions only - answers are in the key)
    st.append(PageBreak())
    st.append(_p("4. Practice MCQs", s["h1"]))
    for n, q in enumerate(pack["mcqs"], 1):
        block = [_p(f"Q{n}. {q['question']}", s["q"])]
        block += [_p(f"{LETTERS[i]})  {o}", s["opt"]) for i, o in enumerate(q["options"])]
        st.append(KeepTogether(block))

    # 5. Short answers (questions)
    st.append(_p("5. Short-Answer Questions", s["h1"]))
    for n, q in enumerate(pack["short_answers"], 1):
        st.append(KeepTogether([_p(f"SA{n}. {q['question']}", s["q"]), Spacer(1, 18)]))

    # Answer key
    st.append(PageBreak())
    st.append(_p("Answer Key", s["h1"]))
    st.append(_p("MCQ answers and explanations", s["h2"]))
    for n, q in enumerate(pack["mcqs"], 1):
        k = q["correct_index"]
        st.append(KeepTogether([
            _p(f"Q{n}: {LETTERS[k]}) {q['options'][k]}", s["q"]),
            _p(q["explanation"], s["small"])]))
    st.append(_p("Short-answer model answers", s["h2"]))
    for n, q in enumerate(pack["short_answers"], 1):
        st.append(KeepTogether([
            _p(f"SA{n}. {q['question']}", s["q"]),
            _p(q["model_answer"], s["small"]),
            Spacer(1, 3),
            _p("Key points:", ParagraphStyle("kp", parent=s["small"], fontName="Helvetica-Oblique")),
            _bullets(q["key_points"], s["small"])]))

    doc.build(st, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()