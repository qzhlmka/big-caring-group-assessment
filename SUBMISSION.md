# Submission notes

**Code:** https://github.com/qzhlmka/big-caring-group-assessment
Both parts in one repo. Run `./run.sh`, then open http://127.0.0.1:8080: one site with a tab for Part 1 (HealthLink), Part 2 (NPRA Monitor) and these notes.

## Reflection

I relied on Claude Code for scaffolding, the scraper, the parser, the API and most tests; my own time went into checking the data and behaviour, where AI output fails silently.
Part 2: inspecting real PDFs first showed registration numbers repeat, so the obvious "unique reg no" key would have silently dropped records.
After the backfill I reviewed distinct values rather than row counts and found mid-word line breaks, Excel serial dates, and status wording that drifted between issues.
Checking the Excel date conversion by hand showed the AI-written test was wrong, not the code: tests built on the same assumptions share the same mistakes.
I proved "no duplicates" by deleting the latest document and re-running, locally and in a GitHub Actions version tested end to end.
Reviewing that version caught absolute file paths in the database that would have exposed my local directory in a public repo.
I then scheduled it locally with launchd to fit my resources, and listed cloud hosting as a limitation.
Part 1: I drove the UI in a browser rather than trusting passing tests.
Simulating another patient taking the chosen slot showed the form silently switched to a different time; I changed it to ask the patient to choose again.
I also checked that times show in Malaysia time whatever the device's timezone.

## Part 2: how the recurring monitor runs

- **Schedule:** a launchd job on my Mac runs `scripts/run-monitor.sh` every day at 08:17. If the Mac was asleep at that time, it runs once on wake. NPRA publishes roughly monthly with no feed or webhook, so a daily check finds a new issue within a day.
- **Each run:** `npra run` reads the listing and stores only documents not yet in the database, so a quiet day changes nothing. When a new document is stored, the CSV export and database overview are refreshed and a macOS notification announces it. A failed run also sends a notification, and the failed document is retried the next day.
- **Limitation:** it only runs while this Mac is on, and alerts appear on this machine only. With hosting resources, the same command can run in the cloud unchanged (GitHub Actions, a cloud scheduler, or cron on a small VM) with email or Slack alerts. A GitHub Actions version was built and tested end to end; it's in the repo history (commits `69836f6`–`6b03dcd`).

## MyHealthAdvisor feedback

1. **Works: it's clear what MyHA is and why to trust it.** The opening line covers teleconsultation, e-pharmacy and records in one sentence. Naming real partner pharmacies (BIG, CARiNG, Georgetown, Wellings, Ting) does more for trust than any slogan.
2. **Works: the range of professionals is a real differentiator.** Ten disciplines, from pharmacist and dietitian to clinical psychologist and audiologist, go well beyond a GP-only telehealth app, and the icon grid makes that easy to scan.
3. **Improve: add a trust and legal footer.** The footer has only the logo and "© 2026 LW Medical Associates". There's no privacy policy, terms, PDPA notice, contact details or company registration. For a platform that stores medical records, the privacy policy is the most important link that's missing.
4. **Improve: answer what a patient needs to know before downloading.** The site doesn't say what a consultation costs, when doctors are available ("anytime" isn't specific), or how quickly patients are seen. Every route leads to "Download App". The ten specialist tiles look clickable but aren't, so they're dead ends. Even a read-only doctor list or a fees page would help people decide.
5. **Improve: polish.** The "Healthcare Updates / Articles" section shows a heading with no articles, so it should be filled or hidden. 52 of the 57 images have no alt text. On a 375px phone screen, a large empty block appeared under the hero on first load during my check (probably a scroll-triggered animation).
