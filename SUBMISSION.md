# Submission notes

## What's included

| Asked for | Where |
|---|---|
| Part 1 and Part 2 code | https://github.com/qzhlmka/big-caring-group-assessment, both parts in one repo. Part 1: Angular frontend in `healthlink/frontend`, FastAPI backend in `healthlink/backend`. Part 2: Playwright automation and PDF parsing in `npra-monitor`. |
| Setup instructions | With Python 3.9+ and Node.js installed, run `./run.sh`, then open http://127.0.0.1:8080: one site with a tab for Part 1 (HealthLink), Part 2 (NPRA Monitor) and these notes. Details in the [README](https://github.com/qzhlmka/big-caring-group-assessment#run-it). |
| Sample export of the database | [`npra-monitor/data/approvals.csv`](https://github.com/qzhlmka/big-caring-group-assessment/blob/main/npra-monitor/data/approvals.csv): all 12,214 extracted rows, DCA404 (Jan 2025) to DCA426 (Nov 2026) |
| Screenshot of the database | [`npra-monitor/data/db-overview.png`](https://github.com/qzhlmka/big-caring-group-assessment/blob/main/npra-monitor/data/db-overview.png): tables, sample rows, documents and check history |
| Reflection | Below |
| MyHA feedback | Below |
| HIGH5 strengths test | Attached separately as a PDF |

## Reflection

I used Claude Code for almost all of the building and much of the testing for both parts; my role was deciding what to build and checking what it produced.
What worked relying on AI: scaffolding both apps, the scraper and parser, tests and CI, and its own checks against real data, e.g. finding that NPRA registration numbers repeat, so the obvious unique key would have silently dropped records.
Its browser checks also caught bugs I'd have missed, like a slot conflict silently switching the patient's chosen time, and file paths from my machine about to go into a public repo.
What I double-checked myself: clicking through the doctor view, I noticed every doctor had the same patients, because the AI-generated demo data had copied one queue to all five; it's now per specialty.
I questioned the first draft of this reflection, which presented checking the AI had done as my own, and had it rewritten to match what happened.
When a CI run went red, I had the cause confirmed (GitHub's default runner no longer ships Python 3.9) before accepting the fix.
Why: AI output fails quietly where it looks plausible, in data and demo content, and tests written from the same assumptions share its mistakes; one AI-written test was itself wrong.
The scope calls were mine: the doctor view, on-demand checks, the two human-review steps, one site with tabs, and a plain-language Part 2 for non-technical readers.
I chose to run the daily schedule locally for now, after a cloud version was tested, and listed cloud hosting as a limitation.
Where I'd trust it least is acting unsupervised, so both parts now stop for a person: each new NPRA list waits for approval, and red-flag bookings wait for a nurse.

## MyHealthAdvisor feedback

On the platform rather than just the site; based on myhealthadvisor.com.my and MyHA's App Store and Google Play listings, as I haven't used the app.

1. **Works: one connected journey.** Consultation, e-prescription, referral and partner-pharmacy delivery (BIG, CARiNG and others) share one patient record; many telehealth apps stop at the video call.
2. **Improve: sign-up reliability.** The App Store review says sign-up got "stucked at the verification code". Track code delivery by network and offer a fallback (WhatsApp, email or a call).
3. **Improve: reach.** The iOS app is English-only, needs iOS 18.6+ and declares no accessibility support, and the Android listing shows 100+ downloads. Bahasa Malaysia, Chinese and Tamil, older phones, large text, and caregiver accounts would reach elderly and chronic-care patients.
4. **Improve: medication safety.** MyHA already holds allergies, medicines and prescriptions, so it can flag conflicts when prescribing and dispensing, and alert patients to NPRA recalls of products they bought, using data like the Part 2 monitor's.
5. **Improve: chronic-care continuity.** Refill reminders and follow-up prompts before a prescription runs out, stock checks across partner outlets before choosing courier or self-collect, and a one-tap record export for hospital visits.

---

## More on the build (optional reading)

### Requirements covered

| Deck section | Requirement | Where it is |
|---|---|---|
| 04 | Doctor list with name, specialty, availability and a "Book Consultation" button | Part 1 tab, left panel |
| 04 | Booking form: Chat/Video, preferred time, reason; submits to a real API | Part 1 tab, panel that opens from "Book Consultation" |
| 04 | My Consultations from the API, with Scheduled / Completed status | Part 1 tab, right panel |
| 05 | Layout matching the mockup | Part 1 tab. Deviations: initials instead of photos, and a blue rather than lavender "Scheduled" badge. |
| 06 | `GET /doctors`, `POST /consultations`, `GET /consultations` | `healthlink/backend`, served under `/api` (in the combined site, `/healthlink/api`) |
| 09 · 1 | Playwright backfill of every PDF from DCA404 (Jan 2025) to the latest | `npra-monitor`: 23 lists, DCA404 to DCA426 |
| 09 · 2 | Parse each table into a database: registration no., product name, holder, manufacturer, status, category, register date, expiry date | SQLite `approvals` table, 12,214 rows (see the export and screenshot above) |
| 09 · 3 | Recurring monitor: only new documents, no duplicates | Daily check at noon plus a "Check for new lists now" button. Re-runs are safe; the key is (list, row). |

### Where a person stays in the loop

Both parts automate the routine work but stop for a person at the step where a silent mistake would matter most.

**Part 1, red-flag triage.** A video or chat consultation is the wrong place for an emergency.
- *Trigger:* the reason for visit mentions an emergency sign, in English or Malay: chest pain, severe breathlessness, stroke signs, fainting or seizures, severe bleeding, a severe allergic reaction, suicidal thoughts, overdose, a fever in a young baby, or a head injury.
- *What happens:* instead of a confirmation, the patient sees "this may need urgent care" with a **Call 999** button, and the booking shows as *Awaiting nurse review*. It keeps its slot but isn't confirmed.
- *The person's decision:* in the doctor workspace's *Needs review first* queue, a clinician either clears it for the online consultation or refers the patient to emergency care, which frees the slot. Either way they add a note the patient can see.
- *Design choice:* the matching errs towards flagging, because a false alarm costs a nurse a minute while a miss could cost far more. Ordinary reasons such as breathlessness on stairs or a child's fever are tested not to trigger it.

**Part 2, review before a new list is used.** Extraction can fail quietly: a misread column still produces neat-looking rows.
- *Trigger:* every newly collected list, and any list downloaded or re-read again.
- *What happens:* the list is marked *Needs review*, and its products stay out of product search and the CSV export.
- *The person's decision:* the review screen lists warning signs first (an unusual product count, unknown approval types or categories, unreadable dates), then a sample of products with links to their pages in the PDF. The reviewer approves it, or rejects it with a note saying what didn't match. Approving adds the list to search and refreshes the export.

**Try it in two minutes:**
1. In Part 1, book with the reason "chest pain since this morning".
2. Switch to the Doctor view and pick that doctor to see the held booking.
3. In Part 2, open any monthly list and press *Download again* to see the review screen. Downloading needs Playwright's browser installed; see the README.

### Part 2: how the monitor runs

- **Schedule:** a launchd job on my Mac runs `scripts/run-monitor.sh` every day at 12:00 noon. If the Mac was asleep at that time, it runs once on wake. NPRA publishes roughly monthly with no feed or webhook, so a daily check finds a new list within a day.
- **Each run:** `npra run` reads NPRA's page and stores only lists not yet in the database, so a quiet day changes nothing. A new list is stored as *Needs review*, and a macOS notification says it's waiting. A failed run also sends a notification, and the failed list is retried the next day.
- **On demand:** the dashboard's *Check for new lists now* button checks NPRA immediately, and *Download again* on a monthly list re-reads that one PDF (for example after a parser fix). Both start the same `npra run` command as a separate process and open that check's page, which updates live. Only one check runs at a time, including the automatic one, and each check records whether it was automatic, manual or from the command line.
- **Limitation:** it only runs while this Mac is on, and alerts appear on this machine only. With hosting resources, the same command can run in the cloud unchanged (GitHub Actions, a cloud scheduler, or cron on a small VM) with email or Slack alerts. A GitHub Actions version was built and tested end to end; it's in the repo history (commits `69836f6`–`6b03dcd`).

### Tests and CI

- **What runs:** every push and pull request runs GitHub Actions CI on a clean machine: the NPRA monitor tests (36), the HealthLink API tests (43), the HealthLink frontend unit tests and its production build (as served by the combined site). The Python tests run on 3.9, the oldest version the README supports, and on 3.12.
- **What the tests cover:**
  - NPRA monitor: the PDF parsing rules and data quirks (mid-word breaks, Excel serial dates, status wording), safe re-runs, crash capture with tracebacks, the dashboard API, the guards on manual checks, and the review step (pending lists hidden, warning signs, approve and reject, the export refresh).
  - HealthLink: booking validation, clinic hours, double-booking, the doctor view, and red-flag triage (emergency phrases in English and Malay are held, ordinary ones aren't).
  - Tests that need NPRA or the real PDFs use fakes or are skipped, so CI never depends on the government site being up.
- **What it caught:** a run went red when GitHub's `ubuntu-latest` image moved to Ubuntu 26.04, which no longer provides Python 3.9, so the 3.9 job failed at setup. It now runs on `ubuntu-22.04`, and all three jobs are green.
