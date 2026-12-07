import csv
import os
import smtplib
import tempfile
import unittest
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch

import streamlit as st
from docx import Document
from streamlit.testing.v1 import AppTest

import database as db
from cv_parser import SYNTHETIC_SAMPLE, extract_text, parse_profile
from email_generator import generate, send_test, smtp_ready
from matching import filter_matches, rank, score_match

APP = Path(__file__).resolve().parents[1] / "app.py"
SAMPLE = {
    **SYNTHETIC_SAMPLE,
    "name": "Jordan Example",
    "skills": "Python, React, FastAPI, JavaScript, SQL, Machine Learning, AI, LangChain, AWS, MongoDB",
    "experience": "AI Systems Evaluation Intern at Example Labs",
    "projects": "AI Meeting Minutes Generator\nAWS Data Pipeline",
}



def text_pdf(text):
    """Build a minimal PDF containing selectable text."""
    stream = f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources "
        b"<< /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream",
    ]
    pdf = b"%PDF-1.4\n"
    offsets = []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += f"{index} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(pdf)
    pdf += b"xref\n0 6\n0000000000 65535 f \n"
    pdf += b"".join(f"{offset:010} 00000 n \n".encode() for offset in offsets)
    return pdf + f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        database_path = patch.object(db, "DB_PATH", Path(directory.name) / "test.db")
        database_path.start()
        self.addCleanup(database_path.stop)
        secrets = patch.object(st, "secrets", {})
        secrets.start()
        self.addCleanup(secrets.stop)
        settings = patch.dict(os.environ, {"FOUNDERREACH_ACCESS_TOKEN": "test-workspace-token",
                                           "FOUNDERREACH_PUBLIC_DEMO": "0"})
        settings.start()
        self.addCleanup(settings.stop)

    def open_private(self, app):
        next(b for b in app.button if b.label == "Get started").click().run()
        app.text_input(key="private_workspace_token").set_value("test-workspace-token")
        next(b for b in app.button if b.label == "Unlock workspace").click().run()
        self.assertFalse(app.exception)

    def existing_session(self, page):
        app = AppTest.from_file(str(APP), default_timeout=25)
        app.session_state["workspace_mode"] = "private"
        app.session_state["session_onboarding_complete"] = True
        app.session_state["page"] = page
        return app

    def test_seed_and_persistence(self):
        db.initialize()
        db.initialize()
        startups = db.all_startups()
        self.assertEqual(len(startups), 26)
        self.assertTrue(all(row["source_url"] for row in startups))
        self.assertEqual(sum(row["email_status"] == "NOT_FOUND" and not row["founder_email"]
                             for row in startups), 25)
        public = [row for row in startups if row["email_status"] == "PUBLICLY_LISTED"]
        self.assertEqual([row["startup_id"] for row in public], ["ather-energy"])
        self.assertFalse(public[0]["email_verification_method"])
        self.assertFalse(public[0]["email_verified_at"])
        self.assertEqual(sum(bool(row["founder_email"]) for row in startups), 1)
        startup = {**startups[0], "description": "Edited from the original seed"}
        db.save_startup(startup)
        db.save_profile(SAMPLE, confirmed=True)
        db.initialize()
        self.assertEqual(db.all_startups()[0]["description"], startup["description"])
        self.assertEqual(db.get_profile(), {**SAMPLE, "confirmed": True})

    def test_directory_contact_validation_and_sources(self):
        db.initialize()
        companies = db.companies()
        founders = db.founders()
        self.assertEqual(len(companies), len(founders))
        self.assertEqual(db.directory_metrics(db.all_startups())["Missing emails"], 25)
        sarvam = next(row for row in db.all_startups() if row["startup_id"] == "sarvam-ai")
        self.assertIn("digital public infrastructure", sarvam["professional_background"])
        self.assertTrue(any(row["source_type"] == "GOVERNMENT"
                            for row in db.sources_for("sarvam-ai", "sarvam-ai")))
        with self.assertRaisesRegex(ValueError, "valid email"):
            db.save_startup({**sarvam, "email_status": "VERIFIED", "founder_email": "broken"})
        with self.assertRaisesRegex(ValueError, "verification result"):
            db.save_startup({**sarvam, "email_status": "VERIFIED",
                             "founder_email": "sample@example.test", "email_source_url": "https://example.test",
                             "email_verified_at": "2026-12-07"})
        self.assertEqual(next(row for row in db.founders() if row["founder_id"] == "sarvam-ai")["email_status"],
                         "NOT_FOUND")
        matches = rank(SAMPLE, db.all_startups())
        self.assertEqual([row["startup_id"] for row in filter_matches(
            matches, location="Bangalore", skill="LangChain", email_status="NOT_FOUND", data_confidence="HIGH"
        )], ["sarvam-ai"])

    def test_migration_preserves_edits_and_workflow_keys(self):
        definitions = ", ".join(
            f"{field} TEXT {'PRIMARY KEY' if field == 'startup_id' else 'NOT NULL'}"
            for field in db.LEGACY_FIELDS
        )
        legacy_csv = db.ROOT / "startups.csv"
        with legacy_csv.open(newline="") as handle:
            source = {row["startup_id"]: row for row in csv.DictReader(handle)}
        sarvam = {**source["sarvam-ai"], "description": "Existing local edit"}
        porter = source["porter"]
        with db.connect() as connection:
            connection.execute(f"CREATE TABLE startups ({definitions})")
            connection.execute("""CREATE TABLE email_drafts (
                id INTEGER PRIMARY KEY, startup_id TEXT NOT NULL UNIQUE REFERENCES startups(startup_id),
                subject TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )""")
            for row in (sarvam, porter):
                connection.execute(
                    f"INSERT INTO startups VALUES ({', '.join('?' for _ in db.LEGACY_FIELDS)})",
                    [row[field] for field in db.LEGACY_FIELDS],
                )
            connection.execute("INSERT INTO email_drafts (startup_id,subject,body,status) VALUES (?,?,?,?)",
                               ("porter", "Saved subject", "Saved body", "Draft"))
        db.initialize()
        db.initialize()
        rows = {row["startup_id"]: row for row in db.all_startups()}
        self.assertEqual(rows["sarvam-ai"]["description"], "Existing local edit")
        self.assertEqual(rows["sarvam-ai"]["data_confidence"], "REVIEW")
        self.assertEqual(rows["porter"]["data_confidence"], "REVIEW")
        self.assertEqual(db.get_draft("porter")["subject"], "Saved subject")

    def test_verification_is_bound_to_exact_mailbox(self):
        db.initialize()
        row = next(r for r in db.all_startups() if r["startup_id"] == "sarvam-ai")
        reviewed = {**row, "founder_email": "owner@example.test", "email_status": "VERIFIED",
                    "email_source_url": "https://example.test/public", "email_verified_at": "2026-12-07",
                    "email_verification_method": "MAILBOX_VERIFIER"}
        with db.connect() as connection:
            connection.execute(
                "INSERT INTO data_sources VALUES (?,?,?,?,?,?,?,?)",
                ("fixture-email-verification", "sarvam-ai", "sarvam-ai", "EMAIL_VERIFICATION",
                 "Synthetic test result", "https://example.test/result", "2026-12-07",
                 "Mailbox: owner@example.test | Result: deliverable"),
            )
        with self.assertRaisesRegex(ValueError, "mailbox-level"):
            db.save_startup({**reviewed, "email_verification_method": "MX_ONLY"})
        db.save_startup(reviewed)
        with self.assertRaisesRegex(ValueError, "verification result"):
            db.save_startup({**reviewed, "founder_email": "different@example.test"})
        for malformed in (".dot@example.test", "double..dot@example.test", "user@-bad.test",
                          "user@example..test", "user@example.test\nBCC: other@example.test"):
            with self.assertRaisesRegex(ValueError, "valid email"):
                db.save_startup({**reviewed, "founder_email": malformed})
        self.assertEqual(db.get_profile(), {})

    def test_contact_evidence_is_visible_in_founder_profile(self):
        db.initialize()
        self.assertEqual(len(db.shortlist_ids()), 9)
        for company in db.shortlist_ids():
            self.assertTrue(any(row["source_type"] == "CONTACT" for row in db.sources_for(company)))
        app = self.existing_session("Discover Founders")
        app.session_state["founder_detail"] = "ather-energy"
        app.run()
        self.assertFalse(app.exception)
        self.assertTrue(any("PUBLICLY_LISTED" in row.value for row in app.markdown))
        self.assertTrue(any("@atherenergy.com" in row.value for row in app.text))
        self.assertTrue(any("Current mailbox status has not been checked" in row.value for row in app.caption))
        self.assertFalse(any("Email verified" in row.value for row in app.caption))

    def test_ranking_and_filters(self):
        db.initialize()
        matches = rank(SAMPLE, db.all_startups())
        self.assertEqual([row["score"] for row in matches],
                         sorted([row["score"] for row in matches], reverse=True))
        results = filter_matches(matches, "AI & ML", "Bangalore", "AI Engineer", 50, "Sarvam")
        self.assertEqual([row["startup_name"] for row in results], ["Sarvam AI"])
        self.assertIn("Python", results[0]["matching_skills"])
        self.assertEqual(rank({}, db.all_startups())[0]["score"], 0)

    def test_experience_uses_positive_and_normalized_skill_evidence(self):
        startup = {"required_skills": "JavaScript, JS, Kubernetes", "hiring_roles": "",
                   "industry": "", "headquarters": ""}
        score = score_match({"skills": "JS", "experience": "Built a dashboard in JS. No experience with Kubernetes."},
                            startup)
        self.assertEqual(score["matching_skills"], ["JavaScript"])
        self.assertEqual(score["components"]["Skills"], 20)
        self.assertEqual(score["components"]["Experience"], 5)
        self.assertEqual(score["score"], 25)

    def test_dashboard_distinguishes_incomplete_profile_and_no_matches(self):
        app = self.existing_session("Dashboard")
        app.run()
        self.assertEqual(app.metric[2].value, "—")
        self.assertIn("Add skills", app.info[0].value)
        db.save_profile({"skills": "Python"})
        app.run()
        self.assertEqual(app.metric[2].value, "—")
        self.assertIn("Review your saved details", app.info[0].value)
        db.save_profile({"skills": "Python"}, confirmed=True)
        app.run()
        self.assertEqual(app.metric[2].value, "0")
        self.assertIn("50/100", app.info[0].value)

    def test_personalisation_and_tracker(self):
        db.initialize()
        match = next(row for row in rank(SAMPLE, db.all_startups()) if row["startup_name"] == "Sarvam AI")
        subject, body = generate({**SAMPLE, "confirmed": True}, match)
        self.assertIn("Example Labs", body)
        self.assertIn("Jordan Example", body)
        self.assertIn("Indian languages", body)
        self.assertTrue(100 <= len(body.split()) <= 150)
        self.assertNotEqual(generate({**SAMPLE, "confirmed": True}, match, 1), (subject, body))
        db.save_draft(match, subject, body, "Ready to Send")
        self.assertEqual(db.get_draft(match["startup_id"])["body"], body)
        row = db.all_outreach()[0]
        self.assertIsNone(row["sent_date"])
        self.assertFalse(db.add_outreach(match))
        db.update_outreach(row["id"], "Follow-up Required", "2026-12-07", "2026-12-14", "Follow up")
        db.save_draft(match, subject, body)
        self.assertEqual(db.all_outreach()[0]["status"], "Follow-up Required")
        db.delete_outreach(row["id"])
        self.assertFalse(db.all_outreach())

    def test_tracker_test_state_and_contacted_snapshot(self):
        db.initialize()
        startup = next(row for row in db.all_startups() if row["startup_id"] == "sarvam-ai")
        db.save_draft(startup, "Original", "Message")
        row = db.all_outreach()[0]
        self.assertFalse(db.update_outreach(row["id"], "Test Sent", None, None, ""))
        self.assertIsNone(db.all_outreach()[0]["test_sent_at"])
        db.record_successful_test(startup, "Original", "Message", "owner@example.test")
        row = db.all_outreach()[0]
        self.assertEqual(row["status"], "Test Sent")
        self.assertTrue(row["test_sent_at"])
        self.assertIsNone(row["sent_date"])
        db.update_outreach(row["id"], "Contacted", "2026-12-07", None, "")
        self.assertFalse(db.save_draft(startup, "New subject", "New message"))
        self.assertEqual(db.all_outreach()[0]["subject"], "Original")

    def test_smtp_operator_gate_and_public_demo(self):
        config = {"SMTP_HOST": "smtp.gmail.com", "SMTP_PORT": "587", "SMTP_USERNAME": "owner@example.test",
                  "SMTP_PASSWORD": "fixture-password", "TEST_EMAIL": "owner@example.test",
                  "SMTP_TEST_OPERATOR_TOKEN": "fixture-token", "FOUNDERREACH_PUBLIC_DEMO": "0"}
        app = self.existing_session("Email Studio")
        app.session_state["studio_startup"] = "sarvam-ai"
        with patch.dict(os.environ, config), patch("email_generator.smtplib.SMTP") as smtp:
            app.run()
            next(b for b in app.button if b.label == "Generate email").click().run()
            self.assertTrue(any("No public email found" in item.value for item in app.info))
            self.assertTrue(any("Copy email" == item.label for item in app.expander))

            def submit(address, token="fixture-token", confirmed=True):
                next(w for w in app.text_input if w.label == "Your Gmail address").set_value(address)
                next(w for w in app.text_input if w.label == "Operator test token").set_value(token)
                next(box for box in app.checkbox if box.label.startswith("I confirm this email")).set_value(confirmed)
                next(b for b in app.button if b.label == "Send test email to myself").click().run()

            submit("owner@example.test", token="wrong-token")
            self.assertIn("operator token", app.error[0].value)
            submit("owner@example.test", confirmed=False)
            self.assertIn("ownership confirmation", app.error[0].value)
            submit("not-an-email")
            self.assertIn("valid email address", app.error[0].value)
            submit("TARUN.M@ATHERENERGY.COM")
            self.assertIn("Founder directory", app.error[0].value)
            submit("other@example.test")
            self.assertIn("authorised test inbox", app.error[0].value)
            smtp.assert_not_called()
            self.assertFalse(db.all_outreach())

            smtp.side_effect = OSError("private network detail")
            submit("owner@example.test")
            self.assertIn("SMTP connection failed", app.error[0].value)
            self.assertNotIn("private network detail", app.error[0].value)
            self.assertEqual(db.get_draft("sarvam-ai"), {})
            smtp.side_effect = None

            client = smtp.return_value.__enter__.return_value
            client.login.side_effect = smtplib.SMTPAuthenticationError(535, b"private server detail")
            submit("owner@example.test")
            self.assertIn("Authentication failed", app.error[0].value)
            self.assertNotIn("private server detail", app.error[0].value)
            self.assertFalse(db.all_outreach())
            self.assertEqual(db.get_draft("sarvam-ai"), {})
            client.login.side_effect = None
            client.send_message.side_effect = smtplib.SMTPException("server detail must remain private")
            submit("owner@example.test")
            self.assertIn("did not accept", app.error[0].value)
            self.assertNotIn("server detail", app.error[0].value)
            self.assertFalse(db.all_outreach())

            client.send_message.side_effect = None
            client.send_message.return_value = {}
            next(w for w in app.text_input if w.label == "Subject").set_value("Edited for the self-test")
            next(w for w in app.text_area if w.label == "Email body").set_value("Edited message body")
            submit("owner@example.test")
            self.assertEqual(smtp.call_count, 4)
            smtp.assert_called_with("smtp.gmail.com", 587, timeout=10)
            mail = client.send_message.call_args.args[0]
            self.assertEqual(mail["Subject"], "[FounderReach test] Edited for the self-test")
            self.assertEqual(mail.get_content().strip(), "Edited message body")
            self.assertEqual(client.send_message.call_args.kwargs["to_addrs"], ["owner@example.test"])
            record = db.all_outreach()[0]
            self.assertTrue(record["test_sent_at"])
            self.assertEqual(record["test_recipient"], "owner@example.test")
            self.assertEqual(record["founder_name"], "Vivek Raghavan")
            self.assertTrue(any("SMTP accepted self-test" in event["message"] for event in db.dashboard_data()[1]))
            self.assertIsNone(record["sent_date"])
            self.assertEqual(db.get_draft(record["startup_id"])["status"], "Test Sent")
            self.assertTrue(any("SMTP accepted this saved version" in item.value for item in app.caption))

            with patch.dict(os.environ, {"FOUNDERREACH_PUBLIC_DEMO": "1"}):
                app.run()
                self.assertFalse(any(b.label == "Send test email to myself" for b in app.button))
                next(b for b in app.button if b.label == "Get started").click().run()
                next(b for b in app.button if b.label == "Load sample profile").click().run()
                self.assertEqual(next(w for w in app.text_input if w.label == "Full name").value, "Demo Candidate")
                self.assertTrue(any("Public demo uploads are disabled" in item.value for item in app.info))

    def test_gmail_secrets_and_missing_credentials(self):
        config = {"SMTP_HOST": "smtp.gmail.com", "SMTP_PORT": 587, "SMTP_USERNAME": "owner@example.test",
                  "SMTP_PASSWORD": "placeholder"}
        with patch.dict(os.environ, {"FOUNDERREACH_ACCESS_TOKEN": "test-workspace-token"}, clear=True):
            app = self.existing_session("Email Studio")
            with patch.object(st, "secrets", {}):
                app.run()
                self.assertTrue(any("Gmail credentials are missing" in line.value for line in app.caption))
                self.assertFalse(any(b.label == "Send test email to myself" for b in app.button))
            for settings in (config, {"smtp": config}):
                with patch.object(st, "secrets", settings):
                    app.run()
                    self.assertTrue(any(w.label == "Your Gmail address" for w in app.text_input))
                    self.assertTrue(any("settings loaded" in line.value for line in app.caption))
                    self.assertFalse(any(w.label == "Operator test token" for w in app.text_input))
            placeholder = {**config, "SMTP_USERNAME": "your-address@gmail.com",
                           "SMTP_PASSWORD": "your-google-app-password"}
            with patch.object(st, "secrets", placeholder):
                app.run()
                self.assertFalse(any(b.label == "Send test email to myself" for b in app.button))
                self.assertTrue(any("placeholders" in line.value for line in app.caption))

    def test_gmail_alias_block_prevents_any_smtp_connection(self):
        address = "example.name+test@gmail.com"
        config = {"SMTP_USERNAME": address, "SMTP_PASSWORD": "fixture"}
        with patch("email_generator.smtplib.SMTP") as smtp:
            with self.assertRaisesRegex(ValueError, "Founder directory"):
                send_test(config, "subject", "body", recipient=address,
                          blocked_addresses={"examplename@googlemail.com"})
            smtp.assert_not_called()

    def test_guided_navigation_and_workspace_resume(self):
        app = AppTest.from_file(str(APP), default_timeout=25).run()

        def press(label):
            next(button for button in app.button if button.label == label).click().run()
            self.assertFalse(app.exception)

        self.assertFalse(app.metric)
        self.assertFalse(app.sidebar.button)
        self.open_private(app)
        self.assertEqual(app.title[0].value, "Add your background")
        press("Load sample profile")
        name = next(widget for widget in app.text_input if widget.label == "Full name")
        name.set_value("Guide Candidate")
        press("Previous")
        press("Get started")
        self.assertEqual(next(widget for widget in app.text_input if widget.label == "Full name").value,
                         "Guide Candidate")
        next(box for box in app.checkbox if box.label.startswith("I confirm")).check()
        press("Continue")
        self.assertEqual(db.onboarding_progress()["page"], "Discover Founders")
        app.text_input(key="discovery_search").set_value("Sarvam").run()
        press("View founder")
        press("Continue to Emails")
        self.assertIn("Guide Candidate", app.text_area[0].value)
        app.text_input[0].set_value("Guided draft").run()
        press("Previous")
        self.assertEqual(app.text_input(key="discovery_search").value, "Sarvam")
        press("View founder")
        press("Continue to Emails")
        self.assertEqual(app.text_input[0].value, "Guided draft")
        self.assertFalse(next(button for button in app.button if button.label == "Regenerate").disabled)
        press("Save draft")
        press("Continue to Tracking")
        reopened = AppTest.from_file(str(APP), default_timeout=25).run()
        self.assertFalse(reopened.metric)
        self.open_private(reopened)
        self.assertEqual(reopened.title[0].value, "Outreach Tracker")
        self.assertTrue(db.all_outreach())
        press("Previous")
        self.assertEqual(app.text_input[0].value, "Guided draft")
        press("Continue to Tracking")
        press("Finish setup")
        self.assertEqual(db.onboarding_progress()["page"], "Complete")
        self.assertEqual(app.metric[0].value, "26")
        self.assertTrue(app.sidebar.button)

    def test_public_landing_and_workspace_do_not_read_private_rows(self):
        db.initialize()
        db.save_profile({"name": "Private audit person", "skills": "Python"}, confirmed=True)
        db.save_draft(db.all_startups()[0], "Private audit subject", "Private audit body")
        private_initial = AppTest.from_file(str(APP), default_timeout=25).run()
        self.assertFalse(private_initial.metric)
        self.assertFalse(any("Private audit" in element.value for element in private_initial.markdown))
        next(b for b in private_initial.button if b.label == "Get started").click().run()
        private_initial.text_input(key="private_workspace_token").set_value("wrong")
        next(b for b in private_initial.button if b.label == "Unlock workspace").click().run()
        self.assertTrue(private_initial.error)
        self.assertFalse(private_initial.metric)

        with patch.dict(os.environ, {"FOUNDERREACH_PUBLIC_DEMO": "1"}):
            first = AppTest.from_file(str(APP), default_timeout=25).run()
            next(b for b in first.button if b.label == "Get started").click().run()
            self.assertEqual(first.title[0].value, "Add your background")
            self.assertEqual(next(w for w in first.text_input if w.label == "Full name").value, "")
            next(b for b in first.button if b.label == "Load sample profile").click().run()
            next(box for box in first.checkbox if box.label.startswith("I confirm")).check()
            next(b for b in first.button if b.label == "Continue").click().run()
            first.text_input(key="discovery_search").set_value("Sarvam").run()
            next(b for b in first.button if b.label == "View founder").click().run()
            next(b for b in first.button if b.label == "Continue to Emails").click().run()
            first.text_input[0].set_value("Public session one draft").run()
            next(b for b in first.button if b.label == "Save draft").click().run()
            self.assertFalse(first.exception)
            with db.use_workspace(Path(first.session_state["demo_workspace"].name) / "demo.db"):
                self.assertEqual(db.get_profile()["name"], "Demo Candidate")
                self.assertEqual(db.get_draft("sarvam-ai")["subject"], "Public session one draft")
            second = AppTest.from_file(str(APP), default_timeout=25).run()
            self.assertFalse(second.metric)
            next(b for b in second.button if b.label == "Get started").click().run()
            with db.use_workspace(Path(second.session_state["demo_workspace"].name) / "demo.db"):
                self.assertEqual(db.get_profile(), {})
                self.assertEqual(db.all_outreach(), [])
        self.assertEqual(db.get_profile()["name"], "Private audit person")

    def test_streamlit_candidate_journey(self):
        app = self.existing_session("Dashboard")
        app.run()

        def check():
            self.assertFalse(app.exception)
            self.assertFalse(app.error)

        def press(label):
            next(button for button in app.button if button.label == label).click().run()
            check()

        def nav(index):
            app.sidebar.button[index].click().run()
            check()

        check()
        self.assertEqual(app.metric[0].value, "26")
        self.assertEqual(app.metric[2].value, "—")
        press("Upload Your Resume")
        self.assertTrue(any(item.value == "Upload Your Resume" for item in app.subheader))
        app.session_state["profile_buffer"] = SAMPLE.copy()
        app.session_state["profile_revision"] = "fixture-profile"
        app.run()
        next(widget for widget in app.text_input if widget.label == "Full name").set_value("Jordan Demo")
        app.checkbox(key=next(box.key for box in app.checkbox if box.label.startswith("I confirm"))).check()
        press("Save profile")
        self.assertEqual(db.get_profile()["name"], "Jordan Demo")
        self.assertTrue(db.get_profile()["confirmed"])
        self.assertEqual(app.title[0].value, "Discover Founders")
        self.assertTrue(any(item.label == "Match breakdown" for item in app.expander))
        nav(0)
        saved = db.get_profile()
        ranked = rank(saved, db.all_startups())
        self.assertEqual(app.metric[2].value, str(sum(row["score"] >= 50 for row in ranked)))
        sarvam = next(row for row in ranked if row["startup_id"] == "sarvam-ai")
        self.assertEqual(sarvam["components"]["Skills"], 40)
        self.assertGreater(sarvam["components"]["Experience"], 0)
        nav(2)
        app.text_input[0].set_value("Sarvam").run()
        check()
        self.assertEqual(sum(button.label == "View founder" for button in app.button), 1)
        press("View founder")
        press("← Back to results")
        self.assertEqual(app.text_input(key="discovery_search").value, "Sarvam")
        press("View founder")
        self.assertTrue(any("NOT_FOUND" in item.value for item in app.markdown))
        self.assertTrue(any("Research sources" == item.label for item in app.expander))
        press("Generate personalised email")
        self.assertIn("Jordan Demo", app.text_area[0].value)
        app.text_input[0].set_value("Edited subject").run()
        press("Mark as ready to send")
        self.assertEqual(db.get_draft("sarvam-ai")["subject"], "Edited subject")
        with patch.object(st, "download_button", wraps=st.download_button) as download:
            press("Open Outreach Tracker")
        self.assertEqual(len(app.get("download_button")), 1)
        rows = list(csv.DictReader(StringIO(download.call_args.args[1].decode("utf-8"))))
        self.assertEqual(rows[0]["subject"], "Edited subject")
        self.assertEqual(rows[0]["status"], "Ready to Send")
        next(widget for widget in app.selectbox if widget.label == "Status").select("Replied")
        next(widget for widget in app.text_area if widget.label == "Notes").set_value("Demo reply")
        press("Save outreach")
        self.assertEqual(db.all_outreach()[0]["status"], "Replied")
        with patch.object(st, "download_button", wraps=st.download_button) as download:
            nav(3)
        self.assertEqual(len(app.get("download_button")), 1)
        rows = list(csv.DictReader(StringIO(download.call_args.args[1].decode("utf-8"))))
        self.assertEqual(len(rows), 26)
        app.selectbox(key="directory_entry").select("sarvam-ai").run()
        check()
        next(widget for widget in app.text_area if widget.label == "Description").set_value("Edited company context")
        press("Save startup")
        self.assertEqual(app.selectbox(key="directory_entry").value, "sarvam-ai")
        self.assertEqual(next(row["description"] for row in db.all_startups()
                              if row["startup_id"] == "sarvam-ai"), "Edited company context")
        nav(6)


