# FounderReach data sourcing

Research checked on **2026-12-07**. The catalog contains **26 startups, 26 founders and 94 source entries**. This contact pass investigated **9 startups and 9 founders**. It found **1 publicly listed founder business email** and **0 independently verified emails**. Eight of the nine researched founders and 25 of the 26 catalog founders have blank email fields. All nine researched startups have official careers and company contact links.


## 1. Research sources

- [YC India directory](https://www.ycombinator.com/companies/location/india), [YC company directory](https://www.ycombinator.com/companies), and individual accelerator profiles supplied candidate companies, products, listed locations and founder biographies.
- [Startup India](https://www.startupindia.gov.in/content/sih/en/about_startup_portal.html) informed the distinction between an India-linked business and DPIIT recognition. No record asserts DPIIT certification.
- [Wellfound’s SuperOps listing](https://wellfound.com/company/superops-ai) corroborated the company’s public recruiting presence. Its [company information](https://superops.com/llm-info) supplied the US headquarters and Indian office distinction.
- Company, investor and regulatory pages supplied direct evidence. Examples include [Sarvam’s founders](https://www.sarvam.ai/about-us), [Razorpay leadership](https://razorpay.com/newsroom/leadership-team/), [Postman’s press kit](https://www.postman.com/company/press-media/), [Meesho investor relations](https://investor.meesho.com/governance/vidit-aatrey) and [Practo’s leadership announcement](https://blog.practo.com/strengthening-practos-leadership-for-our-next-phase-of-growth/).
- [Press Information Bureau](https://www.pib.gov.in/PressReleaseIframePage.aspx?PRID=2245063&lang=2&reg=48) corroborated IndiaAI support for Sarvam.
- Public LinkedIn profiles supplied profile URLs where the person and company matched. The row-by-row evidence, access dates and notes are in `data/data_sources.csv`.

## 2. Startup selection criteria

Include India-based or India-founded technology companies with a public company website, an identifiable product, a documented business location and credible evidence for a founder. The sample covers different stages, including publicly listed India-founded companies. When an accelerator lists a location or a company lists an operating office without establishing a legal headquarters, the entry uses that city with medium confidence. The company-wide skills and role tags are editorial suggestions for matching. They do not represent live vacancies or verified technology stacks.

## 3. Founder identification process

Use the company’s leadership page, a dated announcement, an investor filing, or an accelerator founder profile. Prefer the most recent attributable role when sources disagree. For example, Practo’s September 2026 announcement supersedes its older CEO biography. The catalog includes one representative founder per company. Add a background only when the source supports a professional fact. Leave unsupported background, dates, and profile URLs blank.

## 4. Source verification process

Manually inspect each public source and record the page URL, research date and facts it supports. Check the website against the linked company or institutional listing. Keep separate source rows for company facts, founder bios, profiles and supplementary location or program evidence. The 26 startup and 26 founder records have checked source references. This means that evidence pages were reviewed. It does not imply that every field has independent corroboration. `HIGH` denotes direct evidence of the represented identity and context, `MEDIUM` a single accelerator or operating-location signal, and `REVIEW` a legacy or edited record requiring research. Synthesized match tags stay separate from public facts. No curated seed records are illustrative.

## 5. Email discovery workflow

Look first for an address explicitly attributable to the founder for the relevant professional purpose on an official company page, founder-controlled website, or public business announcement. Record the exact source and research date. General support, investor, recruiting and administrative inboxes are company channels. Keep them out of the founder email field. If authorized to use an enrichment provider, search by name and corporate domain, record the provider source, and classify the result as `DISCOVERED` pending review. Avoid guesses and personal addresses. Use a recruiting or contact page when a founder address is unavailable.


### Contact research results

| Founder | Company contact fallback | Direct professional mailbox outcome |
| --- | --- | --- |
| Vivek Raghavan | [Sarvam contact](https://www.sarvam.ai/contact-us) | No attributable founder address in the reviewed public sources |
| Harshil Mathur | [Razorpay newsroom contact](https://razorpay.com/newsroom/contact-us/) | Third-party listings and investor/legal correspondence excluded |
| Abhinav Asthana | [Postman contact](https://www.postman.com/company/contact-us/) | No attributable founder address in the reviewed public sources |
| Ritesh Arora | [BrowserStack contact](https://www.browserstack.com/contact) | Masked discovery listings excluded |
| Vidit Aatrey | [Meesho investor contacts](https://investor.meesho.com/resources) | Pattern-generated addresses excluded. Use the official careers page for employment |
| Chaitanya Peddi | [Darwinbox contact](https://darwinbox.com/en-us/contact-us) | Masked discovery listings excluded |
| Tarun Mehta | [Ather contact details](https://www.atherenergy.com/investor-relations/contact-details) | Public business address listed in a 2022 sustainability submission. Current reachability is unknown and the source is unrelated to recruiting. [UN-hosted Ather Energy Compact](https://www.un.org/sites/un2.un.org/files/corporate_energy_compact_-_ather_energy_india_-_2022.pdf#page=6) |
| Arvind Parthiban | [SuperOps contact](https://superops.com/contact-us) | Masked discovery listings excluded. [SuperOps interview](https://superops.com/blog/superops-ceo-exclusive-interview-on-tubbtalk) |
| Vimal Kumar | [Juspay contact](https://juspay.io/contact?country=IN) | Grievance and privacy addresses excluded. [QCon speaker profile](https://qconsf.com/speakers/vimalkumar) |

The `PUBLICLY_LISTED` record is the exact address displayed by the source. Conflicting older institutional listings did not establish a second current address. For job outreach, use the official careers channel. Identity, title and contact evidence are linked separately in the founder profiles.

## 6. Email verification workflow

Check syntax and the domain. DNS/MX results indicate domain routing; they cannot establish mailbox ownership or mailbox deliverability. For a candidate business address, use a compliant verification provider and record the date, exact address, source, result and relevant qualifications. Treat catch-all, blocked and inconclusive results as unverified. Store a dated `EMAIL_VERIFICATION` source entry with the provider evidence URL and notes in the format `Mailbox: address | Result: deliverable`. The exact mailbox, founder, startup and verification date must match the contact record. The method must be a mailbox-level verifier or documented mailbox-owner confirmation. MX-only evidence cannot support VERIFIED. The directory editor can select `VERIFIED` only when the matching evidence is present. I reviewed public search results for discovery services, but did not use paid enrichment, run DNS or mailbox probes, or send email. The public listing was checked against the original document. The verification method and date are blank because no mailbox check happened.

## 7. Email status definitions

| Status | Meaning |
| --- | --- |
| `NOT_FOUND` | No suitable attributable address was recorded during review. |
| `PUBLICLY_LISTED` | The address was expressly published for a relevant professional purpose. Mailbox verification is separate. |
| `DISCOVERED` | A permitted research source or provider returned a candidate address. |
| `UNVERIFIED` | An address and its source are recorded without a positive verification result. |
| `VERIFIED` | A dated, positive mailbox check is supported by an evidence entry. |
| `INVALID` | A source reports that a candidate mailbox is invalid or undeliverable. |
| `UNKNOWN` | The research state is absent, inconclusive, or needs reconciliation. |

The quality metrics count unverified addresses separately from missing ones. An email can be both public and verified when a matching `PUBLIC_EMAIL` source is retained with its verification result.

## 8. Estimated cost per 1,000 founder contacts

Manual public research has **$0 in direct software charges** and requires researcher time. At an assumed five minutes per founder, 1,000 entries take about **83 hours**, before quality review. Multiply the hours by the actual researcher rate to budget labor.

On Hunter’s All-in-One Outreach plans, a successful Email Finder result uses **one credit** and a separately billable Email Verifier result uses **0.5 credit**. A conservative capacity estimate for 1,000 successful finds plus 1,000 separately billed verifications is **1,500 credits**, before retries and provider billing exceptions. Hunter documents no charge when it cannot find or verify an address, and describes exceptions for duplicated checks. The Data Platform uses separate search and verification pools. [Hunter credit rules](https://help.hunter.io/en/articles/1911617-how-do-credits-work-in-hunter)

Hunter lists **2,000 monthly credits** on Starter at **US$49 on monthly billing** or **US$408 paid upfront annually**, as checked on the research date. A single new monthly Starter subscription covers the modeled batch, an allocated subscription cost of **US$0.049 per founder** if allocated evenly across 1,000. For an existing subscription with at least 1,500 otherwise unused credits, the incremental software charge is **$0**. A larger plan or a credit pack can change marginal cost once the allowance is exhausted. These are published plan rates and a capacity model, excluding tax, labor, and conversion. [Hunter plan rates](https://help.hunter.io/en/articles/6001212-hunter-all-in-one-outreach-plans)

## 9. Data quality limitations

Coverage is representative, and titles, locations and websites can change. The manual-review metric includes medium-confidence locations and edited or legacy records. Some founding years and bios are blank. Remote eligibility and current vacancies require separate research. Existing local records outside the curated set retain their workflow keys as `REVIEW` rows. Legacy contact strings stay in the compatibility columns and are excluded from the researched email directory until an operator can substantiate them. A fresh workspace starts with the 26 curated rows.


To scale, start with an opt-in or publication-first pilot, deduplicate against the existing directory, record the publication purpose, and audit a sample of provider results before expanding. Track source-date coverage, actual mailbox-level results and false positives separately from found-address yield. Re-check stale records and retain suppression or correction requests. The nine-record sample is too small to extrapolate a discovery yield across 1,000 founders.

## 10. Ethical and legal considerations

Use public professional information and respect source access terms. Keep access dates and evidence, minimize personal data, and correct or remove stale data when needed. Before production enrichment or outreach, review applicable privacy, communications, retention and suppression requirements for the use case. The app has no founder send route. Its optional Gmail SMTP feature is a self-test to the configured mailbox, with directory contacts and equivalent Gmail aliases excluded. A successful self-test provides no verification evidence for a founder mailbox. Use operator-controlled access for SMTP and for workspaces containing candidate data.
