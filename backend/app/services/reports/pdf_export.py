"""PDF export of an interview report (ReportLab, no external services)."""

from __future__ import annotations

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models import InterviewQuestion, InterviewReport, InterviewSession, LearningRecommendation

ACCENT = colors.HexColor("#6D28D9")


def _p(text: str | None, style) -> Paragraph:
    return Paragraph(escape(text or "—"), style)


def render_pdf(session: InterviewSession, report: InterviewReport, questions: list[InterviewQuestion],
               recs: list[LearningRecommendation], candidate: str) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title="VocaHire AI interview report")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], textColor=ACCENT, fontSize=20, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=ACCENT, spaceBefore=10)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=10, leading=14)
    small = ParagraphStyle("s", parent=body, fontSize=8.5, textColor=colors.grey)
    cfg = session.config
    story = [
        Paragraph("VocaHire AI — Interview Report", h1),
        _p(f"{candidate} · {cfg.job_role} · {cfg.category.replace('_', ' ')} · {cfg.experience_level} · "
           f"{session.created_at:%d %b %Y}", small),
        _p("All scores are AI-generated estimates on a 0-10 scale to guide practice; they are not a hiring decision.",
           small),
        Spacer(1, 6),
        Paragraph("Summary", h2), _p(report.summary, body),
    ]

    def fmt(v: float | None) -> str:
        return f"{v:.1f}" if v is not None else "—"

    scores = [["Overall", "Technical", "Relevance", "Conceptual", "Problem-solving"],
              [fmt(report.overall_score), fmt(report.technical_score), fmt(report.relevance_score),
               fmt(report.conceptual_score), fmt(report.problem_solving_score)]]
    t = Table(scores, hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EDE9FE")),
                           ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C4B5FD")),
                           ("FONTSIZE", (0, 0), (-1, -1), 9), ("ALIGN", (0, 1), (-1, -1), "CENTER")]))
    story += [Paragraph("Scores", h2), t]

    c = report.communication or {}
    story += [Paragraph("Communication", h2),
              _p(f"Pace: {fmt(c.get('words_per_minute'))} wpm · Fillers per 100 words: "
                 f"{fmt(c.get('filler_per_100_words'))} · Avg answer length: {fmt(c.get('avg_answer_seconds'))} s",
                 body)]
    for tip in c.get("tips", []):
        story.append(_p(f"• {tip}", body))

    if report.missing_concepts:
        story += [Paragraph("Concepts to review", h2), _p(", ".join(report.missing_concepts), body)]

    if recs:
        story.append(Paragraph("Learning plan", h2))
        for r in sorted(recs, key=lambda r: r.priority):
            story += [_p(f"{r.priority}. {r.topic}", ParagraphStyle("t", parent=body, fontName="Helvetica-Bold")),
                      _p(r.explanation, body)]
            for q in r.practice_questions:
                story.append(_p(f"  – Practice: {q}", body))

    story.append(Paragraph("Transcript and feedback", h2))
    for q in questions:
        story.append(_p(f"Q{q.sequence}. [{q.topic}, difficulty {q.difficulty}] {q.text}",
                        ParagraphStyle("q", parent=body, fontName="Helvetica-Bold")))
        if q.answer:
            story.append(_p(f"Answer: {q.answer.transcript}", body))
            if q.answer.evaluation:
                e = q.answer.evaluation
                story.append(_p(f"Estimated score {e.score:.1f}/10 — {e.feedback}", small))
        story.append(Spacer(1, 4))
    doc.build(story)
    return buf.getvalue()