class ExtractionAndDeliveryTests(unittest.TestCase):
    def test_docx_and_pdf_extraction(self):
        output = BytesIO()
        document = Document()
        for line in ("Jordan Example", "Education", "B.Tech Data Science", "Experience",
                     "AI Systems Evaluation Intern at Example Labs", "Projects", "Python dashboard"):
            document.add_paragraph(line)
        document.save(output)
        result = parse_profile(extract_text("resume.docx", output.getvalue()))
        self.assertEqual(result["name"], "Jordan Example")
        self.assertEqual(result["degree"], "B.Tech")
        self.assertEqual(result["companies"], "Example Labs")
        self.assertEqual(result["projects"], "Python dashboard")
        self.assertIn("Python", extract_text("resume.pdf", text_pdf("Python developer")))
        with self.assertRaises(ValueError):
            parse_profile(" ")

    def test_cv_negation_job_title_and_preference_boundaries(self):
        profile = parse_profile("Python Developer\nSkills: Python, AWS; no experience with Kubernetes."
                                "\nProjects\nPython dashboard\nPreferred locations: Remote"
                                "\nPreferred roles\nBackend Developer")
        self.assertNotIn("name", profile)
        self.assertNotIn("Kubernetes", profile["skills"])
        self.assertNotIn("Kubernetes", profile.get("technologies", ""))
        self.assertEqual(profile["projects"], "Python dashboard")
        self.assertEqual(profile["locations"], "Remote")
        self.assertEqual(profile["roles"], "Backend Developer")

    def test_unconfirmed_profile_cannot_make_candidate_claims(self):
        match = {"startup_name": "Example", "founder_name": "Asha Example", "matching_roles": ["AI Engineer"],
                 "description": "Synthetic data tools", "industry": "AI", "required_skills": "Python",
                 "matching_skills": ["Python"]}
        _, body = generate({"name": "Unconfirmed Person", "experience": "Built secret prototype"}, match)
        for forbidden in ("Unconfirmed Person", "Built secret prototype", "Python", "AI Engineer"):
            self.assertNotIn(forbidden, body)

    def test_fixed_recipient_smtp(self):
        config = {
            "SMTP_HOST": "smtp.gmail.com", "SMTP_PORT": 587,
            "SMTP_USER": "owner@example.test", "SMTP_PASSWORD": "placeholder",
            "TEST_EMAIL": "owner@example.test",
        }
        self.assertFalse(smtp_ready({**config, "TEST_EMAIL": "elsewhere@example.test"}))
        with patch("email_generator.smtplib.SMTP") as smtp:
            smtp.return_value.__enter__.return_value.send_message.return_value = {}
            send_test(config, "Subject\nBcc: elsewhere@example.test", "Body",
                      recipient="owner@example.test", blocked_addresses=set())
        client = smtp.return_value.__enter__.return_value
        client.starttls.assert_called_once()
        self.assertEqual([call[0] for call in client.method_calls], ["starttls", "login", "send_message"])
        args, kwargs = client.send_message.call_args
        self.assertEqual(args[0]["To"], config["TEST_EMAIL"])
        self.assertIsNone(args[0]["Bcc"])
        self.assertEqual(kwargs["to_addrs"], [config["TEST_EMAIL"]])
