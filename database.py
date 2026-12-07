"""SQLite persistence for a single-user FounderReach workspace."""
import json
import os
import sqlite3
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from directory_data import (CONFIDENCE, CONTACT_STATUSES, FOUNDER_FIELDS, STARTUP_FIELDS,
                            has_verification, initialize_directory, upsert, valid_url, validate_contact)

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("FOUNDERREACH_DB", str(ROOT / "data" / "founderreach.db")))
_WORKSPACE_PATH = ContextVar("founderreach_workspace_path", default=None)


@contextmanager
def use_workspace(path):
    token = _WORKSPACE_PATH.set(path)
    try:
        yield
    finally:
        _WORKSPACE_PATH.reset(token)


LEGACY_FIELDS = (
    "startup_id", "startup_name", "industry", "description", "website", "headquarters",
    "founded_year", "founder_name", "founder_role", "founder_linkedin", "founder_email",
    "email_status", "required_skills", "hiring_roles", "source_url",
)
STATUSES = ("Draft", "Ready to Send", "Test Sent", "Contacted", "Replied",
            "Follow-up Required", "Rejected", "Archived")
MANUAL_STATUSES = tuple(status for status in STATUSES if status != "Test Sent")


@contextmanager
def connect():
    path = _WORKSPACE_PATH.get() or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize():
    definitions = ", ".join(
        f"{field} TEXT {'PRIMARY KEY' if field == 'startup_id' else 'NOT NULL'}"
        for field in LEGACY_FIELDS
    )
    with connect() as db:
        db.executescript(f"""
            CREATE TABLE IF NOT EXISTS profiles (
                id INTEGER PRIMARY KEY CHECK(id = 1), payload TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS startups ({definitions});
            CREATE TABLE IF NOT EXISTS email_drafts (
                id INTEGER PRIMARY KEY, startup_id TEXT NOT NULL UNIQUE REFERENCES startups(startup_id),
                subject TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS outreach (
                id INTEGER PRIMARY KEY, startup_id TEXT NOT NULL UNIQUE REFERENCES startups(startup_id),
                founder_name TEXT NOT NULL, startup_name TEXT NOT NULL,
                subject TEXT NOT NULL DEFAULT '', body TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, sent_date TEXT,
                status TEXT NOT NULL DEFAULT 'Draft', follow_up TEXT, notes TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS onboarding (
                id INTEGER PRIMARY KEY CHECK(id = 1), page TEXT NOT NULL, startup_id TEXT
            );
            CREATE TABLE IF NOT EXISTS activity_logs (
                id INTEGER PRIMARY KEY, message TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
        """)
        db.execute("BEGIN IMMEDIATE")
        initialize_directory(db, ROOT, LEGACY_FIELDS)
        if "test_sent_at" not in {row["name"] for row in db.execute("PRAGMA table_info(outreach)")}:
            db.execute("ALTER TABLE outreach ADD COLUMN test_sent_at TEXT")
            db.execute("UPDATE outreach SET status='Draft' WHERE status='Test Sent'")
            db.execute("UPDATE email_drafts SET status='Draft' WHERE status='Test Sent'")

        if "updated_at" not in {row["name"] for row in db.execute("PRAGMA table_info(outreach)")}:
            db.execute("ALTER TABLE outreach ADD COLUMN updated_at TEXT")

        if "test_recipient" not in {row["name"] for row in db.execute("PRAGMA table_info(outreach)")}:
            db.execute("ALTER TABLE outreach ADD COLUMN test_recipient TEXT")


def onboarding_progress():
    with connect() as db:
        row = db.execute("SELECT page, startup_id FROM onboarding WHERE id=1").fetchone()
        return dict(row) if row else {}


def save_onboarding(page, startup_id=None):
    with connect() as db:
        db.execute(
            """INSERT INTO onboarding VALUES (1, ?, ?)
               ON CONFLICT(id) DO UPDATE SET page=excluded.page, startup_id=excluded.startup_id""",
            (page, startup_id),
        )


def log(db, message):
    db.execute("INSERT INTO activity_logs (message) VALUES (?)", (message,))


def companies():
    columns = ", ".join(STARTUP_FIELDS)
    with connect() as db:
        return [dict(row) for row in db.execute(f"SELECT {columns} FROM startups ORDER BY startup_name")]


def founders():
    with connect() as db:
        return [dict(row) for row in db.execute("SELECT * FROM founders ORDER BY founder_name")]


def shortlist_ids():
    with connect() as db:
        return {row["startup_id"] for row in db.execute(
            "SELECT startup_id FROM data_sources WHERE source_type='CAREERS'"
        )}


