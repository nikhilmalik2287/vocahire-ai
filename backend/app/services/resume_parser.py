"""Resume intelligence: safe PDF text extraction and structured profile building.

The PDF is parsed in memory with pypdf (no execution of embedded content, no
external tools) and discarded afterwards; only extracted text and structure are stored.
"""

from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass, field

from pydantic import BaseModel, Field
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.providers.base import LLMProvider, ProviderError
from app.schemas.resume import LLMEntry, LLMResumeProfile, LLMSkill

log = logging.getLogger(__name__)
MAX_PAGES = 10
MIN_TEXT = 80


class ResumeError(ValueError):
    pass


def extract_pdf_text(data: bytes, max_bytes: int) -> tuple[str, int]:
    if len(data) > max_bytes:
        raise ResumeError(f"File is larger than {max_bytes // (1024 * 1024)} MB")
    if not data.startswith(b"%PDF-"):
        raise ResumeError("File is not a valid PDF")
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            raise ResumeError("Password-protected PDFs are not supported")
        pages = len(reader.pages)
        if pages > MAX_PAGES:
            raise ResumeError(f"Resume has {pages} pages; the limit is {MAX_PAGES}")
        text = "\n".join((p.extract_text() or "") for p in reader.pages)
    except ResumeError:
        raise
    except (PdfReadError, Exception) as e:  # malformed files must not crash the API
        raise ResumeError("Could not read this PDF. Try exporting it again from your editor.") from e
    text = re.sub(r"[ \t]+", " ", text).replace("\x00", "")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) < MIN_TEXT:
        raise ResumeError("No readable text found. Scanned/image-only PDFs are not supported yet (no OCR).")
    return text[:40000], pages


# ---------------- skills dictionary for heuristic extraction ----------------
SKILLS: dict[str, tuple[str, ...]] = {
    "language": ("python", "java", "javascript", "typescript", "c++", "c#", "go", "golang", "rust", "kotlin", "swift",
                 "scala", "r", "matlab", "php", "ruby", "sql", "bash", "dart"),
    "framework": ("react", "angular", "vue", "next.js", "node.js", "express", "django", "flask", "fastapi", "spring",
                  "spring boot", ".net", "tailwind", "flutter", "react native", "redux", "graphql"),
    "ml": ("machine learning", "deep learning", "pytorch", "tensorflow", "keras", "scikit-learn", "nlp",
           "computer vision", "transformers", "hugging face", "llm", "langchain", "langgraph", "xgboost", "opencv",
           "reinforcement learning", "neural networks", "gnn", "rag"),
    "data": ("pandas", "numpy", "spark", "hadoop", "postgresql", "mysql", "mongodb", "redis", "elasticsearch",
             "tableau", "power bi", "excel", "data analysis", "statistics", "etl", "airflow", "kafka"),
    "cloud": ("aws", "azure", "gcp", "google cloud", "docker", "kubernetes", "terraform", "linux", "ci/cd",
              "github actions", "jenkins", "firebase", "vercel"),
    "tool": ("git", "github", "jira", "figma", "postman", "rest", "api", "microservices", "system design", "oop",
             "data structures", "algorithms", "testing", "pytest", "jest", "agile"),
    "soft": ("leadership", "communication", "teamwork", "mentoring", "project management"),
}
_SECTION = re.compile(r"^\s*(education|academic|experience|work experience|employment|internships?|projects?|"
                      r"skills|technical skills|certifications?|achievements|publications)\s*:?\s*$", re.I)


def _find_skill(text_l: str, skill: str) -> str | None:
    pat = rf"(?<![a-z0-9+#.]){re.escape(skill)}(?![a-z0-9+#])"
    m = re.search(pat, text_l)
    if not m:
        return None
    a, b = max(0, m.start() - 50), min(len(text_l), m.end() + 50)
    return text_l[a:b].replace("\n", " ").strip()


