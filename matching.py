"""Explainable ranking over candidate preferences and editorial startup tags."""
import re

WEIGHTS = {"Skills": 40, "Role": 25, "Industry": 15, "Location": 10, "Experience": 10}
RECOMMENDED_SCORE = 50
ALIASES = {
    "js": "javascript", "nodejs": "node.js", "reactjs": "react", "react.js": "react",
    "postgres": "postgresql", "bengaluru": "bangalore", "full-stack developer": "full stack developer",
    "backend engineer": "backend developer", "artificial intelligence": "ai", "ml": "machine learning",
}


NEGATION = re.compile(
    r"\b(?:no|never|without|not|lack(?:s|ing)?|unfamiliar|haven['’]t|hasn['’]t|don['’]t|didn['’]t)\b",
    re.I,
)


def positive_clauses(value):
    clauses = re.split(r"[;\n!?]+|\.(?=\s|$)|\s+\b(?:but|however)\b\s+", value, flags=re.I)
    return [part.strip() for part in clauses if part.strip() and not NEGATION.search(part)]


MATCH_FIELDS = ("skills", "technologies", "roles", "industries", "locations", "experience", "internships", "projects")


def profile_match_blocker(profile):
    if not any(split_tags(profile.get(field)) for field in MATCH_FIELDS):
        return "Add skills, experience or job preferences in My Profile, then confirm and save your profile."
    if profile.get("confirmed") is not True:
        return "Review your saved details in My Profile, check the confirmation box, and save to see recommendations."
    return ""


def normalize(value):
    clean = " ".join(value.casefold().split())
    return ALIASES.get(clean, clean)


def split_tags(value):
    return list(dict.fromkeys(tag.strip() for tag in re.split(r"[,;\n|]+", value or "") if tag.strip()))


def contains(text, term):
    return bool(re.search(r"(?<![\w+#])" + re.escape(term) + r"(?![\w+#])", text, re.IGNORECASE))


def score_match(profile, startup):
    skills = {normalize(skill) for field in ("skills", "technologies") for skill in split_tags(profile.get(field))}
    unique_required = {}
    for skill in split_tags(startup["required_skills"]):
        unique_required.setdefault(normalize(skill), skill)
    required = list(unique_required.values())
    matching = [skill for skill in required if normalize(skill) in skills]
    missing = [skill for skill in required if normalize(skill) not in skills]

    def overlap(field, options):
        preferred = {normalize(item) for item in split_tags(profile.get(field))}
        return [item for item in split_tags(options) if normalize(item) in preferred]

    roles = overlap("roles", startup["hiring_roles"])
    industries = overlap("industries", startup["industry"])
    locations = overlap("locations", startup["headquarters"])
    experience_text = "\n".join(profile.get(field, "") for field in ("experience", "internships", "projects"))
    positive = positive_clauses(experience_text)
    evidence = []
    for skill in required:
        canonical = normalize(skill)
        terms = [skill, canonical, *(alias for alias, target in ALIASES.items() if target == canonical)]
        if any(contains(clause, term) for clause in positive for term in terms):
            evidence.append(skill)
    components = {
        "Skills": WEIGHTS["Skills"] * len(matching) / max(len(required), 1),
        "Role": WEIGHTS["Role"] * bool(roles),
        "Industry": WEIGHTS["Industry"] * bool(industries),
        "Location": WEIGHTS["Location"] * bool(locations),
        "Experience": WEIGHTS["Experience"] * min(len(evidence) / 2, 1),
    }
    company_context = " ".join(startup.get(field, "") for field in ("description", "industry", "required_skills"))
    interests = [interest for interest in split_tags(profile.get("interests"))
                 if contains(company_context, interest)]
    reasons = []
    for label, items in (("Shared skills", matching), ("Preferred roles", roles),
                         ("Preferred industry", industries), ("Interests reflected in company context", interests), ("Preferred location", locations),
                         ("Skills mentioned in projects or experience", evidence)):
        if items:
            reasons.append(f"{label} · {', '.join(items)}")
    return {**startup, "score": round(sum(components.values())), "components": components,
            "matching_skills": matching, "missing_skills": missing, "reasons": reasons,
            "matching_roles": roles}


def rank(profile, startups):
    return sorted((score_match(profile, startup) for startup in startups),
                  key=lambda row: (-row["score"], row["startup_name"].casefold()))


def filter_matches(matches, industry="", location="", role="", minimum=0, search="",
                   skill="", email_status="", data_confidence=""):
    wanted_skills = {normalize(tag) for tag in split_tags(skill)}
    return [
        row for row in matches
        if row["score"] >= minimum
        and (not industry or row["industry"] == industry)
        and (not location or normalize(location) in map(normalize, split_tags(row["headquarters"])))
        and (not role or normalize(role) in map(normalize, split_tags(row["hiring_roles"])))
        and wanted_skills.issubset({normalize(tag) for tag in split_tags(row["required_skills"])})
        and (not email_status or row["email_status"] == email_status)
        and (not data_confidence or confidence_for(row) == data_confidence)
        and search.casefold() in f"{row['startup_name']} {row['founder_name']}".casefold()
    ]


def confidence_for(row):
    levels = (row.get("data_confidence", "REVIEW"), row.get("founder_confidence", "REVIEW"))
    return next(level for level in ("REVIEW", "MEDIUM", "HIGH") if level in levels)