def sources_for(startup_id, founder_id=None):
    with connect() as db:
        rows = db.execute(
            """SELECT * FROM data_sources WHERE startup_id=?
               AND (founder_id IS NULL OR founder_id=?) ORDER BY source_type, source_name""",
            (startup_id, founder_id),
        )
        return [dict(row) for row in rows]


def all_startups():
    """Return the joined records used by the existing Streamlit workflow."""
    columns = ", ".join(f"s.{field}" for field in STARTUP_FIELDS)
    with connect() as db:
        rows = db.execute(f"""
            SELECT {columns}, f.founder_id, f.founder_name, f.founder_role, f.professional_background,
                   f.linkedin_url AS founder_linkedin, f.founder_email, f.email_status, f.email_source_url,
                   f.email_verification_method, f.email_verified_at, f.founder_source_url, f.record_last_checked AS founder_last_checked,
                   f.data_confidence AS founder_confidence,
                   EXISTS (SELECT 1 FROM data_sources d WHERE d.founder_id=f.founder_id
                           AND d.source_type='PUBLIC_EMAIL' AND d.source_url=f.email_source_url)
                   AS public_email_source
            FROM startups s JOIN founders f ON f.startup_id=s.startup_id ORDER BY s.startup_name
        """)
        return [dict(row) for row in rows]


def save_startup(row):
    if not all(row[field].strip() for field in ("startup_name", "industry")):
        raise ValueError("Company and industry are required.")
    if any(row.get(field) and not valid_url(row[field])
           for field in ("website", "source_url", "founder_linkedin", "founder_source_url")):
        raise ValueError("Enter a valid HTTP or HTTPS source or website URL.")
    with connect() as db:
        previous = db.execute("SELECT * FROM startups WHERE startup_id=?", (row["startup_id"],)).fetchone()
        current = db.execute("SELECT * FROM founders WHERE startup_id=?", (row["startup_id"],)).fetchone()
        company = {field: row.get(field, previous[field] if previous else "") for field in STARTUP_FIELDS}
        company["is_illustrative"] = company["is_illustrative"] or "false"
        company["data_confidence"] = company["data_confidence"] or "REVIEW"
        if company["data_confidence"] not in CONFIDENCE:
            raise ValueError("Choose a valid data confidence.")
        for field in ("startup_name", "industry", "description", "website", "headquarters", "founded_year", "source_url"):
            if previous and company[field] != previous[field]:
                company.update(record_last_checked="", data_confidence="REVIEW")
                break
        person = {field: current[field] if current else "" for field in FOUNDER_FIELDS}
        person.update({field: row[field] for field in FOUNDER_FIELDS
                       if field not in ("record_last_checked", "data_confidence") and field in row})
        person.update(founder_id=person["founder_id"] or row["startup_id"],
                      linkedin_url=row.get("founder_linkedin", person["linkedin_url"]),
                      email_status=person["email_status"] or "UNKNOWN",
                      data_confidence=person["data_confidence"] or "REVIEW")
        if current and any(person[field] != current[field] for field in
                           ("founder_name", "founder_role", "professional_background", "linkedin_url",
                            "founder_source_url")):
            person.update(record_last_checked="", data_confidence="REVIEW")
        evidence = db.execute("SELECT * FROM data_sources WHERE founder_id=? AND source_type='EMAIL_VERIFICATION'",
                              (person["founder_id"],)).fetchall()
        validate_contact(person, has_verification(person, evidence))
        legacy = {field: previous[field] if previous else "" for field in LEGACY_FIELDS}
        legacy.update(company)
        upsert(db, "startups", tuple(legacy), legacy)
        upsert(db, "founders", FOUNDER_FIELDS, person)
        log(db, f"Saved directory entry for {row['startup_name']}")


def recorded_contact_addresses():
    with connect() as db:
        rows = db.execute("SELECT founder_email FROM founders UNION SELECT founder_email FROM startups")
        return {row["founder_email"].strip().casefold() for row in rows if row["founder_email"]}


def directory_metrics(rows):
    return {
        "Total startups": len(rows),
        "Total founders": sum(bool(row["founder_name"]) for row in rows),
        "Founders with public emails": sum(row["email_status"] == "PUBLICLY_LISTED" or
            (row["email_status"] == "VERIFIED" and bool(row["founder_email"]) and
             bool(row.get("public_email_source"))) for row in rows),
        "Verified emails": sum(row["email_status"] == "VERIFIED" for row in rows),
        "Unverified emails": sum(bool(row["founder_email"]) and row["email_status"] in
            ("PUBLICLY_LISTED", "DISCOVERED", "UNVERIFIED", "UNKNOWN") for row in rows),
        "Missing emails": sum(bool(row["founder_name"]) and not row["founder_email"] for row in rows),
        "Records with source URLs": sum(bool(row["source_url"] and row["founder_source_url"]) for row in rows),
        "Records needing manual review": sum(row["data_confidence"] != "HIGH" or
            row["founder_confidence"] != "HIGH" or not row["founder_name"] for row in rows),
    }


