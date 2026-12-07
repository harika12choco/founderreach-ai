"""Directory schema, provenance and seed migration helpers."""
import csv
import re
from datetime import date
from urllib.parse import urlsplit

STARTUP_FIELDS = (
    "startup_id", "startup_name", "industry", "description", "website", "headquarters",
    "founded_year", "required_skills", "hiring_roles", "source_url", "record_last_checked",
    "data_confidence", "is_illustrative",
)
FOUNDER_FIELDS = (
    "founder_id", "startup_id", "founder_name", "founder_role", "professional_background",
    "linkedin_url", "founder_email", "email_status", "email_source_url", "email_verification_method", "email_verified_at",
    "founder_source_url", "record_last_checked", "data_confidence",
)
SOURCE_FIELDS = (
    "source_id", "startup_id", "founder_id", "source_type", "source_name", "source_url",
    "access_date", "verification_notes",
)
CONTACT_STATUSES = ("NOT_FOUND", "PUBLICLY_LISTED", "DISCOVERED", "UNVERIFIED", "VERIFIED", "INVALID", "UNKNOWN")
CONFIDENCE = ("HIGH", "MEDIUM", "REVIEW")
MAILBOX_METHODS = ("MAILBOX_VERIFIER", "MAILBOX_OWNER_CONFIRMATION")
VERIFICATION_METHODS = ("MX_ONLY", *MAILBOX_METHODS)


def valid_url(value):
    try:
        url = urlsplit(value)
        return url.scheme in ("https", "http") and bool(url.hostname) and not url.username
    except ValueError:
        return False


def valid_email(value):
    if len(value) > 254 or value.count("@") != 1:
        return False
    local, domain = value.rsplit("@", 1)
    atom = r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+"
    label = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    return bool(len(local) <= 64 and re.fullmatch(rf"{atom}(?:\.{atom})*", local)
                and re.fullmatch(rf"(?:{label}\.)+[A-Za-z]{{2,63}}", domain))


def has_verification(founder, sources):
    expected = f"Mailbox: {founder['founder_email']} | Result: deliverable"
    return any(source["source_type"] == "EMAIL_VERIFICATION"
               and source["founder_id"] == founder["founder_id"]
               and source["startup_id"] == founder["startup_id"]
               and source["access_date"] == founder["email_verified_at"]
               and valid_url(source["source_url"])
               and source["verification_notes"].strip() == expected for source in sources)


def validate_contact(founder, verification_evidence=False):
    email = founder["founder_email"]
    status = founder["email_status"]
    source = founder["email_source_url"]
    verified_at = founder["email_verified_at"]
    method = founder["email_verification_method"]
    if status not in CONTACT_STATUSES:
        raise ValueError("Choose an email status.")
    if email and not valid_email(email):
        raise ValueError("Enter a valid email address.")
    if not email and status not in ("NOT_FOUND", "UNKNOWN"):
        raise ValueError("This status requires an email address.")
    if email and (status == "NOT_FOUND" or not valid_url(source)):
        raise ValueError("Record the source URL and choose a status for this address.")
    if not email and (source or verified_at or method):
        raise ValueError("Leave email evidence empty when no address is recorded.")
    if verified_at:
        try:
            if date.fromisoformat(verified_at).isoformat() != verified_at or verified_at > date.today().isoformat():
                raise ValueError("Verification date must be a past or current date.")
        except ValueError as error:
            raise ValueError("Use YYYY-MM-DD for the verification date.") from error
    if method and method not in VERIFICATION_METHODS:
        raise ValueError("Choose a supported verification method.")
    if status == "VERIFIED" and not (verified_at and verification_evidence and method in MAILBOX_METHODS):
        raise ValueError("Verified requires a dated verification result and mailbox-level method in the source register.")
    if status != "VERIFIED" and method in MAILBOX_METHODS:
        raise ValueError("Record a positive mailbox-level method only with a supported Verified status.")
    if verified_at and status != "VERIFIED":
        raise ValueError("Leave the verification date empty unless the status is Verified.")


def rows_from(path, fields):
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != list(fields):
            raise ValueError(f"Unexpected columns in {path.name}.")
        return list(reader)


