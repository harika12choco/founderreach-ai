# FounderReach AI

AI-powered founder discovery and personalised cold-email assistant for Indian startups.

Built as part of the Proofr Founding Full-Stack Tech Internship assignment.

## 1. Project Overview

FounderReach AI helps candidates discover relevant Indian startup founders based on their skills, experience and career interests. It provides explainable founder matching, sourced founder profiles, personalised email drafts and outreach tracking.

## 2. Key Features

- **CV Upload:** Upload PDF or DOCX resumes and review extracted profile information.
- **Founder Discovery:** Explore and rank 26 Indian and India-founded startups.
- **Explainable Matching:** View ranked founders with reasons for profile relevance.
- **Founder Profiles:** Explore founder information, source links and contact availability.
- **Email Personalisation:** Generate, edit, save and copy personalised email drafts.
- **Outreach Tracking:** Track outreach status, follow-up dates and notes.
- **Dashboard:** Review outreach activity and industry distribution.
- **CSV Export:** Export startup directory and outreach records.

## 3. Tech Stack

- **Language:** Python
- **Frontend:** Streamlit
- **Database:** SQLite
- **Data Processing:** Pandas
- **Visualisation:** Plotly
- **CV Parsing:** PDF and DOCX parsing libraries
- **Optional API:** FastAPI
- **Testing:** Python unittest and Streamlit AppTest

## 4. Architecture

The application uses Streamlit for its user interface and Python modules for CV parsing, founder matching, email generation and outreach management. SQLite stores candidate profiles, startup and founder records, email drafts and outreach activity. CSV datasets provide the initial startup and founder directory.

## 5. Local Setup Instructions

**Requirements:** Python 3.10 or newer and Git.

Clone the repository:

```bash
git clone https://github.com/harika12choco/founderreach-ai.git
cd founderreach-ai
```

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Start the application:

```bash
streamlit run app.py
```

Open the local URL displayed in your terminal.

For Windows, activate the environment using:

```bash
.venv\Scripts\activate
```

## 6. Running the Demo

1. Select **Get started**.
2. Choose **Load sample profile**.
3. Review and confirm the sample candidate profile.
4. Navigate to **Discover Founders**.
5. Explore founder profiles and matching explanations.
6. Generate, edit and save an email draft.
7. Explore the outreach tracker.

The sample candidate profile uses synthetic data.

## 7. Email Safety

FounderReach AI does not send unsolicited emails to founders. Email functionality supports drafting and a restricted SMTP self-test to the configured operator's own inbox. SMTP credentials must be configured privately and must never be committed to the repository.

## 8. Testing

Run automated tests:

```bash
python -m unittest discover -s tests -v
```

SMTP behavior is tested using mocks. This does not establish successful live email delivery.

## 9. Data and Methodology

- [Final Methodology](METHODOLOGY_FINAL.md)
- [Database and Founder Email Research](DATABASE_AND_EMAIL_NOTE.md)
- [Data Sourcing Notes](DATA_SOURCING.md)

## 10. Limitations

The startup directory is a curated dataset and is not a live job-vacancy feed. Founder contact information is included only when supported by public sources. Email addresses are not guessed, and generated drafts require human review.

## Author

**Murru Harika**

GitHub: https://github.com/harika12choco

Portfolio project: https://cozy-sigma.vercel.app
