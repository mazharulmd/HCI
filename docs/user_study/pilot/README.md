# Pilot user study: ethics package

These documents prepare the pilot study requested in the major revision. No
participant data exist.

| File | Purpose |
|---|---|
| `ethics_application.md` | Answers for each section of the ethics application form |
| `pilot_protocol.md` | What the pilot adds to the full protocol: aims, N = 48, descriptive analysis, feasibility criteria, timeline |
| `../consent_form.md` | Participant information and consent (shown on screen by `consent.html`) |
| `../debriefing.md` | Debriefing (shown by `debrief.html`) |
| `recruitment_notice.md` | Poster and e-mail text |
| `instruments.md` | Every questionnaire item, the attention checks and the task list, verbatim from the software |
| `data_management_plan.md` | What is collected, separation of identities, storage, retention, sharing |
| `preregistration_draft.md` | AsPredicted answers, to submit after approval |
| `../lab_runbook.md` | How to run sessions |

## What the investigators must fill in
Search for `[` in these files and in `clear/ui/static/study_config.js`:
* names, positions and contacts;
* the ethics office contact and approval reference;
* the room;
* the payment amount in BDT and the payment method;
* the withdrawal deadline and the retention period;
* the storage location.

The study start page shows a red warning while any placeholder in
`study_config.js` is left.

## Steps
1. Fill in the placeholders. Submit the application with the attachments listed
   in its §15 on the university's own form.
2. Make any changes the committee asks for in these files and in the matching
   web pages (`clear/ui/static/consent.html`, `debrief.html`, `study_config.js`),
   so that participants see exactly the approved text. Then re-run
   `python scripts/export_study_instruments.py`.
3. After approval:
   * submit `preregistration_draft.md` to AsPredicted;
   * run up to 5 dry runs with `TEST` codes;
   * start the server with `--logs user_study_logs_pilot`.
4. After the last session, run
   `python experiments/analyze_user_study.py --logs user_study_logs_pilot --out results/user_study_pilot --pilot`.
   Then send the results folder for the manuscript update. Do not commit raw logs:
   `user_study_logs_pilot/` is excluded from git.
