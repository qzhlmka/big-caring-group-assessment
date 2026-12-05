# Submission notes

**Code:** https://github.com/qzhlmka/big-caring-group-assessment
Both parts in one repo. Run `./run.sh`, then open http://127.0.0.1:8080: one site with a tab for Part 1 (HealthLink), Part 2 (NPRA Monitor) and these notes.

## Reflection

I used Claude Code for almost all of this: reading the brief, writing the code and tests for both parts, and much of the checking.
My part was deciding what to build, what it had to prove before I accepted it, and which trade-offs to make.
My standing instructions make it verify against real data and in a real browser at desktop and mobile widths, then report what it changed, instead of stopping when tests pass.
That is where the useful findings came from: real NPRA PDFs showed registration numbers repeat, so the obvious unique key would have silently dropped records.
The full backfill surfaced words split across lines, Excel serial dates and changing status wording; one AI-written test was itself wrong, a reminder that tests share the code's assumptions.
Driving the booking UI showed that after a slot conflict the form silently switched to a time the patient never chose; it now makes the patient choose again.
The scope calls were mine: a doctor-side view for HealthLink, a dashboard for the monitor's run history, extracted rows and error logs, and one site with tabs for both parts.
It first built the daily schedule on GitHub Actions and tested it end to end; I chose to run it locally with launchd for now and list cloud hosting as a limitation.
Testing that version also caught the database storing absolute file paths, which would have exposed my local directory in a public repo.
Where I'd trust it least is unattended data extraction, so in production I'd keep a human review of each new document's parsed rows.

## Part 2: how the monitor runs

- **Schedule:** a launchd job on my Mac runs `scripts/run-monitor.sh` every day at 12:00 noon. If the Mac was asleep at that time, it runs once on wake. NPRA publishes roughly monthly with no feed or webhook, so a daily check finds a new issue within a day.
- **Each run:** `npra run` reads the listing and stores only documents not yet in the database, so a quiet day changes nothing. When a new document is stored, the CSV export and database overview are refreshed and a macOS notification announces it. A failed run also sends a notification, and the failed document is retried the next day.
- **On demand:** the dashboard's *Check for new lists now* button checks NPRA immediately, and *Download again* on a monthly list re-reads that one PDF (for example after a parser fix). Both start the same `npra run` command as a separate process and open that check's page, which updates live. Only one run can go at a time, including a scheduled one already in progress, and every run records whether it was scheduled, manual or started from the command line.
- **Limitation:** it only runs while this Mac is on, and alerts appear on this machine only. With hosting resources, the same command can run in the cloud unchanged (GitHub Actions, a cloud scheduler, or cron on a small VM) with email or Slack alerts. A GitHub Actions version was built and tested end to end; it's in the repo history (commits `69836f6`–`6b03dcd`).

## Tests and CI

- **What runs:** every push and pull request runs GitHub Actions CI on a clean machine: the NPRA monitor tests (29), the HealthLink API tests (23), the HealthLink frontend unit tests and its production build (as served by the combined site). The Python tests run on 3.9, the oldest version the README supports, and on 3.12.
- **What the tests cover:** the PDF parsing rules and data quirks (mid-word breaks, Excel serial dates, status wording), idempotent re-runs, crash capture with tracebacks, the dashboard API and the guards on manual extraction; and for HealthLink, booking validation, clinic hours, double-booking and the doctor view. Tests that need NPRA or the real PDFs use fakes or are skipped, so CI never depends on the government site being up.
- **What it caught:** a run went red when GitHub's `ubuntu-latest` image moved to Ubuntu 26.04, which no longer provides Python 3.9, so the 3.9 job failed at setup. It now runs on `ubuntu-22.04`, and all three jobs are green.

## MyHealthAdvisor feedback

About the platform itself rather than the website. I haven't used the app, so these are based on what MyHA describes publicly and on its App Store and Google Play listings; some may already exist inside it.

1. **Works: one connected journey from consultation to medicine.** A consultation, its e-prescription, a referral and the partner pharmacy that fills it (BIG, CARiNG and others, by courier or self-collect) sit in one system with a shared patient record. That's the hard part of telehealth, and most competitors stop at the video call.
2. **Improve: make sign-up impossible to get stuck in.** The one written App Store review says sign-up was "stucked at the verification code". For a health app, a patient lost at sign-up may not come back. Monitor how many verification codes are actually delivered (by network) and offer a fallback channel such as WhatsApp, email or a voice call.
3. **Improve: reach the patients most likely to need it.** The iOS app is English-only, requires iOS 18.6 or later (older iPhones can't install it) and declares no accessibility support, and the Android app has around 100+ installs. Adding Bahasa Malaysia, Chinese and Tamil, supporting older phones, and supporting large text and screen readers would open it to elderly and chronic-care patients. Caregiver accounts would help too: a parent booking for a child, or an adult child managing a parent's medicines.
4. **Improve: use the joined-up data for medication safety.** MyHA holds each patient's allergies, current medicines and prescriptions, and fulfils them through its own pharmacies. It could check for allergy and drug-interaction conflicts automatically when a doctor prescribes and again when the pharmacy dispenses. It could also check products against NPRA's registration status, and alert patients if something they bought is recalled or its registration is cancelled, which is exactly the kind of data the Part 2 monitor collects.
5. **Improve: continuity for repeat and chronic care.** The record already holds diagnoses and medicines, so the system could send refill reminders and suggest a follow-up consultation before a prescription runs out. It could also check stock across partner outlets before a patient picks courier or self-collect, building on the recent outlet-selection update. A one-tap export of the record for a hospital visit would complete the "continuity of care" the site promises.
