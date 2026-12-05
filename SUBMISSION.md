# Submission notes

| Asked for | Where |
|---|---|
| Part 1 and Part 2 code | https://github.com/qzhlmka/big-caring-group-assessment. Part 1 (HealthLink): `healthlink/`. Part 2 (NPRA monitor): `npra-monitor/`. |
| Setup instructions | Run `./run.sh` on macOS or Linux, or `run` on Windows (Python 3.9+ and Node.js), then open http://127.0.0.1:8080. Details in the [README](https://github.com/qzhlmka/big-caring-group-assessment#run-it). |
| Sample export of the database | [`npra-monitor/data/approvals.csv`](https://github.com/qzhlmka/big-caring-group-assessment/blob/main/npra-monitor/data/approvals.csv): 12,214 rows, DCA404 (Jan 2025) to DCA426 (Nov 2026) |
| Screenshot of the database | [`npra-monitor/data/db-overview.png`](https://github.com/qzhlmka/big-caring-group-assessment/blob/main/npra-monitor/data/db-overview.png) |
| Reflection | Below |
| MyHA feedback | Below |
| HIGH5 strengths test | Attached separately as a PDF |

The full write-up (how each part works, where a person reviews, the AI features, scheduling and tests) is in the site's **Notes** tab and in [`NOTES.md`](https://github.com/qzhlmka/big-caring-group-assessment/blob/main/NOTES.md).

## Reflection

Claude Code wrote most of both parts, and its testing on real NPRA PDFs and in a browser caught bugs I'd have missed. My part was checking work that only looked finished: I caught demo data that gave every doctor the same patients, confirmed why a CI run failed before accepting the fix, and corrected a draft of this reflection that credited me with the AI's checking. Because AI output fails quietly where it looks plausible, both parts stop for a person: each new NPRA list needs approval against its PDF, and red-flag bookings wait for a nurse.

## MyHealthAdvisor feedback

Based on the website and the app store listings; I haven't used the app.

1. **Works:** consultation, e-prescription, referral and partner-pharmacy delivery share one patient record.
2. **Improve sign-up:** reviews say the verification code gets stuck; offer a fallback such as WhatsApp, email or a call.
3. **Improve reach:** Bahasa Malaysia, Chinese and Tamil, older phones, large text and caregiver accounts.
4. **Improve medication safety:** flag allergy and drug conflicts, and alert patients to NPRA recalls of products they bought.
5. **Improve chronic care:** refill reminders, stock checks across partner outlets, and a one-tap record export.
6. **Improve triage (from building HealthLink):** check the booking reason for emergency signs, show *Call 999*, and hold the booking until a nurse decides.
