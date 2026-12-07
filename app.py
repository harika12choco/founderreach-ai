"""FounderReach AI Streamlit application."""
import os
import smtplib
import sqlite3
from datetime import date
from functools import wraps
from html import escape
from tempfile import TemporaryDirectory
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import pandas as pd
import streamlit as st

import database as db
from cv_parser import PROFILE_FIELDS, SYNTHETIC_SAMPLE, extract_text, parse_profile
from directory_data import VERIFICATION_METHODS
from email_generator import (SMTP_KEYS, TestRecipientError, authorised_test_email, operator_authorized,
                             is_founder_recipient, send_test, smtp_configuration_issue)
from email_generator import generate as generate_email
from matching import RECOMMENDED_SCORE, WEIGHTS, confidence_for, filter_matches, profile_match_blocker, rank, split_tags

ROOT = Path(__file__).resolve().parent
PAGES = ("Dashboard", "My Profile", "Discover Founders", "Startup Database",
         "Email Studio", "Outreach Tracker", "Methodology")
STEPS = (("My Profile", "Background"), ("Discover Founders", "Founders"),
         ("Email Studio", "Emails"), ("Outreach Tracker", "Tracking"))
STEP_PAGES = tuple(page for page, _ in STEPS)
ICONS = ("◈", "◎", "⌕", "▤", "✉", "☷", "☰")

st.set_page_config(page_title="FounderReach AI", page_icon="↗", layout="wide")
st.markdown(f"<style>{(ROOT / 'assets/style.css').read_text()}</style>", unsafe_allow_html=True)


def synthetic_demo():
    configured = os.environ.get("FOUNDERREACH_PUBLIC_DEMO")
    if configured is None:
        try:
            configured = st.secrets.get("FOUNDERREACH_PUBLIC_DEMO", "")
        except (FileNotFoundError, KeyError, ValueError):
            configured = ""
    return str(configured) == "1"


def configured_workspace_token():
    configured = os.environ.get("FOUNDERREACH_ACCESS_TOKEN")
    if configured is not None:
        return configured
    try:
        return str(st.secrets.get("FOUNDERREACH_ACCESS_TOKEN", ""))
    except (FileNotFoundError, KeyError, ValueError):
        return ""


def workspace_token_is_placeholder(token):
    return token.strip().casefold() in {
        "replace-with-a-long-random-token", "replace-with-your-private-workspace-token",
        "your-private-workspace-token",
    }


def private_access_token():
    if synthetic_demo():
        return ""
    token = configured_workspace_token()
    return "" if not token.strip() or workspace_token_is_placeholder(token) else token


def public_workspace():
    return st.session_state.get("workspace_mode") == "public"


def workspace_path():
    folder = st.session_state.get("demo_workspace")
    if public_workspace():
        if folder is None:
            raise sqlite3.OperationalError("Demo workspace expired.")
        return Path(folder.name) / "demo.db"
    return None


