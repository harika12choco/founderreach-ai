"""Extract editable, source-grounded CV suggestions."""
import re
from io import BytesIO
from pathlib import Path

from matching import NEGATION, contains, positive_clauses

PROFILE_FIELDS = {
    "name": "Full name", "education": "Education", "degree": "Degree", "skills": "Skills",
    "technologies": "Technologies", "companies": "Previous companies", "experience": "Experience",
    "internships": "Internship experience", "projects": "Projects", "interests": "Interests",
    "roles": "Preferred roles", "industries": "Preferred industries", "locations": "Preferred locations",
    "intro": "Personal introduction", "activities": "Extracurricular activities",
}
SYNTHETIC_SAMPLE = {
    "name": "Demo Candidate",
    "education": "B.Tech Computer Science",
    "skills": "Python, FastAPI, SQL, Machine Learning",
    "experience": "Software engineering intern at a fictional analytics studio",
    "projects": "Python dashboard for synthetic voice transcripts",
    "roles": "AI Engineer, Backend Developer",
    "locations": "Bengaluru, Hyderabad",
}

TECH = ("Python", "React", "FastAPI", "JavaScript", "TypeScript", "SQL", "Machine Learning", "AI",
        "LangChain", "AWS", "MongoDB", "Docker", "Kubernetes", "PostgreSQL", "Java", "Go",
        "C++", "C#", "Node.js", "Redis", "Spark", "PyTorch", "TensorFlow", "Git", "Pandas",
        "Azure", "Flutter", "Django", "Ruby", "GraphQL", "LLM", "NLP", "Computer Vision")
HEADINGS = {
    "education": "education", "academic background": "education", "skills": "skills",
    "technical skills": "skills", "skills and tools": "skills", "technologies": "technologies", "experience": "experience",
    "work experience": "experience", "professional experience": "experience", "employment history": "experience",
    "internships": "internships", "internship experience": "internships",
    "projects": "projects", "personal projects": "projects", "academic projects": "projects", "selected projects": "projects", "interests": "interests",
    "extracurricular activities": "activities", "activities": "activities", "summary": "intro", "profile": "intro", "about me": "intro", "certifications": "",
    "awards": "", "languages": "", "achievements": "", "contact": "", "links": "",
}


PREFERENCES = {"preferred roles": "roles", "preferred job roles": "roles",
               "preferred industries": "industries", "preferred locations": "locations"}
ROLE_WORDS = re.compile(
    r"\b(?:developer|engineer|analyst|scientist|designer|manager|student|intern|consultant|architect|specialist)\b",
    re.I,
)
def extract_text(filename, content):
    if len(content) > 10 * 1024 * 1024:
        raise ValueError("CV files must be 10 MB or smaller.")
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(BytesIO(content))
        if reader.is_encrypted:
            raise ValueError("Upload an unlocked PDF.")
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        if not text.strip():
            raise ValueError("This PDF has no selectable text. Export a text-based PDF, run OCR, or enter your details manually.")
        return text
    if suffix == ".docx":
        from docx import Document

        document = Document(BytesIO(content))
        paragraphs = [p.text for p in document.paragraphs]
        cells = [cell.text for table in document.tables for row in table.rows for cell in row.cells]
        return "\n".join(paragraphs + cells)
    raise ValueError("Choose a PDF or DOCX file.")


def parse_profile(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        raise ValueError("No selectable text found. Enter your profile manually or upload a text-based CV.")
    first = lines[0]
    profile = {}
    if (2 <= len(first.split()) <= 5 and all(c.isalpha() or c in " .'-" for c in first)
            and not ROLE_WORDS.search(first) and not NEGATION.search(first)
            and first.lower() not in PREFERENCES
            and first.lower() not in HEADINGS and first.lower() not in {"curriculum vitae", "resume"}):
        profile["name"] = first
    section = ""
    for line in lines:
        label, _, value = line.partition(":")
        heading = label.strip(" •-*#–—\t").casefold()
        if heading in PREFERENCES:
            section = PREFERENCES[heading]
        elif heading in HEADINGS:
            section = HEADINGS[heading]
        elif section:
            value = line
        else:
            continue
        if section and value.strip():
            profile[section] = "\n".join(filter(None, (profile.get(section), value.strip())))
    for field in ("skills", "technologies"):
        if field in profile:
            profile[field] = ", ".join(positive_clauses(profile[field]))
    degree_pattern = re.compile(
        r"\b(?:B\.?[ ]?Tech|M\.?[ ]?Tech|B\.?[ ]?Sc|M\.?[ ]?Sc|B\.[ ]?E|MBA|MCA|BCA|Ph\.?D)\b",
        re.I,
    )
    for line in lines:
        degree = degree_pattern.search(line)
        if degree:
            profile["degree"] = degree.group()
            profile.setdefault("education", line)
            break
    evidence = " ".join(positive_clauses("\n".join(
        profile.get(field, "") for field in ("skills", "technologies", "experience", "internships", "projects", "intro")
    )))
    technologies = [term for term in TECH if contains(evidence, term)]
    if technologies:
        profile.setdefault("skills", ", ".join(technologies))
        profile.setdefault("technologies", ", ".join(technologies))
    experience = profile.get("experience", "").splitlines()
    if any(re.search(r"\bintern(?:ship)?\b", line, re.I) for line in experience):
        profile.setdefault("internships", "\n".join(
            line for line in experience if re.search(r"\bintern(?:ship)?\b", line, re.I)))
    companies = re.findall(r"\bat\s+([A-Z][\w&.-]*(?:[ \t]+[A-Z][\w&.-]*){0,4})",
                           "\n".join((profile.get("experience", ""), profile.get("internships", ""))))
    if companies:
        profile["companies"] = ", ".join(dict.fromkeys(companies))
    return profile
