# Cehpoint Assessment Requirements

**Project:** Hindi, Bangla and English helpdesk with automatic routing  
**Assessment role:** AI Engineering Intern (LLM Agents & Tool Use)  
**Source:** Complete project brief shown in the authenticated Cehpoint assessment portal, accessed 2026-12-08. The portal page exposed no separate brief attachment.

## Portal workflow (candidate process, not application functionality)

- The portal describes the project as a five-working-day practical assessment. A start date must be chosen there; the displayed project state at brief access was “not started.”
- The portal asks the candidate to send a short report at the end of each working day.
- The assessment brief itself gives the five-day implementation plan and the hand-in items below.
- No start date or daily report was submitted as part of this project work.

## Problem statement

Cehpoint clients in West Bengal and across India send support requests in Hindi, Bangla and English, including mixed scripts and romanised forms. The helpdesk must reduce manual reading and forwarding, route urgent security issues ahead of routine requests, and help agents process tickets end to end. It must be a real agent tool, not only a classifier demonstration.

## Functional requirements and scope

1. Provide public web-form ticket intake and email-style JSON import. Return a ticket number to customers.
2. Detect language and script, including romanised Hinglish and Banglish.
3. Classify each ticket into one of: billing, technical, security incident, account, other.
4. Classify urgency and provide confidence for classification.
5. Route tickets using rules editable in an admin screen. Send low-confidence tickets to a triage queue.
6. Provide an agent workspace with queues, ticket thread, internal notes, statuses and SLA timers.
7. Draft replies in the customer's language using an LLM API or local model. Agents must be able to edit the draft before sending.
8. Provide reports for volume by language and category, routing accuracy based on agent corrections, and response times.
9. Support agent logins and roles.
10. Audit reroutes.
11. Keep model endpoint settings in a configuration file.
12. Include input validation, rate limiting on the public form, clear errors/logs and a health/status view (the health/status view is included in the scoring criteria).
13. The application must run end to end with included sample data and new tickets supplied by a reviewer.

## Explicit exclusions

- Real email server integration.
- Voice tickets.
- Languages beyond Hindi, Bangla and English.

## Day-plan deliverables

### Day 1: Data and thin slice

- Create 600 labeled synthetic tickets across English, Hindi, Bangla and romanised forms, with urgency labels.
- Design data structures for tickets, messages, queues, rules and corrections.
- Submit a ticket and show it landing in a queue.

### Day 2: Classification and routing

- Train or prompt classifiers and measure accuracy per language.
- Implement editable routing rules and low-confidence triage.
- Record agent corrections as feedback.

### Day 3: Agent workspace

- Implement queues, ticket thread, notes, statuses and SLA timers.
- Draft replies in the customer's language and allow editing before sending.
- Implement reports.

### Day 4: Packaging, security and tests

- One-command install with sample tickets and agents.
- Logins and roles, input validation and public-form rate limiting.
- Tests for detection, routing rules and SLA logic; produce per-language accuracy results.

### Day 5: Polish, documentation and release

- Have a Hindi or Bangla speaker check twenty drafted replies and fix tone/wording issues.
- Write README (install, configure, use, troubleshoot, uninstall) and CHANGELOG.
- Build versioned release artifact and run a clean-machine installation test using only README instructions.
- Record a 5–8 minute demo showing installation and real use.
- Zip release with source and README; upload it and the demo to Google Drive and share the link.

## Required hand-in

- Installable helpdesk with the 600 labeled sample tickets.
- Per-language accuracy table for language, category and urgency.
- Versioned release ZIP (or installer) containing source, README and CHANGELOG.
- A 5–8 minute demo video showing install and real use.

## Acceptance checks

1. Reviewer installs on a clean machine using only README in under 15 minutes.
2. App runs end to end on included sample data and on new reviewer-provided data.
3. Language detection is at least 95% correct on the sample set, including romanised tickets; category accuracy is reported per language.
4. Ticket mentioning a hacked account or ransomware is marked urgent and routed to the security queue.
5. Agent can reroute a ticket; the reroute appears in ticket history and routing accuracy report.
6. Code, UI copy and documentation are clear and consistent; no placeholders or unfinished work.

## Scoring rubric

| Area | Weight | Evaluation |
|---|---:|---|
| Installs and works end to end | 25% | Clean README-only installation, sample data loads, all main flows work without manual fixes |
| Usefulness and completeness | 20% | Tickets in all three languages reach the right queue and get a usable reply draft |
| Code quality and structure | 20% | Clear layout, sensible data model, validation, no secrets, no dead or unexplained generated code |
| UX and quality of writing | 15% | Neat consistent screens and labels, helpful empty/error states, precise wording |
| Reliability, tests and observability | 10% | Passing tests, clear logs, health/status view, visible error handling |
| Documentation and demo | 10% | README, CHANGELOG and honest demo showing install and real use |

## Suggested tools (not mandatory)

- Python (FastAPI) or Node.
- Language-identification library and an LLM API or local open-weights model.
- PostgreSQL or SQLite.
- React or server-rendered HTML.
- Docker.
- Similar tools are permitted.

## Dataset requirement

Create 600 synthetic tickets, written or generated and labeled by the candidate, across the three languages and romanised forms, with urgency labels; check them with a speaker of each language where possible.

## Derived verification checklist

- [ ] Public form and JSON intake return ticket numbers.
- [ ] Unicode and romanised language/script detection work; measure the sample-set language accuracy and target >=95%.
- [ ] Category and urgency classification include confidence; per-language accuracy is reported.
- [ ] Categories exactly match the five named labels; low confidence routes to triage.
- [ ] Admin can edit routing rules.
- [ ] Hacked-account and ransomware tickets are urgent and assigned to security.
- [ ] Agent authentication/roles, queues, thread, internal notes, statuses and SLA timers work.
- [ ] Reply generation uses an actual configured LLM API or local model, is in customer language, and is editable before sending.
- [ ] Corrections affect/store routing feedback and are counted in accuracy reporting.
- [ ] Reroutes are audited in ticket history and reports.
- [ ] Reports include language/category volume, routing accuracy and response times.
- [ ] Public form rate limit and validation work; logs and health/status route are available.
- [ ] 600 labeled synthetic records are included and load on fresh installation.
- [ ] Tests cover detection, routing, SLA, API/form flows, roles, persistence, import, replies, reports and errors.
- [ ] README covers install, configure, use, troubleshoot and uninstall; its commands are verified.
- [ ] CHANGELOG and versioned release archive are present and extractable.
- [ ] Clean-machine install from README completes in under 15 minutes.
- [ ] Twenty Hindi or Bangla reply drafts receive human language review; record review honestly.
- [ ] 5–8 minute demo video shows installation and actual product use.
- [ ] Submission format and upload instructions are confirmed from the portal before any upload.
- [ ] Separately from the application, choose the portal start date and submit a short daily progress report at the end of each of the five working days.

## Submission notes

The portal brief asks for the release ZIP and demo video to be uploaded to Google Drive and for a share link. The portal page provides no further upload destination, folder permissions, or submission form details in the visible brief. Do not claim upload/submission until the portal confirms it.