def workspace_callback(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        if st.session_state.get("workspace_mode") == "private" and not private_access_token():
            return None
        with db.use_workspace(workspace_path()):
            return function(*args, **kwargs)
    return wrapped


@workspace_callback
def go(page, startup_id=None):
    st.session_state.page = page
    if startup_id:
        st.session_state.studio_startup = startup_id
    if page == "Discover Founders":
        st.session_state.pop("founder_detail", None)
    if st.session_state.get("guided") and page in (*STEP_PAGES, "Welcome"):
        db.save_onboarding(page, st.session_state.get("studio_startup"))


def start_onboarding():
    if st.session_state.get("workspace_mode") in ("private", "public"):
        st.session_state.guided = True
        go("My Profile")
        return
    if private_access_token():
        st.session_state.show_unlock = True
        return
    st.session_state.demo_workspace = TemporaryDirectory(prefix="founderreach-demo-")
    st.session_state.workspace_mode = "public"
    with db.use_workspace(workspace_path()):
        db.initialize()
        st.session_state.guided = True
        go("My Profile")


def unlock_private_workspace():
    supplied = st.session_state.pop("private_workspace_token", "")
    if not operator_authorized(private_access_token(), supplied):
        st.session_state.unlock_error = True
        return
    db.initialize()
    progress = db.onboarding_progress()
    resume = progress.get("page")
    st.session_state.workspace_mode = "private"
    st.session_state.guided = True
    st.session_state.pop("unlock_error", None)
    st.session_state.pop("show_unlock", None)
    page = "Outreach Tracker" if resume == "Complete" and db.all_outreach() else resume
    if page not in STEP_PAGES or (page != "My Profile" and profile_match_blocker(db.get_profile())):
        page = "My Profile"
    go(page, progress.get("startup_id"))
    if page == "Email Studio" and progress.get("startup_id"):
        st.session_state.generate_on_open = progress["startup_id"]


@workspace_callback
def finish_onboarding():
    db.save_onboarding("Complete", st.session_state.get("studio_startup"))
    st.session_state.guided = False
    st.session_state.session_onboarding_complete = True
    st.session_state.notice = "Setup complete. Your drafts and outreach are available in this workspace."
    go("Dashboard")


def guided_header(page):
    st.markdown('<div class="brand"><div class="brand-icon">↗</div>'
                '<div class="brand-name">FounderReach AI</div></div>', unsafe_allow_html=True)
    if page in STEP_PAGES:
        current = STEP_PAGES.index(page)
        items = []
        for index, (_, label) in enumerate(STEPS):
            state = " aria-current='step'" if index == current else ""
            items.append(f"<li{state}><span>{index + 1}</span>{label}</li>")
        st.markdown(f"<ol class='journey-steps' aria-label='Onboarding progress'>{''.join(items)}</ol>",
                    unsafe_allow_html=True)


def welcome():
    st.caption("Welcome to FounderReach AI")
    st.markdown('<div class="hero journey-welcome"><h1>Find founders worth reaching out to.</h1>'
                "<p>Discover Indian startups, find founders aligned with your experience, and create meaningful professional connections.</p>"
                '</div>', unsafe_allow_html=True)
    if st.session_state.get("show_unlock"):
        with st.form("private_workspace_access", clear_on_submit=True):
            st.text_input("Private workspace access token", key="private_workspace_token", type="password")
            st.form_submit_button("Unlock workspace", type="primary", on_click=unlock_private_workspace)
        if st.session_state.get("unlock_error"):
            st.error("The access token was not accepted.")
    else:
        st.button("Get started", type="primary", on_click=start_onboarding)
    st.subheader("How it works")
    for column, (title, description) in zip(st.columns(4), (
        ("Background", "Review your experience and preferences."),
        ("Founders", "Explore ranked startup matches."),
        ("Emails", "Write and review personalised drafts."),
        ("Tracking", "Record outreach and follow-ups."),
    )):
        with column.container(border=True):
            st.markdown(f"**{title}**")
            st.caption(description)
    if public_workspace() or not private_access_token():
        st.caption("Synthetic demo · refreshing starts a new session." if synthetic_demo() else
                   "Upload a resume or try the sample profile. Your temporary workspace resets on refresh.")



def heading(title, subtitle):
    st.title(title)
    st.caption(subtitle)


def chip(label):
    st.markdown(f'<span class="chip">{escape(str(label))}</span>', unsafe_allow_html=True)


def safe_link(url):
    try:
        parsed = urlsplit(url)
        return parsed.scheme in ("https", "http") and bool(parsed.hostname)
    except ValueError:
        return False


def link(label, url):
    if safe_link(url):
        st.link_button(label, url)


def export_csv(label, rows, filename, columns):
    frame = pd.DataFrame(rows, columns=columns).fillna("")
    for column in frame:
        frame[column] = frame[column].map(
            lambda value: "'" + value if isinstance(value, str)
            and value.lstrip().startswith(("=", "+", "-", "@")) else value
        )
    st.download_button(label, frame.to_csv(index=False).encode("utf-8"), filename, "text/csv")


def chart(values, label):
    if not values:
        st.caption("Nothing to display yet.")
        return
    frame = pd.Series(values, name="Count").rename_axis(label).reset_index()
    try:
        import plotly.express as px
    except ImportError:
        st.bar_chart(frame, x=label, y="Count", color="#35755E")
        return
    figure = px.bar(frame.sort_values("Count"), x="Count", y=label, orientation="h",
                    color_discrete_sequence=["#438568"])
    figure.update_layout(height=265, margin=dict(l=0, r=15, t=10, b=0),
                         xaxis_title=None, yaxis_title=None, plot_bgcolor="rgba(0,0,0,0)",
                         paper_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(figure, config={"displayModeBar": False})


def dashboard(profile, startups, matches):
    blocker = profile_match_blocker(profile)
    if not profile:
        title = "Upload your CV to get started"
        subtitle = "Turn your resume into a profile you can review, then find Indian startup founders that fit your skills and preferences."
    else:
        title = "Welcome to FounderReach AI"
        subtitle = "Explore your matches, write a personal introduction, and track your outreach."
    st.markdown(
        f'<div class="hero"><h1>{title}</h1><p>{subtitle}</p></div>',
        unsafe_allow_html=True,
    )
    with st.container(key="onboarding_actions"):
        if not profile:
            st.caption("PDF or DOCX · Up to 10 MB · You review and confirm the extracted details before matching.")
            label = "Try the sample profile" if synthetic_demo() else "Upload Your Resume"
            st.button(label, type="primary", on_click=go, args=("My Profile",))
        elif blocker:
            st.button("Review your profile", type="primary", on_click=go, args=("My Profile",))
        else:
            st.button("Discover Founders", type="primary", on_click=go, args=("Discover Founders",))
    drafts, events = db.dashboard_data()
    outreach = db.all_outreach()
    recommendations = sum(row["score"] >= RECOMMENDED_SCORE for row in matches)
    for column, (label, value) in zip(st.columns(4), (
        ("Total startups", len(startups)),
        ("Total founders", sum(bool(row["founder_name"]) for row in startups)),
        ("Recommended matches", "—" if blocker else recommendations), ("Saved drafts", drafts),
    )):
        column.metric(label, value)
    if blocker:
        st.info(blocker)
    elif not recommendations and matches:
        st.info(f"No founders reached the {RECOMMENDED_SCORE}/100 recommendation cutoff. "
                f"Your highest score is {matches[0]['score']}/100. Explore the score breakdown in Discover Founders.")
    elif recommendations:
        st.caption(f"Recommendations include founders scoring {RECOMMENDED_SCORE}/100 or higher.")
    st.subheader("Quick actions")
    actions = [("Open email studio", "Email Studio")]
    actions.insert(0, ("Browse founders", "Discover Founders") if blocker else ("Edit my profile", "My Profile"))
    for column, (label, page) in zip(st.columns(len(actions)), actions):
        column.button(label, on_click=go, args=(page,), width="stretch")
    left, right = st.columns(2)
    with left.container(border=True):
        st.subheader("Outreach progress")
        if outreach:
            chart(pd.Series([row["status"] for row in outreach]).value_counts().to_dict(), "Status")
        else:
            st.caption("Add a founder or save a draft to start tracking your outreach.")
            st.button("Open outreach tracker", on_click=go, args=("Outreach Tracker",))
    with right.container(border=True):
        st.subheader("Industry distribution")
        chart(pd.Series([row["industry"] for row in startups]).value_counts().to_dict(), "Industry")
    with st.container(border=True):
        st.subheader("Recent activity")
        if not events:
            st.caption("Profile updates, saved drafts and outreach actions will appear here.")
        for event in events:
            row, time = st.columns([4, 2])
            row.text(event["message"])
            time.caption(f"{event['created_at']} UTC")


def profile_page(profile, startups):
    guided = st.session_state.get("guided", False)
    heading("Add your background" if guided else "My Profile",
            "Upload a resume or enter your details, then confirm your profile to find founders.")
    demo_only = synthetic_demo()
    left_panel, right_panel = st.columns([4, 6]) if guided else (st, st)
    with left_panel.container(border=True, key="resume_upload"):
        st.subheader("Upload Your Resume")
        st.write("We look for your name, education, skills, experience, internships, projects and interests. "
                 "Add preferred roles and locations if they are missing.")
        if demo_only:
            st.info("Public demo uploads are disabled. Use the sample below, or ask the deployment operator "
                    "to remove FOUNDERREACH_PUBLIC_DEMO=1 to enable resume uploads.")
        cv = st.file_uploader("Resume file", type=["pdf", "docx"], label_visibility="collapsed",
                              disabled=demo_only, help="PDF or DOCX, up to 10 MB.")
        if cv is None:
            st.session_state.pop("last_resume_upload", None)
            st.session_state.pop("resume_upload_error", None)
        elif cv.file_id != st.session_state.get("last_resume_upload"):
            st.session_state.last_resume_upload = cv.file_id
            st.session_state.pop("resume_upload_error", None)
            try:
                with st.spinner("Reading your resume…"):
                    extracted = parse_profile(extract_text(cv.name, cv.getvalue()))
                if not extracted:
                    raise ValueError("No profile details found.")
                st.session_state.profile_buffer = extracted
                st.session_state.profile_revision = uuid4().hex
                st.session_state.cv_review_pending = True
            except ValueError as error:
                st.session_state.resume_upload_error = str(error)
            except Exception:
                st.session_state.resume_upload_error = (
                    "Could not extract profile details. Try an unlocked, text-based file or edit the form manually."
                )
        if st.session_state.get("resume_upload_error"):
            st.error(st.session_state.resume_upload_error)
        if st.button("Load sample profile"):
            st.session_state.profile_buffer = SYNTHETIC_SAMPLE.copy()
            st.session_state.profile_revision = uuid4().hex
            st.session_state.cv_review_pending = False
    buffer = st.session_state.get("profile_buffer", profile)
    revision = st.session_state.get("profile_revision", "initial")
    question_fields = ("interests", "activities", "roles", "industries", "locations", "intro")
    tag_sources = {"roles": "hiring_roles", "industries": "industry", "locations": "headquarters"}

    def read_details():
        values = {}
        for field in PROFILE_FIELDS:
            value = st.session_state[f"profile_{revision}_{field}"]
            values[field] = ", ".join(value) if isinstance(value, list) else value.strip()
        return values

    @workspace_callback
    def save_profile_review():
        values = read_details()
        confirmed = st.session_state[f"confirmed_{revision}"]
        if guided and profile_match_blocker({**values, "confirmed": confirmed}):
            st.session_state.profile_review_error = "Confirm your details and add skills, experience or job preferences to continue."
            return
        db.save_profile(values, confirmed=confirmed)
        st.session_state.pop("profile_buffer", None)
        st.session_state.pop("cv_review_pending", None)
        st.session_state.pop("profile_review_error", None)
        if confirmed and not profile_match_blocker({**values, "confirmed": True}):
            go("Discover Founders")
            if not guided:
                for key in st.session_state.pop("discovery_filters", {}):
                    st.session_state.pop(key, None)
            st.session_state.notice = "Profile confirmed. Founder matches are ready."
        elif confirmed:
            st.session_state.notice = "Profile saved. Add skills, experience or job preferences to see matches."
        else:
            st.session_state.notice = "Profile saved for review. Confirm it when you are ready to see matches."

    @workspace_callback
    def previous_from_background():
        st.session_state.profile_buffer = read_details()
        st.session_state.pop("profile_review_error", None)
        go("Welcome")

    if guided:
        with left_panel.container(border=True):
            st.subheader("What are you looking for?")
            for field in question_fields:
                key = f"profile_{revision}_{field}"
                if field in tag_sources:
                    selected = split_tags(buffer.get(field))
                    options = sorted({tag for startup in startups for tag in split_tags(startup[tag_sources[field]])}
                                     | set(selected))
                    st.multiselect(PROFILE_FIELDS[field], options, default=selected, key=key, accept_new_options=True)
                else:
                    label = "Additional information" if field == "intro" else PROFILE_FIELDS[field]
                    st.text_area(label, value=buffer.get(field, ""), key=key, height=95)

    with right_panel.form("candidate_profile", border=True):
        st.subheader("What FounderReach AI read" if guided else
                     "Review your extracted profile" if st.session_state.get("cv_review_pending") else "Candidate details")
        if st.session_state.get("cv_review_pending"):
            st.warning("Resume preview: review the extracted suggestions below. Correct or clear uncertain entries before confirming.")
        elif guided and not buffer:
            st.caption("Upload a resume to fill the preview, or enter your background below.")
        elif profile and not profile.get("confirmed"):
            st.warning("Review and confirm this saved profile before using its facts in a draft.")
        fields = [field for field in PROFILE_FIELDS if not guided or field not in question_fields]
        columns = st.columns(2) if not guided else [st]
        multiline = {"experience", "internships", "projects", "intro", "activities"}
        for index, field in enumerate(fields):
            column = columns[index % len(columns)]
            widget = column.text_area if field in multiline else column.text_input
            widget(PROFILE_FIELDS[field], value=buffer.get(field, ""), key=f"profile_{revision}_{field}")
        st.caption("Separate skills with commas. Put each project on its own line.")
        st.checkbox("I confirm these profile details are accurate.",
                    value=bool(profile.get("confirmed") and "profile_buffer" not in st.session_state),
                    key=f"confirmed_{revision}")
        if st.session_state.get("profile_review_error"):
            st.error(st.session_state.profile_review_error)
        if guided:
            back, forward = st.columns(2)
            back.form_submit_button("Previous", on_click=previous_from_background)
            forward.form_submit_button("Continue", type="primary", on_click=save_profile_review)
        else:
            st.caption("Confirm and save to open your ranked founder matches. You can also save without confirming.")
            st.form_submit_button("Save profile", type="primary", on_click=save_profile_review)


def founder_profile(row, blocker):
    st.button("← Back to results", on_click=go, args=("Discover Founders",))
    heading(row["founder_name"] or "Founder research pending",
            " · ".join(filter(None, (row["founder_role"], row["startup_name"]))))
    sources = db.sources_for(row["startup_id"], row["founder_id"])
    first, second = st.columns([3, 2])
    with first.container(border=True):
        st.subheader(row["startup_name"])
        st.write(row["description"])
        st.caption(f"{row['industry']} · {row['headquarters']} · Founded {row['founded_year'] or 'year unavailable'}")
        st.markdown("**Example role areas**")
        st.text(row["hiring_roles"] or "Unavailable")
        st.caption("Role and skill tags are editorial examples. Check the company for current openings.")
        link("View website", row["website"])
        for source in sources:
            if source["source_type"] == "CAREERS":
                link("Official careers", source["source_url"])
        if safe_link(row["founder_linkedin"]):
            link("View LinkedIn", row["founder_linkedin"])
        else:
            st.caption("Founder LinkedIn URL unavailable.")
        if row["professional_background"]:
            st.markdown("**Professional background**")
            st.write(row["professional_background"])
        chip(f"Email contact · {row['email_status']}")
        meanings = {"PUBLICLY_LISTED": "Published professional address",
                    "DISCOVERED": "Candidate address returned by a source",
                    "UNVERIFIED": "Address recorded, verification pending",
                    "VERIFIED": "Positive dated mailbox evidence on record"}
        if row["email_status"] in meanings:
            st.caption(meanings[row["email_status"]])
        chip(f"Data confidence · {confidence_for(row)}")
        if row["is_illustrative"] == "true":
            st.caption("Illustrative record.")
        if row["founder_email"]:
            st.text(row["founder_email"])
            for source in sources:
                if source["source_type"] == "PUBLIC_EMAIL" and source["source_url"] == row["email_source_url"]:
                    st.caption(source["verification_notes"])
        if row["email_verification_method"]:
            method = row["email_verification_method"].replace("_", " ").capitalize()
            st.caption(f"Verification method: {method}")
        if row["email_verified_at"]:
            st.caption(f"Email verified {row['email_verified_at']}.")
        for source in sources:
            if source["source_type"] == "CONTACT":
                link("Official company contact", source["source_url"])
        link("Email source", row["email_source_url"])
        with st.expander("Research sources"):
            st.caption(f"Company checked {row['record_last_checked'] or 'pending'} · Founder checked "
                       f"{row['founder_last_checked'] or 'pending'}")
            link("Company source", row["source_url"])
            link("Founder source", row["founder_source_url"])
            for source in sources:
                link(f"{source['source_name']} · {source['source_type']}", source["source_url"])
                st.caption(f"{source['access_date']} · {source['verification_notes']}")
    with second.container(border=True):
        st.metric("Profile match", "—" if blocker else f"{row['score']} / 100")
        if blocker:
            st.caption(blocker)
        for reason in row["reasons"]:
            st.text(reason)
        if not row["reasons"] and not blocker:
            st.caption("No overlap found for the supplied profile.")
        st.markdown("**Skill gaps**")
        st.text(", ".join(row["missing_skills"]) or "No gaps among the listed skill tags.")
        for category, points in row["components"].items():
            st.progress(points / WEIGHTS[category], text=f"{category} · {points:g}/{WEIGHTS[category]}")
        st.caption("Score measures profile fit against directory tags. Hiring decisions are outside its scope.")
    a, b = st.columns(2)
    label = "Continue to Emails" if st.session_state.get("guided") else "Generate personalised email"
    a.button(label, type="primary", on_click=open_studio, args=(row,))
    if b.button("Add to outreach tracker"):
        st.success("Founder added." if db.add_outreach(row) else "Founder is already in the tracker.")


def discover(profile, matches):
    blocker = profile_match_blocker(profile)
    selected = st.session_state.get("founder_detail")
    detail = next((row for row in matches if row["startup_id"] == selected), None)
    if detail:
        founder_profile(detail, blocker)
        return
    if st.session_state.get("guided"):
        st.button("Previous", on_click=go, args=("My Profile",))
    heading("Discover Founders", "Explore founders ranked by your skills, experience and preferences.")
    if st.session_state.get("guided") and not blocker:
        st.caption("Open a founder profile to review the match and continue to Emails.")
    if blocker:
        st.info(blocker)
    for key, value in st.session_state.get("discovery_filters", {}).items():
        st.session_state.setdefault(key, value)
    search = st.text_input("Search startups or founders", placeholder="Search by company or founder name",
                           key="discovery_search")
    a, b, c, d = st.columns([1, 1, 1.2, 1])
    industry = a.selectbox("Industry", [""] + sorted({row["industry"] for row in matches}),
                           format_func=lambda value: value or "All industries", key="discovery_industry")
    location = b.selectbox("Location", [""] + sorted({tag for row in matches for tag in split_tags(row["headquarters"])}),
                           format_func=lambda value: value or "All locations", key="discovery_location")
    role = c.selectbox("Role", [""] + sorted({tag for row in matches for tag in split_tags(row["hiring_roles"])}),
                       format_func=lambda value: value or "All roles", key="discovery_role")
    minimum = d.slider("Minimum match score", 0, 100, 0, key="discovery_minimum")
    skill, status, confidence = provenance_filters(matches, "discovery")
    shortlist_only = st.checkbox("Submission shortlist", key="discovery_shortlist")
    st.session_state.discovery_filters = {
        f"discovery_{key}": st.session_state[f"discovery_{key}"]
        for key in ("search", "industry", "location", "role", "minimum", "skill", "status", "confidence", "shortlist")
    }
    if shortlist_only:
        shortlist = db.shortlist_ids()
        matches = [row for row in matches if row["startup_id"] in shortlist]
    results = filter_matches(matches, industry, location, role, minimum, search.strip(),
                             skill, status, confidence)
    st.caption(f"{len(results)} results" + (" · Highest profile match first" if not blocker else ""))
    if not results:
        st.info("No founders match these filters.")
    for index in range(0, len(results), 2):
        for column, row in zip(st.columns(2), results[index:index + 2]):
            with column.container(border=True):
                if not blocker:
                    chip(f"{row['score']} / 100 match")
                st.subheader(row["startup_name"])
                st.text(" · ".join(filter(None, (row["founder_name"] or "Founder research pending", row["founder_role"]))))
                st.caption(f"{row['email_status']} · {confidence_for(row)} confidence")
                st.caption(f"{row['industry']} · {row['headquarters']}")
                st.write(row["description"])
                if row["matching_skills"]:
                    st.caption("Shared skills · " + ", ".join(row["matching_skills"]))
                if not blocker:
                    if row["missing_skills"]:
                        st.caption("Skill gaps · " + ", ".join(row["missing_skills"]))
                    if row["reasons"]:
                        st.caption(row["reasons"][0])
                    with st.expander("Match breakdown"):
                        for category, points in row["components"].items():
                            st.text(f"{category} · {points:g}/{WEIGHTS[category]}")
                        for reason in row["reasons"]:
                            st.text(reason)
                        if not row["reasons"]:
                            st.caption("The profile and this startup's tags have no documented overlap.")
                        elif not row["components"]["Experience"]:
                            st.caption("No listed skill was mentioned in your saved experience or projects.")
                a, b = st.columns(2)
                with a:
                    link("Website", row["website"])
                with b:
                    link("LinkedIn", row["founder_linkedin"])
                st.button("View founder", key=f"founder_{row['startup_id']}",
                          on_click=lambda value=row["startup_id"]: st.session_state.update(founder_detail=value))


def provenance_filters(rows, prefix):
    left, middle, right = st.columns(3)
    skills = sorted({tag for row in rows for tag in split_tags(row["required_skills"])})
    return (
        left.selectbox("Skill", ["", *skills], format_func=lambda value: value or "All skills",
                       key=f"{prefix}_skill"),
        middle.selectbox("Email status", ["", *db.CONTACT_STATUSES],
                         format_func=lambda value: value or "All statuses", key=f"{prefix}_status"),
        right.selectbox("Data confidence", ["", *db.CONFIDENCE],
                        format_func=lambda value: value or "Any confidence", key=f"{prefix}_confidence"),
    )


def directory(startups):
    heading("Startup Database", "Indian and India-founded companies with research references.")
    metrics = list(db.directory_metrics(startups).items())
    for group in (metrics[:4], metrics[4:]):
        for column, (label, total) in zip(st.columns(4), group):
            column.metric(label, total)
    st.caption("Skills and roles are editorial matching tags. Accelerator-listed locations can be operating bases.")
    query = st.text_input("Search directory", placeholder="Company or founder").strip()
    left, middle, right = st.columns(3)
    industry = left.selectbox("Industry", [""] + sorted({row["industry"] for row in startups}),
                              format_func=lambda value: value or "All industries")
    location = middle.selectbox("Location", [""] + sorted(
        {tag for row in startups for tag in split_tags(row["headquarters"])}),
        format_func=lambda value: value or "All locations")
    role = right.selectbox("Job role", [""] + sorted(
        {tag for row in startups for tag in split_tags(row["hiring_roles"])}),
        format_func=lambda value: value or "All roles")
    skill, status, confidence = provenance_filters(startups, "directory")
    results = filter_matches([{**row, "score": 0} for row in startups], industry, location, role,
                             search=query, skill=skill, email_status=status, data_confidence=confidence)
    columns = ("startup_name", "founder_name", "industry", "headquarters", "email_status",
               "data_confidence", "source_url")
    table = pd.DataFrame(results, columns=columns)
    st.dataframe(table, hide_index=True, column_config={
        "startup_name": "Startup", "founder_name": "Founder", "headquarters": "HQ / listed location",
        "email_status": "Contact status", "data_confidence": "Company confidence",
        "source_url": st.column_config.LinkColumn("Source"),
    })
    export_csv("Export startup CSV", db.companies(), "startups.csv", db.STARTUP_FIELDS)
    options = {row["startup_id"]: row for row in startups}
    entry_ids = [""] + list(options)
    saved_entry = st.session_state.pop("directory_saved_entry", None)
    if saved_entry:
        st.session_state.directory_entry = saved_entry
    selected = st.selectbox("Directory entry", entry_ids, key="directory_entry",
                            format_func=lambda value: options[value]["startup_name"] if value else "Add a startup")
    current = options.get(selected, {})
    with st.form(f"directory_{selected}", border=True):
        st.subheader("Edit startup" if selected else "Add startup")
        left, right = st.columns(2)
        updated = {"startup_id": selected or uuid4().hex}
        fields = (*[field for field in db.STARTUP_FIELDS[1:]
                    if field not in {"record_last_checked", "data_confidence", "is_illustrative"}],
                  "founder_name", "founder_role", "professional_background", "founder_linkedin",
                  "founder_source_url", "founder_email", "email_status", "email_source_url",
                  "email_verification_method", "email_verified_at")
        for index, field in enumerate(fields):
            column = left if index % 2 == 0 else right
            label = {"headquarters": "HQ / India hub", "hiring_roles": "Example role areas"}.get(
                field, field.replace("_", " ").capitalize())
            if field == "email_status":
                updated[field] = column.selectbox(label, db.CONTACT_STATUSES, index=db.CONTACT_STATUSES.index(
                    current.get(field, "UNKNOWN")), help="Verified requires a dated result from the source register.")
            elif field == "email_verification_method":
                methods = ("", *VERIFICATION_METHODS)
                updated[field] = column.selectbox(label, methods, index=methods.index(current.get(field, "")),
                                                  format_func=lambda value: value or "No verification method")
            else:
                widget = column.text_area if field in {"description", "professional_background"} else column.text_input
                updated[field] = widget(label, current.get(field, "")).strip()
        if st.form_submit_button("Save startup", type="primary"):
            try:
                db.save_startup(updated)
                st.session_state.directory_saved_entry = updated["startup_id"]
                st.session_state.notice = "Directory entry saved."
                st.rerun()
            except ValueError as error:
                st.error(str(error))


def open_studio(row):
    go("Email Studio", row["startup_id"])
    st.session_state.generate_on_open = row["startup_id"]


def read_smtp_config():
    keys = (*SMTP_KEYS, "SMTP_TEST_OPERATOR_TOKEN")
    try:
        root = {key: st.secrets.get(key, "") for key in keys}
        nested = st.secrets.get("smtp", {})
        if not hasattr(nested, "get"):
            nested = {}
    except (FileNotFoundError, KeyError, ValueError):
        root, nested = {}, {}
    config = {key: str(root.get(key) or nested.get(key) or os.environ.get(key, "")) for key in keys}
    for source in (root, nested, os.environ):
        username = source.get("SMTP_USERNAME") or source.get("SMTP_USER")
        if username:
            config["SMTP_USERNAME"] = str(username)
            break
    return config


def studio(profile, matches):
    heading("Email Studio", "Generate, review and save a personalised introduction.")
    if not matches:
        st.info("Add a company to the directory first.")
        return
    options = {row["startup_id"]: row for row in matches}
    previous = st.session_state.get("studio_startup")
    ids = list(options)
    selected = st.selectbox("Founder", ids, index=ids.index(previous) if previous in ids else 0,
                            format_func=lambda value: f"{options[value]['startup_name']} · {options[value]['founder_name']}")
    st.session_state.studio_startup = selected
    row = options[selected]
    draft = db.get_draft(selected)
    subject_key, body_key = f"subject_{selected}", f"body_{selected}"

    def regenerate():
        variant_key = f"variant_{selected}"
        variant = st.session_state.get(variant_key, 0)
        subject, body = generate_email(profile, row, variant)
        st.session_state.update({subject_key: subject, body_key: body, variant_key: variant + 1})

    buffers = st.session_state.setdefault("studio_buffers", {})
    if st.session_state.pop("generate_on_open", None) == selected:
        if draft:
            st.info("Your saved draft is loaded below. Generate a new version when you’re ready.")
        elif selected not in buffers:
            regenerate()

    if not profile.get("confirmed") or not profile.get("name"):
        st.warning("Confirm your profile to include candidate facts in new drafts.")
        st.button("Open my profile", on_click=go, args=("My Profile",))
    st.info("Review all AI-generated content before use. Confirm your facts, the company context and the recipient.")
    main, side = st.columns([3, 2])
    with main.container(border=True):
        st.subheader("Compose")
        left, right = st.columns(2)
        previous_copy = buffers.get(selected, (draft.get("subject", ""), draft.get("body", "")))
        st.session_state.setdefault(subject_key, previous_copy[0])
        st.session_state.setdefault(body_key, previous_copy[1])
        left.button("Generate email", on_click=regenerate, type="primary")
        right.button("Regenerate", on_click=regenerate, disabled=not bool(st.session_state[body_key]))
        subject = st.text_input("Subject", key=subject_key)
        body = st.text_area("Email body", key=body_key, height=310)
        buffers[selected] = (subject, body)
        if st.session_state.get("guided"):
            back, forward = st.columns(2)
            back.button("Previous", on_click=go, args=("Discover Founders",))
            forward.button("Continue to Tracking", type="primary", on_click=go, args=("Outreach Tracker",),
                           disabled=not draft)
        st.caption(f"{len(body.split())} words" + (f" · Saved as {draft['status']}" if draft else ""))
        valid = bool(subject.strip() and body.strip())
        left, right = st.columns(2)
        for column, label, status in ((left, "Save draft", "Draft"), (right, "Mark as ready to send", "Ready to Send")):
            if column.button(label, disabled=not valid):
                updated = db.save_draft(row, subject, body, status)
                st.session_state.notice = ("Draft saved and tracker draft updated." if updated else
                                           "Draft saved in Email Studio. Existing outreach record is unchanged.")
                st.rerun()
    with side.container(border=True):
        st.subheader("Founder contact")
        contact_status = row["email_status"]
        if contact_status == "NOT_FOUND":
            st.info("No public email found")
        else:
            chip(contact_status.replace("_", " ").title())
            if row["founder_email"] and contact_status in ("PUBLICLY_LISTED", "VERIFIED"):
                st.text(row["founder_email"])
        if contact_status == "VERIFIED":
            st.caption(f"Email verified on {row['email_verified_at']}.")
        else:
            st.caption("Email verification: no verified mailbox on record.")
        link("Email source", row["email_source_url"])
        sources = db.sources_for(row["startup_id"], row["founder_id"])
        for source_type, label in (("CONTACT", "Official company contact"), ("CAREERS", "Official careers")):
            urls = [source["source_url"] for source in sources
                    if source["source_type"] == source_type and safe_link(source["source_url"])]
            if urls:
                link(label, urls[0])
            else:
                st.caption(f"{label} link unavailable.")
        link("Official company website", row["website"])

        st.subheader("Match context")
        if draft and not st.session_state.get("guided"):
            st.button("Open Outreach Tracker", on_click=go, args=("Outreach Tracker",), width="stretch")
        if not profile_match_blocker(profile):
            chip(f"{row['score']} / 100 match")
            skills = ", ".join(row["matching_skills"])
            st.caption(f"Shared skills: {skills}" if skills else "No shared skill tags.")
            for reason in row["reasons"]:
                if not reason.startswith("Shared skills"):
                    st.text(reason)
        st.write(row["description"])
        if valid:
            with st.expander("Copy email"):
                st.caption("Use the copy icon at the top right to copy the subject and body.")
                st.code(f"Subject: {subject}\n\n{body}", language=None, wrap_lines=True)
        studio_self_test(row, draft, subject, body, valid)


def studio_self_test(row, draft, subject, body, valid):
    st.subheader("Send yourself a test email")
    st.caption(f"Draft for {row['founder_name']} · {row['startup_name']}")
    if draft.get("status") == "Test Sent":
        if (subject, body) == (draft["subject"], draft["body"]):
            st.caption("Test Sent · SMTP accepted this saved version.")
        else:
            st.caption("The saved version was tested. The current edits have not been tested.")

    if public_workspace():
        if synthetic_demo():
            st.caption("SMTP test sending is unavailable in synthetic-only demo mode.")
        elif workspace_token_is_placeholder(configured_workspace_token()):
            st.caption("Private SMTP access is unavailable because the workspace token is still a placeholder. "
                       "Set a private token, restart the app and unlock the private workspace.")
        elif private_access_token():
            st.caption("SMTP test sending is unavailable in this temporary session. Reopen the landing page "
                       "and unlock the private workspace.")
        else:
            st.caption("SMTP test sending is unavailable in temporary workspaces. Configure a private workspace first.")
        return
    config = read_smtp_config()
    operator_token = config.get("SMTP_TEST_OPERATOR_TOKEN", "")
    issue = smtp_configuration_issue(config)
    if issue:
        st.caption(issue)
        return
    if is_founder_recipient(authorised_test_email(config), db.recorded_contact_addresses()):
        st.warning("Test sending is disabled because the configured address is in the founder directory.")
        return

    st.caption("Gmail SMTP settings loaded. Authentication is checked when you send a self-test.")
    st.caption("Enter your own authorised test inbox. Addresses in the founder directory are blocked.")
    with st.form(f"send_test_{row['startup_id']}", clear_on_submit=True):
        recipient = st.text_input("Your Gmail address")
        supplied = st.text_input("Operator test token", type="password") if operator_token else ""
        confirmed = st.checkbox("I confirm this email address belongs to me.")
        send = st.form_submit_button("Send test email to myself", disabled=not valid)
    if not send:
        return
    if operator_token and not operator_authorized(operator_token, supplied):
        st.error("The operator token was not accepted.")
        return
    if not confirmed:
        st.error("Mailbox ownership confirmation is required.")
        return
    try:
        accepted_recipient = send_test(config, subject, body, recipient=recipient,
                                       blocked_addresses=db.recorded_contact_addresses())
    except TestRecipientError as error:
        st.error(str(error))
    except smtplib.SMTPAuthenticationError:
        st.error("Authentication failed. Check your Gmail App Password.")
    except (smtplib.SMTPConnectError, smtplib.SMTPServerDisconnected):
        st.error("SMTP connection failed. Check access to smtp.gmail.com on port 587.")
    except (smtplib.SMTPException, ValueError):
        st.error("Gmail SMTP did not accept the test email. Check your configuration and try again.")
    except OSError:
        st.error("SMTP connection failed. Check access to smtp.gmail.com on port 587.")
    else:
        try:
            db.record_successful_test(row, subject, body, accepted_recipient)
        except sqlite3.Error:
            st.error("SMTP accepted the test, but the app could not record the result.")
        else:
            st.session_state.notice = "Test email sent successfully! Check your inbox."
            st.rerun()


def tracker():
    heading("Outreach Tracker", "Track conversations, follow-up dates and notes in one place.")
    st.caption("Saved drafts are editable in Email Studio. The tracker retains the recorded message after contact. "
               "A self-test is separate from founder outreach.")
    records = db.all_outreach()
    if st.session_state.get("guided"):
        back, finish = st.columns(2)
        back.button("Previous", on_click=go, args=("Email Studio",))
        finish.button("Finish setup", type="primary", on_click=finish_onboarding, disabled=not records)
    export_csv("Export outreach CSV", records, "outreach.csv", (
        "id", "startup_id", "founder_name", "startup_name", "subject", "body", "created_at",
        "sent_date", "status", "follow_up", "notes", "test_sent_at", "test_recipient", "updated_at",
    ))
    a, b = st.columns([2, 1])
    query = a.text_input("Search outreach", placeholder="Company, founder, subject or notes").strip().casefold()
    status_filter = b.selectbox("Filter by status", ("All statuses", *db.STATUSES))
    filtered = [row for row in records if (status_filter == "All statuses" or row["status"] == status_filter)
                and query in " ".join(row[field] for field in
                ("founder_name", "startup_name", "subject", "notes")).casefold()]
    if not filtered:
        st.info("No matching outreach records. Add a founder or save a draft in Email Studio.")
    for row in filtered:
        record_id = row["id"]
        with st.expander(f"{row['startup_name']} · {row['founder_name']} · {row['status']}"):
            chip(row["status"])
            last_activity = row["updated_at"] or row["test_sent_at"] or row["sent_date"] or row["created_at"]
            st.caption(f"Last recorded activity · {last_activity}")
            st.caption(f"Follow-up · {row['follow_up'] or 'Not scheduled'}")
            if row["notes"]:
                st.text(row["notes"])
            if row["test_sent_at"]:
                recipient = f" for {row['test_recipient']}" if row["test_recipient"] else ""
                st.caption(f"Last SMTP self-test accepted {row['test_sent_at']} UTC{recipient}.")
            if row["subject"]:
                recorded = row["sent_date"] or row["status"] not in ("Draft", "Ready to Send", "Test Sent")
                st.caption("Recorded outreach message" if recorded else "Draft preview")
                st.text(row["subject"])
                st.code(row["body"], language=None, wrap_lines=True)
            with st.form(f"outreach_{record_id}"):
                left, middle, right = st.columns(3)
                choices = db.STATUSES if row["status"] == "Test Sent" and row["test_sent_at"] else db.MANUAL_STATUSES
                status = left.selectbox("Status", choices, index=choices.index(row["status"]))
                sent = middle.date_input("Date contacted", date.fromisoformat(row["sent_date"]) if row["sent_date"] else None)
                follow = right.date_input("Follow-up date", date.fromisoformat(row["follow_up"]) if row["follow_up"] else None)
                notes = st.text_area("Notes", row["notes"])
                if st.form_submit_button("Save outreach", type="primary"):
                    changed = db.update_outreach(record_id, status, sent.isoformat() if sent else None,
                                       follow.isoformat() if follow else None, notes.strip())
                    st.session_state.notice = "Outreach record updated." if changed else "Outreach record could not be updated."
                    st.rerun()
            confirm = st.checkbox("Confirm tracker record deletion", key=f"delete_confirm_{record_id}")
            if st.button("Delete record", key=f"delete_{record_id}", disabled=not confirm):
                deleted = db.delete_outreach(record_id)
                st.session_state.notice = "Outreach record removed." if deleted else "Record was already removed."
                st.rerun()


def render_workspace():
    db.initialize()
    profile = db.get_profile()
    if st.session_state.get("page") == "Dashboard" and not st.session_state.get("session_onboarding_complete"):
        go("My Profile")
    page = st.session_state.page
    if st.session_state.get("guided"):
        st.markdown('<style>[data-testid="stSidebar"], [data-testid="stExpandSidebarButton"] '
                    '{ display: none; }</style>', unsafe_allow_html=True)
        guided_header(page)
    else:
        with st.sidebar:
            st.markdown(
                '<div class="brand"><div class="brand-icon">↗</div><div><div class="brand-name">FounderReach AI</div>'
                '<div class="brand-caption">Outreach workspace</div></div></div>', unsafe_allow_html=True,
            )
            for icon, label in zip(ICONS, PAGES):
                st.button(f"{icon}  {label}", width="stretch", type="primary" if page == label else "secondary",
                          on_click=go, args=(label,))
            st.divider()
            st.caption("Single-user workspace. Use synthetic data in public demos.")
    if page == "Welcome":
        welcome()
        return
    if public_workspace():
        st.caption("Synthetic demo · progress lasts until you refresh." if synthetic_demo() else
                   "Temporary workspace · refresh resets your profile and outreach. Test email is disabled.")

    notice = st.session_state.pop("notice", None)
    if notice:
        st.toast(notice)
    startups = db.all_startups()
    matches = rank({} if profile_match_blocker(profile) else profile, startups)
    handlers = {
        "Dashboard": lambda: dashboard(profile, startups, matches),
        "My Profile": lambda: profile_page(profile, startups),
        "Discover Founders": lambda: discover(profile, matches),
        "Startup Database": lambda: directory(startups),
        "Email Studio": lambda: studio(profile, matches),
        "Outreach Tracker": tracker,
        "Methodology": lambda: st.markdown((ROOT / "METHODOLOGY.md").read_text(encoding="utf-8")),
    }
    handlers[page]()


def main():
    mode = st.session_state.get("workspace_mode")
    if (mode == "private" and not private_access_token()) or (mode == "public" and not st.session_state.get("demo_workspace")):
        st.session_state.clear()
        mode = None
    if mode not in ("private", "public"):
        guided_header("Welcome")
        welcome()
        return
    with db.use_workspace(workspace_path()):
        render_workspace()


if __name__ == "__main__":
    try:
        main()
    except sqlite3.Error:
        st.error("The workspace database is unavailable. Check that the data directory is writable and try again.")
