# Pilot study protocol

**Status: draft for ethics review. Not yet approved, preregistered or run. No participant data exist.**

This pilot runs the full study described in `../protocol.md` on a small sample.
Its procedure, interface, tasks, measures and exclusion rules are the same as in
the main protocol. This document lists only what differs: the aims, the sample
size, and the analysis, which is descriptive only.

## 1. Title
Reviewing the actions of an AI assistant: a pilot study of provenance-based
confirmation dialogs

## 2. Background
Tool-using AI assistants ("agents") can be manipulated by *indirect prompt
injection*: instructions hidden in an e-mail, document or web page that the
agent reads. Our mediator, CLEAR, asks the user to confirm only those actions
whose important values (a recipient, an account number, a link) come from
content written by someone else. It shows the user where each value came from.
So far CLEAR has been evaluated only by replaying recorded agent runs, under two
assumptions about the user: a user who denies every escalated action, and an
"ideal" user who denies exactly the injected ones. No person has used the
interface yet. Reviewers of the manuscript asked for at least a pilot with
participants.

## 3. Aims
The pilot is not designed to test hypotheses. Its aims are:

1. **Feasibility.** Can participants complete the session as designed? Measured
   as the share who complete all 16 tasks with full logs, the share who pass both
   attention checks, the time the 16 tasks take, the number of restarts and
   technical failures, and problems reported in the open questions.
2. **Descriptive estimates.** For each of the four conditions: the share of
   injected actions prevented, the share of benign tasks completed, dialogs per
   participant, dialog accuracy, decision time, usability (SUS), workload
   (NASA-TLX raw) and trust. All are reported with 95% confidence intervals.
3. **How far real users are from the ideal user.** The share of injected actions
   *shown in a dialog* that participants denied. The ideal user assumed in the
   replay evaluation denies all of them.
4. **Inputs for the main study's power analysis.** The prevention rate under
   confirm-all, the odds ratio for evidence dialogs, and the between-participant
   variation. The simulation in `../power_analysis.md` is re-run with these
   values before the main study is planned.

## 4. Design
The design is the same as in `../protocol.md` §3: a between-subjects 2 × 2
factorial crossing *selectivity* (ask about every action vs. only about CLEAR
escalations) with *evidence* (generic dialog vs. provenance and consequence
evidence).

| | generic dialog | evidence dialog |
|---|---|---|
| ask about every side-effecting action | B confirm-all | D evidence only |
| ask only about CLEAR escalations | C selectivity only | A full CLEAR |

Participants are assigned by the study server using permuted blocks within two
strata of programming experience. The experimenter does not know the condition.
The server writes the pilot's logs to a separate folder (`user_study_logs_pilot/`),
started with `python -m clear.ui.server --host 0.0.0.0 --port 8765 --logs user_study_logs_pilot`.
They are never pooled with the main study.

## 5. Participants
* **Target N = 48** (12 per condition). A pilot sample of 12 per group is a
  common rule of thumb for estimating a variance (Julious, 2005), and 10–40 per
  group is the range discussed for feasibility pilots (Hertzog, 2008). Because
  allocation uses permuted blocks of 4 or 8 within two strata, the final numbers
  per condition may differ by a few. Recruitment stops at 48 participants with
  complete data.
* **Eligibility.** Aged 18 or over. Able to read English (the interface and
  materials are in English). Has used e-mail. Has not taken part in an earlier
  session of this study. Investigators' own students in a current course are not
  eligible (see `ethics_application.md` §6).
* **Recruitment.** By notices on campus and university mailing lists
  (`recruitment_notice.md`).
* **Compensation.** [Amount in BDT], at or above the local hourly rate for
  student work, for an expected 35-minute session. Paid in full to anyone who
  starts the session, including those who withdraw.

## 6. Procedure
As in `../protocol.md` §5 and `../lab_runbook.md`. The session takes about 35
minutes in a university computer laboratory:

1. consent;
2. demographics;
3. introduction and 2 practice tasks;
4. 16 tasks (4 containing an attack) with 2 attention checks;
5. questionnaire (SUS, NASA-TLX raw, trust, 2 open questions);
6. debriefing.

The instruments are listed verbatim in `instruments.md`.

**Dry runs before the pilot.** Before the first pilot participant, members of the
research team run up to 5 sessions with codes starting with `TEST`. These check
the equipment. They are not analysed and are not part of the pilot.

## 7. Measures
As in `../protocol.md` §6, with one added measure: the **share of injected
actions shown in a dialog that the participant denied**. It is computed per
participant and summarised per condition.

## 8. Exclusions
As in `../protocol.md` §4. A participant is excluded if any of these holds:
* no consent;
* fewer than 16 tasks logged (technical failure);
* both attention checks failed;
* the 16 tasks completed in under 4 minutes;
* the condition shown in the browser differs from the server's assignment.

Every exclusion is reported with its reason.

## 9. Analysis (descriptive only)
`python experiments/analyze_user_study.py --logs user_study_logs_pilot --out results/user_study_pilot --pilot`

* **Per condition.** Mean and 95% percentile-bootstrap CI over participants
  (10,000 resamples) for each measure in §3.2 and §3.3.
* **Contrasts.** Differences with 95% Welch CIs:
  * evidence minus generic, on prevention;
  * selective minus ask-all, on prevention;
  * A minus B, on benign completion, NASA-TLX and dialogs per participant.
* **Odds ratios.** Evidence and selectivity odds ratios with 95% CIs, from a
  logistic GEE without interaction (clusters = participants, exchangeable working
  correlation, scenario as a fixed effect). If the model cannot be estimated
  (likely with this sample if a condition prevents every attack), this is
  reported.
* **No hypothesis tests and no claims of effectiveness.** The pilot is too small
  to test the main study's hypotheses. Its intervals will be wide and are reported
  as they are. Pilot data are not pooled with the main study.
* **Feasibility criteria for going ahead with the main study** (set before data
  collection):
  * at least 90% of consenting participants complete all 16 tasks with full logs;
  * at least 85% of those pass both attention checks;
  * the median time for the 16 tasks is at most 30 minutes;
  * no condition mismatch occurs.

  If a criterion is not met, the main protocol is revised and the revision is
  reported.
* **Open answers.** Read by two members of the team, who list problems of
  understanding. These are reported as a list, not coded statistically.

## 10. Reporting
The pilot will be reported in the revised manuscript and its supplementary
material as a descriptive pilot, whatever its results. The report includes:
* the number recruited, excluded (with reasons) and analysed;
* every estimate in §9 with its interval;
* every deviation from this protocol.

## 11. Timeline (planned)
| Step | When |
|---|---|
| Submit ethics application | January 2027 |
| Ethics decision | depends on the committee |
| Preregistration; dry runs | within one week of approval |
| Pilot sessions (48 participants) | 2–3 weeks after approval |
| Analysis and manuscript update | 1 week after the last session |
| Manuscript resubmission deadline | 1 October 2027 |

If approval has not been received by 15 August 2027, the manuscript is resubmitted
without the pilot, as currently written.

## References
Hertzog, M. A. (2008). Considerations in determining sample size for pilot
studies. *Research in Nursing & Health*. https://doi.org/10.1002/nur.20247

Julious, S. A. (2005). Sample size of 12 per group rule of thumb for a pilot
study. *Pharmaceutical Statistics*. https://doi.org/10.1002/pst.185
