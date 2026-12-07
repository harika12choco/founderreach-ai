"""Local outreach templates and a fixed-recipient SMTP test path."""
import smtplib
import ssl
from email.message import EmailMessage
from hmac import compare_digest

from directory_data import valid_email

from matching import contains, positive_clauses, split_tags


def compact(value, limit=30):
    words = value.split()
    return (" ".join(words[:limit]) + ("…" if len(words) > limit else "")).rstrip(".!?")


def generate(profile, match, variant=0):
    profile = profile if profile.get("confirmed") is True else {}
    company = match["startup_name"]
    first_names = match["founder_name"].split()
    name = first_names[0] if first_names else f"{company} team"
    role = next(iter(match["matching_roles"] or split_tags(profile.get("roles"))), "") if profile else ""
    education = compact(profile.get("education") or profile.get("degree") or "", 16)
    experience = positive_clauses(profile.get("experience") or profile.get("internships") or "")
    projects = [project.lstrip("•- ") for project in profile.get("projects", "").splitlines() if project.strip()]
    skills = ", ".join(match["matching_skills"][:4]) if profile else ""
    description = match["description"] if match.get("data_confidence") != "REVIEW" else ""
    context = compact(description, 26)
    interest = next((item for item in split_tags(profile.get("interests"))
                     if contains(f"{match['industry']} {context} {match['required_skills']}", item)), "")
    when_found = f"I came across {company} while looking for teams in {match['industry']}."
    direct = f"I'm reaching out to ask about contributing to {company}."
    opening = direct if variant % 2 else when_found
    founder_role = match.get("founder_role", "")
    if first_names and founder_role and match.get("founder_confidence") == "HIGH":
        opening += f" I wanted to reach out to you in your role as {founder_role}."
    if context:
        opening += f" I was interested in this part of your work: {context}."
    if interest and match.get("founder_confidence") == "HIGH" and contains(
        match.get("professional_background", ""), interest
    ):
        opening += f" Your professional background in {interest} also caught my attention."
    facts = []
    intro = compact(profile.get("intro", ""), 18)
    if intro:
        facts.append(f"{intro}.")
    if education:
        facts.append(f"My academic background is in {education}.")
    if experience:
        facts.append(f"My experience includes {compact(experience[0], 19)}.")
    if projects:
        best = max(projects, key=lambda project: sum(contains(project, skill) for skill in match["matching_skills"]))
        facts.append(f"One project I worked on was {compact(best, 16)}.")
    if skills:
        facts.append(f"I've worked with {skills}.")
    if interest:
        facts.append(f"I'm particularly interested in {interest}.")
    focus = f" in {role} work" if role else ""
    ask = (f"I'd like to learn where I could contribute{focus} and what your team is building next. "
           "Would you be open to a brief conversation? I'm happy to share my CV or a relevant work sample.")
    if not facts:
        facts.append("I'd be interested in learning how your team approaches the work and what skills you look for in early-career candidates.")
    subject = f"Exploring opportunities at {company}" if variant % 2 == 0 or not role else f"{role} inquiry · {company}"
    body = f"Hi {name},\n\n{opening}\n\n{' '.join(facts)}\n\n{ask}\n\nBest regards,\n{profile.get('name') or '[Your name]'}"
    return subject, body


GMAIL_HOST = "smtp.gmail.com"
GMAIL_PORT = 587
SMTP_KEYS = ("SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_USER", "SMTP_PASSWORD", "TEST_EMAIL")


def smtp_username(config):
    return (config.get("SMTP_USERNAME") or config.get("SMTP_USER") or "").strip()


def authorised_test_email(config):
    return (config.get("TEST_EMAIL") or smtp_username(config)).strip()


def smtp_configuration_issue(config):
    sender = smtp_username(config)
    inbox = authorised_test_email(config)
    password = config.get("SMTP_PASSWORD", "").strip()
    placeholder_addresses = {"your-address@gmail.com", "your-gmail-address@gmail.com", "mygmail@gmail.com"}
    placeholder_passwords = {"your-google-app-password", "my_google_app_password", "your-provider-app-password"}
    if (not sender or not password or sender.casefold() in placeholder_addresses
            or password.casefold() in placeholder_passwords):
        return "Gmail credentials are missing or still contain placeholders. Set SMTP_USERNAME and SMTP_PASSWORD."
    host = str(config.get("SMTP_HOST") or GMAIL_HOST).strip().casefold()
    port = str(config.get("SMTP_PORT") or GMAIL_PORT).strip()
    if host != GMAIL_HOST or port != str(GMAIL_PORT):
        return "Gmail SMTP must use smtp.gmail.com on port 587 with STARTTLS."
    if not valid_email(sender) or not valid_email(inbox) or sender.casefold() != inbox.casefold():
        return "Set SMTP_USERNAME to your Gmail address. If TEST_EMAIL is set, it must match that account."
    return ""


def smtp_ready(config):
    return not smtp_configuration_issue(config)


def operator_authorized(expected, provided):
    return bool(expected and provided and compare_digest(expected.encode(), provided.encode()))


class TestRecipientError(ValueError):
    """Safe validation feedback for the test form."""


def mailbox_identity(address):
    local, _, domain = address.strip().casefold().rpartition("@")
    if domain in ("gmail.com", "googlemail.com"):
        return f"{local.split('+', 1)[0].replace('.', '')}@gmail.com"
    return address.strip().casefold()


def is_founder_recipient(address, blocked_addresses):
    identity = mailbox_identity(address)
    return any(identity == mailbox_identity(blocked) for blocked in blocked_addresses)


def test_recipient(config, recipient, blocked_addresses):
    supplied = recipient.strip()
    if not valid_email(supplied):
        raise TestRecipientError("Enter a valid email address for your test inbox.")
    if is_founder_recipient(supplied, blocked_addresses):
        raise TestRecipientError("Founder directory addresses cannot receive test emails.")
    if not smtp_ready(config) or supplied.casefold() != authorised_test_email(config).casefold():
        raise TestRecipientError("Use the authorised test inbox configured for this workspace.")
    return authorised_test_email(config)


def send_test(config, subject, body, *, recipient, blocked_addresses):
    address = test_recipient(config, recipient, blocked_addresses)
    if not subject.strip() or not body.strip():
        raise ValueError("Enter a subject and body before sending.")
    msg = EmailMessage()
    msg["From"] = address
    msg["To"] = address
    msg["Subject"] = f"[FounderReach test] {' '.join(subject.splitlines())}"
    msg.set_content(body)
    context = ssl.create_default_context()
    with smtplib.SMTP(GMAIL_HOST, GMAIL_PORT, timeout=10) as connection:
        connection.starttls(context=context)
        connection.login(smtp_username(config), config["SMTP_PASSWORD"].replace(" ", "").strip())
        refused = connection.send_message(msg, from_addr=address, to_addrs=[address])
        if refused:
            raise smtplib.SMTPRecipientsRefused(refused)
    return address
