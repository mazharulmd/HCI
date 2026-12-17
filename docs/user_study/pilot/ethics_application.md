# Application for ethical review: pilot user study

*Content for the university's ethics application form. Copy each section into
the matching field of the official form, and fill in every field in square
brackets. Supporting documents are listed in §15.*

## 1. Project
* **Title:** Reviewing the actions of an AI assistant: a pilot study of
  provenance-based confirmation dialogs
* **Principal investigator:** [name, position, department, e-mail, phone]
* **Co-investigators:** [names, positions, departments]
* **Supervising faculty member (if the PI is a student):** [name]
* **Planned start / end of data collection:** [dates, after approval]
* **Funding:** [none / source]
* **Review category requested:** [expedited / minimal-risk review, if the
  committee offers one]. The study is minimal-risk research with adults. It
  involves incomplete disclosure, which is explained in §8.

## 2. Lay summary
AI assistants can now read e-mails and documents and act for their users, for
example by sending messages or payments. Someone can hide instructions in an
e-mail or web page that trick the assistant into doing something its user never
asked for. We have designed a way for the assistant to ask its user before risky
actions, and to show where the important details of an action came from. This
pilot study asks adult volunteers to supervise a simulated assistant on 16 short
everyday tasks, in one of four versions of the interface. We record which actions
they approve or block and how long they take. They then answer a short
questionnaire. Nothing real happens: the e-mail, banking and other accounts are
simulated. The session takes about 35 minutes.

## 3. Aims
1. Find out whether the study procedure works as designed (feasibility).
2. Estimate, for each interface version, how often participants stop
   injected actions, how often they complete legitimate tasks, how many
   questions they are asked and how much effort it takes.
3. Obtain estimates for planning the sample size of a later, larger study.

The pilot tests no hypotheses. Details are in `pilot_protocol.md`.

## 4. Design and procedure
* Between-subjects experiment with four conditions (2 × 2 factorial). Each
  participant sees one version of the interface, assigned at random by the study
  software.
* A session takes place in a university computer laboratory and lasts about 35
  minutes:
  1. information and consent on screen;
  2. six demographic questions;
  3. two practice tasks;
  4. 16 tasks with two attention checks;
  5. questionnaire;
  6. debriefing on screen.
* The tasks are recorded runs of an AI assistant from a public research benchmark
  (AgentDojo). Four of the 16 contain a hidden attack. No live AI system is used,
  and no real account, message or payment is involved.
* A researcher is present to help with the use of the interface. The researcher
  does not know which version a participant sees.

## 5. Participants
* **Number:** 48 adults (12 per condition).
* **Inclusion:** aged 18 or over; reads English; has used e-mail.
* **Exclusion:** took part before; a student currently taught by one of the
  investigators.
* **Vulnerable groups:** none targeted. Minors are not eligible. The consent
  screen asks participants to confirm they are 18 or older.

## 6. Recruitment and voluntariness
* Notices on campus and in university mailing lists (`recruitment_notice.md`).
  Volunteers book a session by replying to [study e-mail address].
* Investigators do not recruit in their own classes and do not recruit students
  they currently teach. This avoids any perception that taking part, or not,
  affects grades.
* No course credit is given. Taking part has no effect on any academic
  assessment.
* Participants may stop at any time without giving a reason. They receive the
  full payment even if they stop early.

## 7. Informed consent
* Written information and consent are given on screen before any data are
  recorded (`../consent_form.md`, shown by `consent.html`). The participant ticks
  three boxes: has read the information, is 18 or older, agrees to take part.
* A participant who declines is thanked. Nothing beyond the refusal is recorded.
* A printed copy of the information sheet is offered to take home. [If the
  committee requires a signed paper consent form, it is kept with the payment
  records, separate from the study data; see §10.]
* [Optional, if the committee requires it: a Bangla translation of the
  information sheet and consent form.]

## 8. Incomplete disclosure (deception) and debriefing
* **What is withheld.** Participants are told that "some tasks may include
  problems you should catch". They are not told that these problems are hidden
  attacks, how many tasks contain one, or which tasks.
