# Data management plan: pilot user study

## 1. Data collected
| Data | Source | Identifying? |
|---|---|---|
| Consent (yes/no and time) | consent screen | no |
| Demographics: age range, gender (optional self-description), programming experience, security training, use of AI assistants, use of e-mail and online banking | demographics screen | no, broad categories |
| Each approve/deny decision, the task and action it concerns, and the decision time | study interface | no |
| Attention-check answers | study interface | no |
| SUS, NASA-TLX, trust scale answers | questionnaire | no |
| Two free-text answers about the interface | questionnaire | possibly, if a participant writes personal details |
| Participant code (random, e.g. `P017`) | entered by the researcher | links to the payment list only |

**Not collected:**
* names, student IDs, e-mail addresses or phone numbers in the study data;
* IP addresses (the study server does not log them);
* cookies for tracking;
* audio, video, eye tracking or screen recordings.

## 2. Separation of identities
* **Payment and withdrawal list.** Name, participant code, payment, and the date
  of any withdrawal. Kept by the principal investigator in [a locked cabinet /
  an encrypted file], separate from the study data.
* **Who can see it.** Only the principal investigator and [the person who makes
  payments].
* **Destruction.** The link between names and codes is destroyed when the
  withdrawal period ends on [date]. Payment records are kept as required by
  [university finance rules], without participant codes.

## 3. Storage and security
* **The study server.**
  * It runs on one computer in the laboratory network.
  * The other lab computers reach it through the local network only.
  * It is not exposed to the internet, and its status page answers only on the
    server computer itself.
* **Files.** The server writes one log file per participant, plus the allocation
  files, to `user_study_logs_pilot/`.
* **Back-ups.** After each session day, the folder is copied to [encrypted
  university storage]. It is then deleted from the laboratory computer when data
  collection ends.
* **Who can see the data.** The investigators named in the application.

## 4. Withdrawal
* A participant may withdraw until [date] by giving their code.
* Their log file is moved out of the analysis folder and deleted. The withdrawal
  is recorded.
* Their entry in the allocation record is kept without data, so that the
  randomisation remains auditable.

## 5. Retention and deletion
* The pseudonymous study data are kept for [5] years after publication, as
  required by [university / journal policy], and then deleted.
* The name–code list is destroyed as in §2.

## 6. Analysis and sharing
* **Analysis.** Done with a script written and tested before data collection
  (`experiments/analyze_user_study.py --pilot`).
* **Reporting.** Group-level only.
* **Shared data set.** After publication, an anonymised data set may be deposited
  in a research repository, with a data dictionary. It contains:
  * the decisions, timings, questionnaire scores and broad demographics;
  * no participant codes (they are replaced by new random numbers);
  * the free-text answers only after removal of anything that could identify a
    person.
* **Small groups.** A demographic category with fewer than 3 participants is
  merged or suppressed in the shared data.

## 7. Legal and institutional requirements
Data are handled under [the university's research data policy] and applicable
Bangladeshi law. [Name the policy or the data-protection officer, if any.]
