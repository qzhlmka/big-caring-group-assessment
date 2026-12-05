# Notes

The full version of the submission notes: what was built, how each part works, where a person stays in the loop, the AI features, scheduling, and tests. The short version for the submission is [`SUBMISSION.md`](https://github.com/qzhlmka/big-caring-group-assessment/blob/main/SUBMISSION.md).

## What's included

| Asked for | Where |
|---|---|
| Part 1 and Part 2 code | https://github.com/qzhlmka/big-caring-group-assessment, both parts in one repo. Part 1: Angular frontend in `healthlink/frontend`, FastAPI backend in `healthlink/backend`. Part 2: Playwright automation and PDF parsing in `npra-monitor`. |
| Setup instructions | With Python 3.9+ and Node.js installed, run `./run.sh` (macOS or Linux) or `run` (Windows), then open http://127.0.0.1:8080: one site with a tab for Part 1 (HealthLink), Part 2 (NPRA Monitor) and these notes. Details in the [README](https://github.com/qzhlmka/big-caring-group-assessment#run-it). |
| Sample export of the database | [`npra-monitor/data/approvals.csv`](https://github.com/qzhlmka/big-caring-group-assessment/blob/main/npra-monitor/data/approvals.csv): all 12,214 extracted rows, DCA404 (Jan 2025) to DCA426 (Nov 2026) |
| Screenshot of the database | [`npra-monitor/data/db-overview.png`](https://github.com/qzhlmka/big-caring-group-assessment/blob/main/npra-monitor/data/db-overview.png): tables, sample rows, documents and check history |
| Reflection | Below |
| MyHA feedback | Below |
| HIGH5 strengths test | Attached separately as a PDF |

## Reflection

Relying on AI worked well for the building: Claude Code wrote most of both parts, from the Angular and FastAPI booking app to the Playwright scraper, PDF parser, tests and CI, and its testing on real NPRA PDFs and in a browser caught bugs I'd have missed, such as repeated registration numbers that would have been dropped and a booking form that changed a patient's chosen time. I double-checked work that only looked finished: I spotted that every doctor had the same patients because the AI's demo data had copied one queue to all five, I confirmed why a CI run failed before accepting the fix, and I pushed back on a draft of this reflection that credited me with the AI's checking. I also made both parts stop for a person (each new NPRA list needs approval against its PDF, and red-flag bookings wait for a nurse), because AI output fails quietly where it looks plausible and tests built on the same assumptions share its mistakes.

## MyHealthAdvisor feedback

On the platform rather than just the site; based on myhealthadvisor.com.my and MyHA's App Store and Google Play listings, as I haven't used the app.

1. **Works: one connected journey.** Consultation, e-prescription, referral and partner-pharmacy delivery (BIG, CARiNG and others) share one patient record; many telehealth apps stop at the video call.
2. **Improve: sign-up reliability.** The App Store review says sign-up got "stucked at the verification code". Track code delivery by network and offer a fallback (WhatsApp, email or a call).
3. **Improve: reach.** The iOS app is English-only, needs iOS 18.6+ and declares no accessibility support, and the Android listing shows 100+ downloads. Bahasa Malaysia, Chinese and Tamil, older phones, large text, and caregiver accounts would reach elderly and chronic-care patients.
4. **Improve: medication safety.** MyHA already holds allergies, medicines and prescriptions, so it can flag conflicts when prescribing and dispensing, and alert patients to NPRA recalls of products they bought, using data like the Part 2 monitor's.
5. **Improve: chronic-care continuity.** Refill reminders and follow-up prompts before a prescription runs out, stock checks across partner outlets before choosing courier or self-collect, and a one-tap record export for hospital visits.
6. **Improve: emergency triage before a booking is confirmed (from building HealthLink).** A patient with chest pain or stroke signs shouldn't wait for an online slot. In HealthLink, the reason for visit is checked against red-flag symptoms in English and Malay, plus an AI second opinion for symptoms described in everyday words. A flagged booking shows **Call 999** and waits in a nurse's queue until a clinician clears it or refers the patient to emergency care. MyHA could add the same step to its booking flow, keeping a clinician as the one who decides, if it doesn't screen for this already.

---

## More on the build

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
- *The person's decision:* a triage nurse works from the **Nurse view**, a review queue of held bookings for every doctor, soonest appointment first, showing how long each has waited and which flags came from the AI. After contacting the patient, the nurse either clears the booking for the online consultation or refers the patient to emergency care, which frees the slot, and can add a note. The doctor sees held bookings in their own workspace as *Waiting for nurse review*, read-only, and the nurse's decision and note once it's made.
- *Design choice:* the matching errs towards flagging, because a false alarm costs a nurse a minute while a miss could cost far more. Ordinary reasons such as breathlessness on stairs or a child's fever are tested not to trigger it.
- *AI second opinion:* keywords miss emergencies described in the patient's own words ("feels like an elephant on my chest"). After the keywords run, Claude reads the reason and may add flags from the same list, with a one-line reason the nurse sees. It can never remove a keyword flag or confirm, refer or cancel anything; its flags only hold the booking for the same nurse review. If it's off (`HEALTHLINK_AI_TRIAGE=off`), has no API key, or fails, the keywords run alone.

**Part 1, booking assistant (an AI agent).** Patients often don't know which doctor they need. *Not sure who to see? Ask the assistant* opens a chat with a Claude agent that asks a short follow-up question if needed, looks up doctors and open slots with tools, chooses which to call itself, and proposes a booking: for example a paediatrician with a video slot tonight for a child's fever.
- *What it can't do, enforced in code rather than the prompt:* it can't book. Its tools only read doctors and slots, and `propose_booking` checks the proposal against the booking form's rules and shows it to the patient. The patient presses **Confirm**, which calls the normal booking API, so red-flag triage and nurse review apply exactly as for a hand-made booking. Every patient message is also checked against the red-flag list by code, so **Call 999** appears even if the model doesn't mention it. A turn is capped at 6 model calls, a conversation at 20 messages.
- *Safety in the prompt:* it isn't a doctor, so it doesn't diagnose or suggest medicines, tells the patient to call 999 first for emergency signs, and replies in the patient's language.
- *Why only here:* the routine steps stay plain code. Booking rules, the NPRA download and the PDF parsing need to be exact and repeatable every time, and a wrong result there can look right. An agent fits where the input is open-ended (a patient describing symptoms in their own words) and a person checks the result (the patient confirms the booking).
- *How it runs:* on the Claude Messages API (`claude-opus-5-5`), in the same server process, with conversations kept in memory only. A hosted agent service was the other option, but it would keep patients' symptom descriptions in stored sessions. When it's off (`HEALTHLINK_ASSISTANT=off`) the button is hidden; with no API key the chat links to AI settings, and on a failure it says it's unavailable and points to the doctor list. The booking form works as before either way.
- *Trying it with your own key (AI settings):* the header's **AI settings** button lets a reviewer paste their own Claude API key, so the AI features work on a server that has no `ANTHROPIC_API_KEY`. *Save and test* checks the key with a model lookup (no tokens spent) and keeps it only if it works. The key stays in that browser tab (sessionStorage, gone when the tab closes) and is sent only with AI requests: the assistant, the key check, and new bookings (for the triage second opinion), in an `X-Anthropic-Key` header. The server uses it for that request and doesn't save or log it. A server key, if set (in the environment or in `.env` at the repo root, which git ignores), is used when the page sends none. Since whoever runs the server could see a pasted key, the dialog says to use one you can revoke. In production, patients would never see this; the key would only live on the server.

**Part 2, review before a new list is used.** Extraction can fail quietly: a misread column still produces neat-looking rows.
- *Trigger:* every newly collected list, and any list downloaded or re-read again.
- *What happens:* the list is marked *Needs review*, and its products stay out of product search and the CSV export.
- *The person's decision:* the review screen lists warning signs first (an unusual product count, unknown approval types or categories, unreadable dates), then a sample of products with links to their pages in the PDF. The reviewer approves it, or rejects it with a note saying what didn't match. Approving adds the list to search and refreshes the export.

**Try it in two minutes:**
1. In Part 1, book with the reason "chest pain since this morning".
2. Switch to the **Nurse** view to see it in the review queue, and clear or refer it. (The Doctor view, as that doctor, shows it as waiting for nurse review.)
3. In Part 2, open any monthly list and press *Download again* to see the review screen. Downloading needs Playwright's browser installed; see the README.
4. **Try the two AI features.** Open **AI settings** in Part 1's header, paste a Claude API key and press *Save and test* (or put it in `.env` as `ANTHROPIC_API_KEY=...`, copied from `.env.example`, and restart the site). The dialog's *How to try it* section walks through both:
   - *Booking assistant:* press *Open the assistant* (or *Not sure who to see? Ask the assistant* on the Patient view), pick a sample message such as "My daughter has had a fever since last night", and check the booking it proposes before pressing *Confirm booking*.
   - *Triage second opinion:* press *Book Consultation* for any doctor, then *Use the AI test example* under Reason for visit ("Feels like an elephant is sitting on my chest…", which the keyword list doesn't catch), and book. The booking is held with *Call 999* advice. In the Nurse view it's in the review queue, marked *AI flag*, with *Raised by the AI check* and Claude's reason.

   The sample messages and the test-example link appear only once a key is set.

### Part 2: how the monitor runs

- **Schedule, on a Mac or a Windows PC:** a daily job runs the check at 12:00 noon using the computer's own scheduler. NPRA publishes roughly monthly with no feed or webhook, so a daily check finds a new list within a day.

  | | macOS | Windows |
  |---|---|---|
  | Scheduler | launchd | Task Scheduler |
  | Set it up | `scripts/schedule.sh install` | `powershell -ExecutionPolicy Bypass -File scripts\schedule.ps1 install` |
  | Each run calls | `scripts/run-monitor.sh` | `scripts\run-monitor.ps1` |
  | Missed time (asleep or off) | runs once on wake | runs once when the PC is next on ("start when available") |
  | Alerts | macOS notification | Windows notification |

  Both scripts also take `run-now`, `status` and `uninstall`, accept `NPRA_HOUR` / `NPRA_MINUTE` for another time, and find Python in `npra-monitor/.venv` or the combined site's `.venv` (or `NPRA_PYTHON`, which install writes into the job). Both append to the same `data/monitor.log`, and the dashboard shows the next automatic check whichever scheduler set it up. The Windows scripts were tested on Windows 11: a real check against NPRA, the missing-Python alert, and the task definition. The Mac scripts were checked for syntax, their generated launchd file, and the run logic.
- **Each run:** `npra run` reads NPRA's page and stores only lists not yet in the database, so a quiet day changes nothing. A new list is stored as *Needs review*, and a desktop notification says it's waiting. A failed run also sends a notification, and the failed list is retried the next day.
- **On demand:** the dashboard's *Check for new lists now* button checks NPRA immediately, and *Download again* on a monthly list re-reads that one PDF (for example after a parser fix). Both start the same `npra run` command as a separate process and open that check's page, which updates live. Only one check runs at a time, including the automatic one, and each check records whether it was automatic, manual or from the command line.
- **Limitation:** it only runs while that computer is on, and alerts appear on that machine only. With hosting resources, the same command can run in the cloud unchanged (GitHub Actions, a cloud scheduler, or cron on a small VM) with email or Slack alerts. A GitHub Actions version was built and tested end to end; it's in the repo history (commits `69836f6`–`6b03dcd`).

### Tests and CI

- **What runs:** every push and pull request runs GitHub Actions CI on a clean machine: the NPRA monitor tests (41), the HealthLink API tests (86), the HealthLink frontend unit tests and its production build (as served by the combined site). The Python tests run on 3.9, the oldest version the README supports, and on 3.12.
- **What the tests cover:**
  - NPRA monitor: the PDF parsing rules and data quirks (mid-word breaks, Excel serial dates, status wording), safe re-runs, crash capture with tracebacks, the dashboard API, the guards on manual checks, the review step (pending lists hidden, warning signs, approve and reject, the export refresh), and reading the daily schedule from launchd or Windows Task Scheduler.
  - HealthLink: booking validation, clinic hours, double-booking, the doctor view, red-flag triage (emergency phrases in English and Malay are held, ordinary ones aren't), the AI second opinion (it can add but never remove flags, and bookings still work when it's off or failing), and the booking assistant agent (its tools return real slots, it proposes but never books, bad tool calls go back to it as errors, the emergency banner comes from code, and the loop stops after 6 steps), and AI settings (a pasted key is used for that request only, a badly shaped key is refused before calling Claude, with no key anywhere the AI is skipped or the chat points to AI settings, and a key Claude rejects is reported as such). The AI tests use a scripted fake Claude, so they never call the API; the SDK needs Python 3.10+, so its tests are skipped on 3.9.
  - Tests that need NPRA or the real PDFs use fakes or are skipped, so CI never depends on the government site being up.
- **What it caught:** a run went red when GitHub's `ubuntu-latest` image moved to Ubuntu 26.04, which no longer provides Python 3.9, so the 3.9 job failed at setup. It now runs on `ubuntu-22.04`, and all three jobs are green.
