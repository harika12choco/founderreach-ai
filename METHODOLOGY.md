# Methodology

## 1. Approach

FounderReach AI supports a job seeker's workflow from CV import to founder discovery, an editable first email and follow-up tracking. The user reviews and explicitly confirms CV suggestions before the profile supplies candidate facts, inspects the scoring breakdown for each founder and controls all outreach activity.

## 2. Data sourcing

The curated CSV starts with 26 real Indian and India-founded companies, including several established scale-ups. Each entry represents one founder, with the company website and a public reference. For example, the Sarvam, Razorpay, Postman and BrowserStack entries have specific company pages. [DATA_SOURCING.md](DATA_SOURCING.md) describes the source register, evidence strength and limitations. Check details against the source before outreach, particularly leadership titles, founding dates and office locations. The headquarters column may include an India operating hub alongside a global headquarters.

Descriptions summarize company products. The nine-record submission shortlist has official careers links recorded in the source register. The shortlist is a quick demonstration path. Role and skill tags are illustrative editorial metadata for scoring. They carry no claim about open positions, current hiring criteria or remote policies. LinkedIn URLs are included when directly sourced and may be blank. The app supports local edits and CSV export.

## 3. Email-finding method

The contact research pass covered **9 startups and 9 founders**. It found **1 publicly listed business email and 0 independently verified addresses**. The other eight reviewed founder addresses remain blank. All nine profiles link to official careers and contact pages. The publicly listed address appears in a 2022 sustainability submission and has unknown current reachability. [Ather Energy Compact](https://www.un.org/sites/un2.un.org/files/corporate_energy_compact_-_ather_energy_india_-_2022.pdf#page=6) Founder addresses are never inferred from a name or domain. The app stores contact provenance and runs no verification service. Verified records require matching dated evidence and a mailbox-level method in the source register. I reviewed official contact pages, professional biographies and public discovery-service listings. I did not use a paid discovery service or perform DNS or mailbox probes.

For a future, permission-aware workflow, start with the company contact or careers page, founder-controlled public professional pages and published company materials. Prefer published business channels and record the source, date and contact purpose. Respect source terms and use company recruiting channels when a founder address is unavailable.

Hypothetical verification would check address syntax and DNS. MX records indicate how a domain routes email. They provide no assurance about an individual mailbox, identity or permission to contact. A compliant provider may report mailbox-level evidence or an inconclusive result for catch-all domains. Keep inconclusive addresses **Unverified** and change the status only when independent evidence supports the address. This MVP runs no provider checks, SMTP probes or public-site scraping.

## 4. Matching and personalisation

| Factor | Points | Calculation |
| --- | ---: | --- |
| Skills | 40 | Share of listed skill tags present in the candidate's skills or technologies |
| Role | 25 | Any overlap with preferred roles |
| Industry | 15 | Any overlap with preferred industries |
| Location | 10 | Any overlap with the listed locations |
| Experience | 10 | Five points per listed skill directly mentioned in projects, work experience or internships, capped at ten |

Matching normalizes capitalization and a small set of aliases. Empty preferences contribute zero points. Results sort by score, then company name. The dashboard counts a score of at least 50 as a recommendation once matching details have been confirmed. Experience scoring recognizes supported aliases and ignores negated clauses. This is a profile-fit score computed against editorial tags. There is no hiring-probability model.

Local templates use confirmed education, experience, a relevant project, shared skills, stated interests, role preference and the directory description. Alternative wording supports regeneration. The draft leaves missing facts out and uses a signature placeholder when the user has yet to supply a name. The application displays a word count and prompts users to review factual claims and wording before use.

## 5. Tools and AI used

Codex assisted with implementation and verification. The running app uses deterministic rules and local templates. It sends no CV, profile or draft to an LLM service. PDF extraction uses PyPDF and DOCX extraction uses python-docx. A heading parser and a fixed technology vocabulary populate editable suggestions.

## 6. Tech stack and architecture

Streamlit provides the seven views and widgets. Pandas powers tables and CSV exports, and Plotly renders charts with a Streamlit fallback. SQLite stores the candidate profile, startups, drafts, tracker records and activity. The optional read-only FastAPI directory runs as a separate process. Streamlit calls the Python repository directly. Python's SQLite driver uses bound parameters for values and transactions for related writes. Each startup can have one saved draft and one tracker record. Python's email and SMTP modules submit optional Gmail self-tests over STARTTLS on port 587. The operator unlocks the private workspace and confirms ownership of the configured inbox. A separate test token is required only when configured. SMTP acceptance records the self-test recipient and timestamp separately from real contact dates. It does not confirm inbox delivery. The candidate records real contact dates manually. Subsequent draft edits preserve the tracker’s recorded outreach message.

Streamlit and SQLite keep local setup and hosting straightforward for a single-user MVP.

## 7. Costs

Local parsing, ranking, drafting and SQLite storage incur **$0 in API charges per 1,000 founders**. Hardware, hosting, operator time and optional SMTP service are separate.

[DATA_SOURCING.md](DATA_SOURCING.md) documents current published Hunter plan rates, credit consumption assumptions and a separate estimate of researcher time for 1,000 founder contacts.

The model uses $0 in direct software charges for manual research, about 83 researcher hours at five minutes per founder, and up to 1,500 modeled Hunter credits for 1,000 successful finds plus 1,000 separately billable checks. The published $49 monthly Starter plan has 2,000 credits. Scale through a publication-first pilot, duplicate checks and dated evidence review before buying enrichment. [Hunter plan details](https://help.hunter.io/en/articles/6001212-hunter-all-in-one-outreach-plans)

## 8. Limitations and trade-offs

Scanned PDFs need manual entry or prior OCR. CV formatting varies and inferred sections can need correction. Role and industry matching rely on tags and aliases. Directory records require maintenance, and the application does not fetch live roles or contact details. Drafts typically target about 100–150 words, with length varying according to the supplied facts.

SQLite is persistent on a local disk. Streamlit Community Cloud may replace its local filesystem. Private mode is a single operator workspace protected by an access token. Anyone holding the token can access that workspace. Temporary workspaces are scoped to each browser session and disable SMTP. Resume upload is available unless the operator explicitly enables synthetic-only demo mode. A fresh connection opens the landing page. Refresh resets public progress, while a private operator can unlock to recover saved progress. Use private hosting for personal CVs and SMTP. Export records to retain a copy. [Streamlit storage documentation](https://docs.streamlit.io/develop/concepts/connections/connecting-to-data)

## 9. Beyond the product

The MVP includes explainable scores, an editable directory, CSV export, TLS self-testing, an activity history and a one-click sample profile. Potential next steps include per-user authentication and storage, dated source evidence at the field level, links to current careers pages, optional OCR and follow-up reminders.