* **Why it is necessary.** The study measures whether people notice manipulated
  actions as they would in daily use. If participants knew which tasks contained
  attacks, or that attacks are the topic, they would examine every action with
  unusual care, and the results would overstate real-world protection. This
  attention effect is the quantity the study needs to measure.
* **Why the risk is minimal.** Nothing is withheld that could affect a
  participant's decision to take part. Participants are told that everything is
  simulated, what is recorded, and that they can stop at any time.
* **Debriefing.** Immediately after the questionnaire, a debriefing page
  (`../debriefing.md`) explains:
  * what prompt injection is;
  * which tasks contained attacks;
  * that nothing was real;
  * how to check AI assistants' actions in practice.

  The researcher answers questions.
* **Withdrawal after debriefing.** The debriefing page states that participants
  may withdraw their data, without penalty and with full payment, by giving their
  participant code to the researcher or by e-mail until [date].

## 9. Risks, burdens and benefits
* **Risks.** Minimal, comparable to everyday computer use:
  * **Boredom or fatigue** over 35 minutes. Participants can take a break or stop.
  * **Mild discomfort on learning they missed an attack.** The debriefing
    explains that such attacks are hard to spot. Individual results are not
    shown to anyone, and they are not judged.
  * **No sensitive topics.** The study involves no sensitive topics, no health
    data and no physical procedures.
* **Benefits.** No direct benefit beyond the payment and the debriefing's
  practical advice on checking AI assistants. The study informs the design of
  safer AI assistants.

## 10. Data
Full details are in `data_management_plan.md`. In summary:
* **Collected.** Interface decisions and their timing; questionnaire answers;
  two optional free-text answers; and six demographic answers in broad
  categories: age range, gender, programming experience, security training, use
  of AI assistants, use of e-mail and online banking.
* **Not collected.** No names, student IDs, e-mail addresses, IP addresses,
  audio, video or screen recordings.
* **Identification.** Each session has a random participant code. The researcher
  keeps a separate, access-controlled list that links names to codes only for
  payment and withdrawal. This list is destroyed when the withdrawal period ends,
  [or as required for financial audit].
* **Storage.**
  * The study software runs on a computer in the laboratory network and is not
    reachable from the internet.
  * After each session day, data are copied to [encrypted university storage].
  * Data are kept for [5] years and then deleted.
* **Sharing.** Results are reported only as group summaries. After publication,
  the anonymised data set may be shared in a research repository for replication.
  Free-text answers are checked and removed if they could identify anyone.

## 11. Compensation
[Amount] BDT per session, paid at the end of the session in [cash / mobile
payment], including to participants who stop early. The amount is set at or
above the local hourly rate for student work for 35 minutes. It is not large
enough to be an undue inducement.

## 12. Conflicts of interest
The investigators designed the interface being evaluated. To reduce bias:
* the procedure and analysis are preregistered before data collection
  (`preregistration_draft.md`);
* the condition is assigned by software and hidden from the researcher who runs
  the session;
* the analysis is a script written and tested before any data exist;
* all results are reported, whatever their direction.

## 13. Location and facilities
[Room / laboratory name], [university]. Several participants may take part at
once on separate computers, with screens not visible to each other.

## 14. Investigators' training
[Research-ethics or human-subjects training of each investigator, with dates, if
the committee requires it.]

## 15. Attached documents
Numbers are those of the files in the submission package.
* 02 Pilot protocol (`pilot_protocol.md`)
* 03 Full study protocol (`../protocol.md`)
* 04 Participant information and consent form (`../consent_form.md`)
* 05 Debriefing text (`../debriefing.md`)
* 06 Recruitment notice (`recruitment_notice.md`)
* 07 Questionnaires, demographic items, attention checks and task list, verbatim
  (`instruments.md`)
* 08 Data management plan (`data_management_plan.md`)
* 09 Draft preregistration (`preregistration_draft.md`)
* 10 Laboratory runbook (`../lab_runbook.md`)
* `figures/`: screenshots of the interface