def heuristic_profile(text: str) -> LLMResumeProfile:
    tl = text.lower()
    skills = []
    for cat, names in SKILLS.items():
        for n in names:
            if n == "r" or n == "go":
                ok = re.search(rf"(?<![a-z]){n}(?:,|\s*\(|\s+programming|\s+language)", tl)
                ev = ok.group(0) if ok else None
            else:
                ev = _find_skill(tl, n)
            if ev:
                skills.append(LLMSkill(name=n.title() if len(n) > 3 else n.upper(), category=cat, evidence=ev[:300]))

    sections: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        m = _SECTION.match(line)
        if m:
            h = m.group(1).lower()
            current = ("education" if h.startswith(("education", "academic")) else
                       "project" if h.startswith("project") else
                       "experience" if h.startswith(("experience", "work", "employment", "intern")) else None)
            continue
        if current and line.strip():
            sections.setdefault(current, []).append(line.strip())
    entries: list[LLMEntry] = []
    date = re.compile(r"((?:19|20)\d{2}\s*[-–—to]+\s*(?:(?:19|20)\d{2}|present|current|now))", re.I)
    for kind, lines in sections.items():
        for line in lines:
            if len(line) < 6 or line.startswith(("•", "-", "*", "◦")) or len(entries) >= 30:
                continue
            period = date.search(line)
            title = date.sub("", line).strip(" ,|-–")
            if 4 <= len(title) <= 200:
                entries.append(LLMEntry(kind=kind, title=title[:300], period=period.group(1) if period else None))
    first_line = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    top = ", ".join(s.name for s in skills[:8])
    summary = (f"[Demo extraction] Resume with {len(skills)} recognised skills"
               + (f" including {top}" if top else "") + f", {sum(e.kind == 'project' for e in entries)} project "
               f"and {sum(e.kind == 'experience' for e in entries)} experience entries detected.")
    return LLMResumeProfile(summary=summary, headline=first_line[:200] or None, skills=skills[:60], entries=entries[:40])


SYSTEM = """You extract structured data from a resume. Copy facts exactly as written; never infer or invent
skills, employers, dates, degrees or projects that are not explicitly in the text. For each skill, "evidence" must be
a short phrase copied from the resume showing it. The summary is 2-4 neutral sentences in third person."""


@dataclass
class ParsedResume:
    profile: LLMResumeProfile
    method: str
    notes: list[str] = field(default_factory=list)


async def build_profile(llm: LLMProvider, text: str) -> ParsedResume:
    if llm.is_mock:
        return ParsedResume(heuristic_profile(text), "demo:heuristic")
    try:
        prof = await llm.complete_json(SYSTEM, f"Resume text:\n\"\"\"{text[:24000]}\"\"\"", LLMResumeProfile,
                                       temperature=0.0)
    except ProviderError as e:
        log.warning("LLM resume extraction failed: %s", e)
        return ParsedResume(heuristic_profile(text), "fallback:heuristic",
                            ["AI extraction unavailable; used rule-based extraction."])
    # anti-hallucination: keep only skills that are actually present in the text
    tl = text.lower()
    kept, dropped = [], 0
    for s in prof.skills:
        if s.name.lower() in tl or (s.evidence and s.evidence.lower()[:40] in tl):
            kept.append(s)
        else:
            dropped += 1
    prof.skills = kept
    notes = [f"Discarded {dropped} skill(s) not found in the resume text."] if dropped else []
    return ParsedResume(prof, llm.name, notes)


class LLMPersonalized(BaseModel):
    class Item(BaseModel):
        question: str = Field(max_length=400)
        topic: str = Field(max_length=120)
        based_on: str = Field(max_length=200, description="Resume item this question is anchored in, quoted")

    questions: list[Item] = Field(min_length=3, max_length=8)


async def personalized_questions(llm: LLMProvider, skills: list[str], entries: list[tuple[str, str]],
                                 role: str | None) -> list[dict]:
    if llm.is_mock or not (skills or entries):
        out = []
        for kind, title in entries[:3]:
            if kind == "project":
                out.append({"question": f"Walk me through your project '{title}'. What was your role and the hardest "
                                        "technical decision?", "topic": "Projects", "based_on": title})
            elif kind == "experience":
                out.append({"question": f"What was your biggest contribution in '{title}', and how did you measure "
                                        "its impact?", "topic": "Experience", "based_on": title})
        for s in skills[:5 - len(out)]:
            out.append({"question": f"You list {s} on your resume. Describe a problem you solved with it and the "
                                    "trade-offs you considered.", "topic": s, "based_on": s})
        return out
    user = (f"Target role: {role or 'not specified'}\nSkills: {', '.join(skills[:30])}\n"
            "Entries:\n" + "\n".join(f"- {k}: {t}" for k, t in entries[:15]) +
            "\nWrite 5 interview questions anchored in these specific resume items.")
    res = await llm.complete_json("You write personalised interview questions grounded only in the given resume "
                                  "facts.", user, LLMPersonalized, temperature=0.6)
    return [q.model_dump() for q in res.questions]