def get_profile():
    with connect() as db:
        row = db.execute("SELECT payload FROM profiles WHERE id = 1").fetchone()
    return json.loads(row["payload"]) if row else {}


def save_profile(profile, *, confirmed=False):
    with connect() as db:
        profile = {**profile, "confirmed": confirmed is True}
        db.execute("INSERT INTO profiles VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET payload = excluded.payload",
                   (json.dumps(profile),))
        log(db, "Updated candidate profile")


def get_draft(startup_id):
    with connect() as db:
        row = db.execute("SELECT * FROM email_drafts WHERE startup_id = ?", (startup_id,)).fetchone()
    return dict(row) if row else {}


def _track(db, startup):
    return db.execute(
        """INSERT INTO outreach (startup_id, founder_name, startup_name, subject, body, status)
           VALUES (?, ?, ?, COALESCE((SELECT subject FROM email_drafts WHERE startup_id = ?), ''),
                   COALESCE((SELECT body FROM email_drafts WHERE startup_id = ?), ''),
                   COALESCE((SELECT status FROM email_drafts WHERE startup_id = ?), 'Draft'))
           ON CONFLICT(startup_id) DO NOTHING""",
        (startup["startup_id"], startup["founder_name"], startup["startup_name"],
         startup["startup_id"], startup["startup_id"], startup["startup_id"]),
    ).rowcount


def add_outreach(startup):
    with connect() as db:
        added = _track(db, startup)
        if added:
            log(db, f"Added {startup['startup_name']} to outreach")
        return bool(added)


def _save_draft(db, startup, subject, body, status):
    startup_id = startup["startup_id"]
    db.execute(
        """INSERT INTO email_drafts (startup_id, subject, body, status) VALUES (?, ?, ?, ?)
           ON CONFLICT(startup_id) DO UPDATE SET subject=excluded.subject, body=excluded.body,
               status=excluded.status""",
        (startup_id, subject, body, status),
    )
    _track(db, startup)
    return bool(db.execute(
        """UPDATE outreach SET subject=?, body=?, status=?, updated_at=CURRENT_TIMESTAMP
           WHERE startup_id=? AND sent_date IS NULL
             AND status IN ('Draft', 'Ready to Send', 'Test Sent')""",
        (subject, body, status, startup_id),
    ).rowcount)


def save_draft(startup, subject, body, status="Draft"):
    if status not in STATUSES[:2] or not subject.strip() or not body.strip():
        raise ValueError("Provide a subject, body, and draft status.")
    with connect() as db:
        updated = _save_draft(db, startup, subject, body, status)
        log(db, f"Saved draft ({status}) · {startup['startup_name']}")
        return updated


def record_successful_test(startup, subject, body, recipient):
    with connect() as db:
        _save_draft(db, startup, subject, body, "Test Sent")
        db.execute(
            """UPDATE outreach SET test_sent_at=CURRENT_TIMESTAMP, test_recipient=?, updated_at=CURRENT_TIMESTAMP,
               status=CASE WHEN sent_date IS NULL AND status IN ('Draft', 'Ready to Send', 'Test Sent')
                           THEN 'Test Sent' ELSE status END WHERE startup_id=?""",
            (recipient, startup["startup_id"]),
        )
        log(db, f"SMTP accepted self-test · {startup['startup_name']}")


def all_outreach():
    with connect() as db:
        return [dict(row) for row in db.execute("SELECT * FROM outreach ORDER BY id DESC")]


def update_outreach(record_id, status, sent_date, follow_up, notes):
    if status not in STATUSES:
        raise ValueError("Choose a valid outreach status.")
    with connect() as db:
        changed = db.execute(
            """UPDATE outreach SET status=?, sent_date=?, follow_up=?, notes=?, updated_at=CURRENT_TIMESTAMP WHERE id=?
               AND (? != 'Test Sent' OR (status='Test Sent' AND test_sent_at IS NOT NULL))""",
            (status, sent_date, follow_up, notes, record_id, status),
        ).rowcount
        if changed:
            log(db, f"Updated outreach · {status}")
        return bool(changed)


def delete_outreach(record_id):
    with connect() as db:
        deleted = db.execute("DELETE FROM outreach WHERE id=?", (record_id,)).rowcount
        if deleted:
            log(db, "Removed an outreach record")
        return bool(deleted)


def dashboard_data():
    with connect() as db:
        drafts = db.execute("SELECT count(*) FROM email_drafts").fetchone()[0]
        events = [dict(row) for row in db.execute("SELECT * FROM activity_logs ORDER BY id DESC LIMIT 8")]
    return drafts, events
