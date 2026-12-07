# FounderReach AI — Final Methodology

**Candidate:** Murru Harika  
**GitHub:** [github.com/harika12choco/founderreach-ai](https://github.com/harika12choco/founderreach-ai)  
**Live demo:** Not available; no hosted URL was present in the project materials reviewed.  
**Demo video:** Not available; no video file was present in the project.

## 1. Approach

I built FounderReach AI as a single-operator job-search workspace for reviewing a candidate profile, discovering relevant Indian and India-founded startup founders, drafting an introduction, and tracking outreach. The workflow is deliberately human-reviewed: uploaded CV content becomes editable suggestions, the candidate reviews and confirms the profile, match scores show their component evidence, and email drafts can be edited before they are saved.

I chose deterministic matching and local email templates so the MVP can explain why a startup was recommended and which candidate facts appear in a draft. Founder and company facts are kept with source references and confidence labels. The score is a measure of profile relevance to the directory tags; it is not a hiring-probability estimate.

## 2. Data sourcing

The current SQLite catalog contains 26 startups and 26 founder profiles. All 26 joined startup/founder records have both a company source URL and a founder source URL. The source register contains 94 evidence entries. These counts describe the current local database, not only the smaller contact-research sample.

The seed catalog draws on public company, accelerator, investor, regulatory and founder-profile material. The source register records the URL, source type, research date and notes. `HIGH`, `MEDIUM` and `REVIEW` confidence labels distinguish the strength or review state of records. Role and skill tags are editorial matching inputs, not verified vacancies, hiring criteria or technology stacks. A company operating location is not necessarily its legal headquarters.

The data is a reviewed snapshot, not a live feed. Titles, locations, URLs and company status can change. The application supports local edits and CSV export; edits that change sourced facts require renewed review. The linked [data sourcing note](DATA_SOURCING.md) describes the records and source limitations in more detail.

## 3. Email-finding method

I used a public-source-first process. I looked for professional contact details explicitly attributed to a founder in official company material, founder-controlled public pages, or public business announcements. General support, investor, recruiting and administrative inboxes are company channels, so I did not put them in a founder email field. When no qualifying address was available, I left it blank and used the company careers or contact page as a fallback.

The database currently has 1 `PUBLICLY_LISTED` founder address, 0 independently verified founder addresses and 25 founder records with `NOT_FOUND` status. Separately, the targeted contact-research sample covers 9 founders at 9 startups: it found 1 publicly listed business address, 0 independently verified addresses, and no qualifying address for the other 8. The sample result should not be confused with the full-catalog status count. The one public listing came from a 2022 sustainability document; its current reachability is unknown and the document is not a recruiting source.

I did not use paid enrichment, run DNS or mailbox probes, or send messages as part of the contact research. A discovery provider such as Hunter could be considered later if its use is authorized. Any candidate result would need its exact address, source, date, purpose and provider status recorded; inferred or patterned guesses would not be presented as public listings.

Syntax checks can reject malformed addresses, and DNS/MX checks can show that a domain routes mail. MX records do not establish that a specific mailbox exists, belongs to the named founder, or is appropriate to contact. `VERIFIED` therefore requires dated mailbox-level evidence or documented confirmation from the mailbox owner, tied to the exact founder, address and startup. An unknown, catch-all or inconclusive provider result remains unverified. A `PUBLICLY_LISTED` address means the address was published for a relevant professional purpose; it does not mean an independent mailbox check succeeded.

## 4. Matching and personalisation

`matching.py` computes a 100-point profile-fit score from five weighted components:

| Component | Weight | Implemented rule |
| --- | ---: | --- |
| Skills | 40 | Proportional overlap between the startup's required skill tags and candidate skills or technologies. |
| Role | 25 | Full component when a preferred role overlaps a listed startup role. |
| Industry | 15 | Full component when a preferred industry overlaps the startup industry. |
| Location | 10 | Full component when a preferred location overlaps the listed headquarters/location tags. |
| Experience | 10 | Five points for each distinct required skill found in positive clauses from experience, internships or projects, capped at ten. |

Matching normalizes capitalization and a small set of aliases, deduplicates skill tags, and ignores experience clauses detected as negated. Results are sorted by descending score and then company name. A score of at least 50 is treated as a recommendation after the profile has been confirmed. The score describes overlap with the available editorial tags and candidate evidence; it does not estimate interview, hiring or employment outcomes.

`email_generator.py` uses only a confirmed candidate profile for candidate claims. It can include reviewed education, positive experience, a relevant project, matching skills, stated interests and role preferences. Company context is drawn from the directory, and founder title/background references are included only when their evidence confidence permits it. Missing facts are omitted, and the user can edit the generated draft. This is deterministic template generation; the running application does not send profile data to an LLM.

## 5. Tools and AI used

I used Codex as an implementation and review assistant. The product itself uses deterministic Python logic for parsing, ranking and draft generation; no hosted language model is called by the application. Text-based PDFs are read with `pypdf`, and DOCX files with `python-docx`. A heading and technology vocabulary parser creates editable profile suggestions; scanned PDFs need OCR or manual entry.

Automated checks are written with Python's `unittest` framework and Streamlit's `AppTest`. SMTP behavior is exercised with mocks. The latest documented full run passed 20 tests. That run did not authenticate with Gmail and did not send an email.

## 6. Tech stack and architecture

The user interface is implemented in Python with Streamlit. `app.py` coordinates onboarding, profile review, founder discovery, directory editing, Email Studio and tracking. Pandas supports data presentation and tabular exports. Plotly renders charts, with a Streamlit-compatible fallback when chart rendering is unavailable.

`database.py` uses Python's built-in `sqlite3` module. SQLite stores the candidate profile, startup and founder directory, source register, drafts, outreach tracker, onboarding progress and activity history. The relational directory is seeded from CSV data and initialized or migrated on startup. Transactions and bound SQL parameters are used for persistence. The default database path is `data/founderreach.db`; it can be changed with `FOUNDERREACH_DB`.

`directory_data.py` handles source data, directory initialization, contact validation and evidence checks. `matching.py` calculates rankings and filters. `cv_parser.py` extracts PDF/DOCX text and builds editable suggestions. `email_generator.py` creates local drafts and implements the fixed-recipient SMTP self-test. `api.py` implements a separate optional read-only FastAPI directory API; it is not the Streamlit UI and is not automatically hosted by deploying the Streamlit app. The API is intended to remain local or behind private access controls.

For the SMTP self-test, configuration is read from Streamlit secrets and supported environment variables. Gmail uses `smtp.gmail.com` on port 587 with STARTTLS. The test sender and recipient are fixed to the configured Gmail inbox; an optional `TEST_EMAIL` must match that account. The form requires the operator to confirm inbox ownership, and an optional separate operator token can be enabled. Founder directory addresses and equivalent Gmail aliases are blocked. The self-test is separate from outreach tracking and never marks a founder as contacted. Mocked tests prove application behavior under the exercised cases, not Gmail authentication or delivery.

## 7. Costs

The local parsing, ranking, drafting and SQLite workflow has no per-founder API charge. It still uses hardware, hosting, operator time and storage. Those expenses depend on how and where the app is run; this repository does not define a production hosting budget.

For manual public research, the estimate is five minutes per founder: about 83 hours for 1,000 records, before review and correction. This is researcher time, not a software fee. At an hourly rate of **R**, labor would be approximately **83 × R** for that batch.

Optional Hunter usage is a scenario, not a tool used for this dataset. Hunter currently lists Starter at US$49 per month with 2,000 monthly credits, or US$408 paid annually (equivalent to US$34 per month). Its Email Finder uses one credit for a found address and includes verification, so 1,000 successful Finder results would use about 1,000 credits. A separate Domain Search plus a separately billed verification is 1.5 credits per contact, or 1,500 credits for 1,000 contacts. At the monthly Starter price, allocating the full US$49 subscription to a 1,000-contact batch is US$0.049 per contact; it is a subscription allocation, not a per-result charge, and assumes the full plan fee is assigned to that batch. No-result searches do not consume credits under Hunter's stated rules. Taxes, labor, retries and plan changes are excluded. See Hunter's [plan and credit details](https://help.hunter.io/en/articles/6001212-hunter-all-in-one-outreach-plans) and [Email Finder credit rules](https://help.hunter.io/en/articles/15921145-faqs-about-finding-emails).

## 8. Limitations and trade-offs

The catalog is small and manually reviewed. Public information can become stale, confidence labels do not amount to independent confirmation of every field, and only one contact-research sample of nine founders was investigated for direct email addresses. The app does not fetch live vacancies, scrape sources, run enrichment, verify mailboxes or send founder outreach. Role and skill tags are approximate editorial metadata. CV parsing is heuristic and does not OCR scanned documents. Generated messages require human review.

SQLite is a practical local store for this single-operator MVP, but it is not a multi-tenant service. It has no per-user isolation, distributed write coordination or managed backup by itself. A hosted platform may have ephemeral local storage. Before supporting multiple users or higher concurrent usage, I would introduce authenticated user boundaries, isolate each user's candidate and outreach records, add managed backups, and evaluate migrating the relational data to PostgreSQL. Private hosting and access controls are necessary for real candidate records or SMTP credentials.

## 9. Beyond the product

My next steps would be to add account-based authorization and isolated per-user storage, then move shared production data to PostgreSQL with managed backups and migrations. I would improve field-level provenance and scheduled source review, add optional OCR with a clear human correction step, and track source freshness. Any future enrichment would be permission-aware, auditable and opt-in. I would also add integration-level monitoring for the directory API and deployment without turning SMTP self-tests into founder outreach.