def upsert(connection, table, fields, row):
    assignments = ", ".join(f"{field}=excluded.{field}" for field in fields[1:])
    connection.execute(
        f"INSERT INTO {table} ({', '.join(fields)}) VALUES ({', '.join('?' for _ in fields)}) "
        f"ON CONFLICT({fields[0]}) DO UPDATE SET {assignments}",
        [row[field] for field in fields],
    )


def initialize_directory(connection, root, legacy_fields):
    existing_columns = {row["name"] for row in connection.execute("PRAGMA table_info(startups)")}
    for column, default in (
        ("record_last_checked", ""), ("data_confidence", "REVIEW"), ("is_illustrative", "false"),
    ):
        if column not in existing_columns:
            connection.execute(f"ALTER TABLE startups ADD COLUMN {column} TEXT NOT NULL DEFAULT '{default}'")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS founders (
            founder_id TEXT PRIMARY KEY, startup_id TEXT NOT NULL UNIQUE REFERENCES startups(startup_id),
            founder_name TEXT NOT NULL, founder_role TEXT NOT NULL, professional_background TEXT NOT NULL,
            linkedin_url TEXT NOT NULL, founder_email TEXT NOT NULL, email_status TEXT NOT NULL,
            email_source_url TEXT NOT NULL, email_verification_method TEXT NOT NULL DEFAULT '',
            email_verified_at TEXT NOT NULL, founder_source_url TEXT NOT NULL,
            record_last_checked TEXT NOT NULL, data_confidence TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS data_sources (
            source_id TEXT PRIMARY KEY, startup_id TEXT NOT NULL REFERENCES startups(startup_id),
            founder_id TEXT REFERENCES founders(founder_id), source_type TEXT NOT NULL, source_name TEXT NOT NULL,
            source_url TEXT NOT NULL, access_date TEXT NOT NULL, verification_notes TEXT NOT NULL
        )
    """)
    if "email_verification_method" not in {row["name"] for row in connection.execute("PRAGMA table_info(founders)")}:
        connection.execute("ALTER TABLE founders ADD COLUMN email_verification_method TEXT NOT NULL DEFAULT ''")
    connection.execute("CREATE TABLE IF NOT EXISTS data_migrations (name TEXT PRIMARY KEY)")
    directory = root / "data"
    if connection.execute("SELECT 1 FROM data_migrations WHERE name='curated-directory-v1'").fetchone():
        refresh_demo_sources(connection, directory)
        refresh_contact_sources(connection, directory)
        return
    companies = rows_from(directory / "startups.csv", STARTUP_FIELDS)
    founders = rows_from(directory / "founders.csv", FOUNDER_FIELDS)
    sources = rows_from(directory / "data_sources.csv", SOURCE_FIELDS)
    baseline = {row["startup_id"]: row for row in rows_from(root / "startups.csv", legacy_fields)}
    legacy = {row["startup_id"]: dict(row) for row in connection.execute("SELECT * FROM startups")}
    for company in companies:
        key = company["startup_id"]
        old = legacy.get(key, {})
        seed = baseline.get(key, {})
        values = {field: old.get(field, "") for field in legacy_fields}
        patch = {field: value for field, value in company.items()
                 if field not in old or field not in seed or old[field] == seed[field]}
        values.update(patch)
        if any(field in seed and old.get(field, seed[field]) != seed[field]
               for field in ("startup_name", "industry", "description", "website", "headquarters", "source_url")):
            values["data_confidence"] = "REVIEW"
            values["record_last_checked"] = ""
        upsert(connection, "startups", tuple(values), values)

    for founder in founders:
        validate_contact(founder, has_verification(founder, sources))
        key = founder["startup_id"]
        old = legacy.get(key, {})
        original = baseline.get(key, {})
        for field, legacy_field in (("founder_name", "founder_name"), ("founder_role", "founder_role"),
                                    ("linkedin_url", "founder_linkedin")):
            if old and legacy_field in original and old[legacy_field] != original[legacy_field]:
                founder[field] = old[legacy_field]
                founder["data_confidence"] = "REVIEW"
                founder["record_last_checked"] = ""
        if founder["data_confidence"] == "REVIEW":
            founder["professional_background"] = ""
            founder["founder_source_url"] = ""
        upsert(connection, "founders", FOUNDER_FIELDS, founder)
    curated_keys = {row["startup_id"] for row in companies}
    for key, row in legacy.items():
        if key in curated_keys:
            continue
        founder = dict.fromkeys(FOUNDER_FIELDS, "")
        founder.update(founder_id=key, startup_id=key, founder_name=row["founder_name"],
                       founder_role=row["founder_role"], linkedin_url=row["founder_linkedin"],
                       data_confidence="REVIEW", email_status="UNKNOWN")
        upsert(connection, "founders", FOUNDER_FIELDS, founder)
    for source in sources:
        source["founder_id"] = source["founder_id"] or None
        upsert(connection, "data_sources", SOURCE_FIELDS, source)
    connection.execute("INSERT INTO data_migrations VALUES ('curated-directory-v1')")
    refresh_demo_sources(connection, directory)
    refresh_contact_sources(connection, directory)


def refresh_demo_sources(connection, directory):
    if connection.execute("SELECT 1 FROM data_migrations WHERE name='submission-sources-v2'").fetchone():
        return
    founders = {row["founder_id"]: row for row in rows_from(directory / "founders.csv", FOUNDER_FIELDS)}
    for source in rows_from(directory / "data_sources.csv", SOURCE_FIELDS):
        if source["source_type"] == "CAREERS" or source["source_id"] == "juspay-leadership":
            source["founder_id"] = source["founder_id"] or None
            upsert(connection, "data_sources", SOURCE_FIELDS, source)
    # Refresh only the original seeded titles and preserve operator edits.
    for founder_id, previous_title in (("meesho", "Co-founder and CEO"), ("juspay", "Co-founder")):
        founder = founders[founder_id]
        connection.execute(
            """UPDATE founders SET founder_role=?, founder_source_url=? WHERE founder_id=?
               AND founder_role=? AND data_confidence='HIGH'""",
            (founder["founder_role"], founder["founder_source_url"], founder_id, previous_title),
        )
    for founder in connection.execute("SELECT * FROM founders WHERE email_status='VERIFIED'").fetchall():
        evidence = connection.execute("SELECT * FROM data_sources WHERE founder_id=?",
                                      (founder["founder_id"],)).fetchall()
        if not has_verification(founder, evidence):
            connection.execute("UPDATE founders SET email_status='UNVERIFIED', email_verified_at='' WHERE founder_id=?",
                               (founder["founder_id"],))
    connection.execute("INSERT INTO data_migrations VALUES ('submission-sources-v2')")


def refresh_contact_sources(connection, directory):
    if connection.execute("SELECT 1 FROM data_migrations WHERE name='founder-contacts-v3'").fetchone():
        return
    sources = rows_from(directory / "data_sources.csv", SOURCE_FIELDS)
    for source in sources:
        if source["source_type"] in ("CONTACT", "PUBLIC_EMAIL", "SPEAKER_BIO", "INTERVIEW"):
            source["founder_id"] = source["founder_id"] or None
            upsert(connection, "data_sources", SOURCE_FIELDS, source)
    fields = ("founder_email", "email_status", "email_source_url", "email_verification_method", "email_verified_at")
    for founder in rows_from(directory / "founders.csv", FOUNDER_FIELDS):
        if founder["email_status"] != "PUBLICLY_LISTED":
            continue
        validate_contact(founder)
        connection.execute(
            f"""UPDATE founders SET {', '.join(f'{field}=?' for field in fields)}
                WHERE founder_id=? AND startup_id=? AND founder_name=? AND founder_email=''
                AND email_status IN ('NOT_FOUND', 'UNKNOWN')""",
            [founder[field] for field in (*fields, "founder_id", "startup_id", "founder_name")],
        )
    connection.execute("""UPDATE founders SET email_status='UNVERIFIED', email_verified_at=''
                          WHERE email_status='VERIFIED' AND email_verification_method=''""")
    connection.execute("INSERT INTO data_migrations VALUES ('founder-contacts-v3')")
