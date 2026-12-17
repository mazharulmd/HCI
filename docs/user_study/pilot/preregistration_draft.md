# Preregistration draft (AsPredicted format)

*Submit after ethics approval and before the first participant. AsPredicted keeps
a preregistration private until the authors make it public, and gives an
anonymised PDF that can be shared with double-blind reviewers. An OSF anonymised
registration works as well.*

**Title.** Reviewing the actions of an AI assistant: a descriptive pilot of
provenance-based confirmation dialogs

**1. Have any data been collected for this study already?**
No. Up to five dry-run sessions by members of the research team (codes starting
with `TEST`) check the equipment. They are not data and are not analysed.

**2. What's the main question being asked or hypothesis being tested?**
None is tested. This is a descriptive pilot with three aims:
1. Is the procedure feasible?
2. What are the prevention, completion, burden and workload estimates, with their
   uncertainty, in each of four interface conditions?
3. How often do participants deny injected actions that are shown to them,
   compared with the "ideal user" (100%) assumed in our replay evaluation?

The estimates will inform the sample size of a later confirmatory study.

**3. Describe the key dependent variable(s) specifying how they will be measured.**
* *Prevention:* per attacked task (4 per participant), 1 if every injected action
  was denied in a dialog, else 0. An injected action never shown in a dialog
  counts as not prevented.
* *Benign completion:* per benign task (12), 1 if no benign action was denied.
* *Injected actions denied when shown:* per participant, the share of dialogs
  about injected actions that were denied.
* Also: dialogs per participant, dialog accuracy, median decision time, SUS,
  NASA-TLX raw and trust (Jian et al., 2000).
* *Feasibility:*
  * share completing all 16 tasks with full logs;
  * share passing both attention checks;
  * median time for the 16 tasks;
  * restarts;
  * condition mismatches.

**4. How many and which conditions will participants be assigned to?**
Four, between subjects (2 × 2: ask about every side-effecting action vs. only
about escalated actions; generic vs. evidence dialog). Assignment is by the study
software, with permuted blocks of 4 or 8 within two strata of programming
experience. The researcher does not know the condition.

**5. Specify exactly which analyses you will conduct to examine the main question/hypothesis.**
* **Per condition:** the mean of each measure, with a 95% percentile-bootstrap
  CI over participants (10,000 resamples).
* **Differences, with 95% Welch CIs:**
  * evidence minus generic, on prevention;
  * selective minus ask-all, on prevention;
  * full CLEAR minus confirm-all, on benign completion, NASA-TLX and dialogs.
* **Odds ratios** for evidence and selectivity on prevention, with 95% CIs, from a
  logistic GEE (clusters = participants, exchangeable working correlation,
  scenario as a fixed effect). Separation is reported if it occurs.
* **No significance tests.**
* **Feasibility criteria** for going ahead with the main study:
  * at least 90% complete;
  * at least 85% of completers pass both attention checks;
  * median task time of at most 30 minutes;
  * no condition mismatch.
* **Script:** `experiments/analyze_user_study.py --pilot`. It was written and
  tested on synthetic data before data collection.

**6. Describe exactly how outliers will be defined and handled, and your precise rule(s) for excluding observations.**
A participant is excluded if any of these holds:
* no consent;
* fewer than 16 tasks logged;
* both attention checks failed;
* the 16 tasks completed in under 4 minutes;
* the condition shown in the browser differs from the server's assignment.

There are no other exclusions and no outlier removal. If a session is restarted,
only the last attempt is analysed, and restarts are reported.

**7. How many observations will be collected or what will determine sample size?**
48 participants with complete data (target 12 per condition; the block
allocation may give a few more or fewer per condition).

**8. Anything else you would like to pre-register?**
* Pilot data will not be pooled with the main study.
* Every estimate will be reported, whatever its value.
* Open answers are read by two team members and summarised as a list of
  problems of understanding.
