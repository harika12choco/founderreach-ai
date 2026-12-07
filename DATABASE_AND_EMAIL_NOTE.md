# Database and Email Note

Counts below were read from the current local `data/founderreach.db` in read-only mode.

## Database snapshot

- **Startups:** 26
- **Founder profiles:** 26
- **Startup/founder records with source URLs on both sides:** 26 (26 company source URLs and 26 founder source URLs)
- **Source-register entries:** 94
- **Founder emails marked `PUBLICLY_LISTED`:** 1
- **Founder emails independently verified:** 0
- **Founder records marked `NOT_FOUND`:** 25

## Contact research sample

The separate email research pass covered **9 founders at 9 startups**. It found **1 publicly listed founder business address**, **0 independently verified addresses**, and **8 founders with no qualifying address found**. The 9-founder sample is not the full 26-founder database. The public address is from a 2022 sustainability submission and its current reachability is unknown.

## Sourcing and verification

Research was public-source-first: official company material, founder-controlled public profiles and public business announcements. General company inboxes were not recorded as founder addresses. When no qualifying founder address was found, the email field was left blank and an official careers/contact fallback was retained.

Syntax validation can catch malformed addresses. DNS/MX checks only show domain mail routing; they do not establish mailbox existence or ownership. `VERIFIED` requires dated mailbox-level evidence or documented owner confirmation for the exact address and founder. No paid enrichment, DNS or mailbox probing, or email sending was performed for this research pass. Hunter is only a possible future option, not a source used for these counts.

## Effort and optional provider cost model

Manual research was estimated at **5 minutes per founder**, or about **83 hours per 1,000**, before review. That is labor time; at hourly rate **R**, the labor estimate is approximately **83 × R**. Direct software charges for the manual process are **US$0**.

For an optional Hunter scenario, the current Starter plan is listed at **US$49 monthly for 2,000 credits**, or **US$408 paid annually** (US$34/month equivalent). Email Finder costs 1 credit per result and includes verification; thus 1,000 successful results require about 1,000 credits. A Domain Search result followed by a separately billed verification uses 1.5 credits per contact, or 1,500 credits for 1,000. Allocating the full monthly subscription to that batch gives US$0.049 per contact; this is a subscription allocation, not a marginal per-contact fee. Researcher time, taxes, retries and any plan change are excluded. Hunter's [plan and credit rules](https://help.hunter.io/en/articles/6001212-hunter-all-in-one-outreach-plans) and [Finder FAQ](https://help.hunter.io/en/articles/15921145-faqs-about-finding-emails) describe these assumptions.

## SMTP self-test status

FounderReach uses Gmail SMTP on `smtp.gmail.com:587` with STARTTLS for a restricted self-test. The recipient is fixed to the configured operator inbox; founder directory addresses and equivalent Gmail aliases are rejected. A test acceptance is recorded separately from actual outreach. The latest full automated run passed **20 tests** using mocked SMTP. It did not authenticate with Gmail and did not send an email, so no real delivery is claimed.
