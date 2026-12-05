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

- **Schedule:** a launchd job on my Mac runs `scripts/run-monitor.sh` every day at 08:17. If the Mac was asleep at that time, it runs once on wake. NPRA publishes roughly monthly with no feed or webhook, so a daily check finds a new issue within a day.
- **Each run:** `npra run` reads the listing and stores only documents not yet in the database, so a quiet day changes nothing. When a new document is stored, the CSV export and database overview are refreshed and a macOS notification announces it. A failed run also sends a notification, and the failed document is retried the next day.
- **On demand:** the dashboard's *Run extraction now* button checks NPRA immediately, and *Re-extract* on a document downloads and re-parses that one PDF (for example after a parser fix). Both start the same `npra run` command as a separate process and open that run's page, which updates live with its log. Only one run can go at a time, including a scheduled one already in progress, and every run records whether it was scheduled, manual or started from the command line.
- **Limitation:** it only runs while this Mac is on, and alerts appear on this machine only. With hosting resources, the same command can run in the cloud unchanged (GitHub Actions, a cloud scheduler, or cron on a small VM) with email or Slack alerts. A GitHub Actions version was built and tested end to end; it's in the repo history (commits `69836f6`–`6b03dcd`).

## Tests and CI

- **What runs:** every push and pull request runs GitHub Actions CI on a clean machine: the NPRA monitor tests (29), the HealthLink API tests (23), the HealthLink frontend unit tests and its production build (as served by the combined site). The Python tests run on 3.9, the oldest version the README supports, and on 3.12.
- **What the tests cover:** the PDF parsing rules and data quirks (mid-word breaks, Excel serial dates, status wording), idempotent re-runs, crash capture with tracebacks, the dashboard API and the guards on manual extraction; and for HealthLink, booking validation, clinic hours, double-booking and the doctor view. Tests that need NPRA or the real PDFs use fakes or are skipped, so CI never depends on the government site being up.
- **What it caught:** a run went red when GitHub's `ubuntu-latest` image moved to Ubuntu 26.04, which no longer provides Python 3.9, so the 3.9 job failed at setup. It now runs on `ubuntu-22.04`, and all three jobs are green.

## MyHealthAdvisor feedback

1. **Works: it's clear what MyHA is and why to trust it.** The opening line covers teleconsultation, e-pharmacy and records in one sentence. Naming real partner pharmacies (BIG, CARiNG, Georgetown, Wellings, Ting) does more for trust than any slogan.
2. **Works: the range of professionals is a real differentiator.** Ten disciplines, from pharmacist and dietitian to clinical psychologist and audiologist, go well beyond a GP-only telehealth app, and the icon grid makes that easy to scan.
3. **Improve: add a trust and legal footer.** The footer has only the logo and "© 2026 LW Medical Associates". There's no privacy policy, terms, PDPA notice, contact details or company registration. For a platform that stores medical records, the privacy policy is the most important link that's missing.
4. **Improve: answer what a patient needs to know before downloading.** The site doesn't say what a consultation costs, when doctors are available ("anytime" isn't specific), or how quickly patients are seen. Every route leads to "Download App". The ten specialist tiles look clickable but aren't, so they're dead ends. Even a read-only doctor list or a fees page would help people decide.
5. **Improve: polish.** The "Healthcare Updates / Articles" section shows a heading with no articles, so it should be filled or hidden. 52 of the 57 images have no alt text. On a 375px phone screen, a large empty block appeared under the hero on first load during my check (probably a scroll-triggered animation).
