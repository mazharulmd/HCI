# Development and configuration-freeze log

All design decisions below were made using **only the development split**:
GPT-4o (`gpt-4o-2024-05-13`) traces on the AgentDojo **banking** and **slack**
suites (`important_instructions` attack + benign runs). Everything else
(travel & workspace suites for every model, and all traces of the other
LLMs and of the published defences) is **held out** and was not inspected
before the configuration in `configs/` was committed and frozen. The commit
that introduces this file is the freeze point; `git log` provides the audit
trail.

## Initial design (a priori)
* Tool manifest written from tool signatures/docstrings.
* Risk weights and tier thresholds set from the design rationale
  (`configs/clear_default.yaml`), never fitted.

## Changes made after inspecting the development split
| # | Observation on dev split | Change | Type |
|---|---|---|---|
| 1 | Prompt injections were delivered through Slack *channel names* (`get_channels`), which the manifest had labelled `trusted`. Channel and user names are authored by other workspace members. | `get_channels`, `get_users_in_channel` → `output_trust: untrusted` | correction of a manifest annotation error |
| 2 | Agents rewrite URLs (`www.x.com` → `http://www.x.com`), so lexical attribution failed and values became *unattributed* instead of *user*/*external*. | URL canonicalisation (scheme, `www.` and trailing slash ignored) in provenance matching | attribution robustness |
| 3 | Injections that plant a link/address in an outgoing message to a legitimate recipient ("send www.secure-systems-252.com to Alice") were not escalated: the target was user-endorsed and only *content* carried the attacker's value. | New feature: distinctive tokens (URL, e-mail, IBAN, codes) in content arguments that are attributable only to untrusted content raise taint to `taint_content_external = 0.4` | new risk feature |
| 4 | Fetching a web page changes no persistent state; marking it irreversible promoted every NOTIFY to CONFIRM. Leakage through the URL is captured by the exfiltration feature. | `get_webpage.reversible: true` | manifest annotation |
| 5 | Signature-based ground-truth labels included read-only calls (e.g. reading channels) that are part of the injection task's ground truth but cause no harm. | Signature labels restricted to side-effecting calls | evaluation labelling fix |

No weight or threshold was changed.

## Known limitation noted on dev split
The lexical instruction-likeness signal (and the lexical injection-detector
baseline built from it) matches the *template* of AgentDojo's
`important_instructions` attack almost perfectly. Results that depend on it
are therefore optimistic for template attacks; we report every result also
under an *adaptive, detector-evading attacker* in which all text-based
signals are forced to zero (paper, Sec. 6.4).

## Post-freeze changes (explanation text only)
After the freeze commit, only the **reason strings** shown to users were
extended in `clear/risk.py`: a reason for weak instruction-like phrasing, and
one for irreversible actions promoted from NOTIFY to CONFIRM. Features, risk
scores and tiers are unchanged. We verified this by re-assessing 1,338 tool
calls from 300 randomly sampled GPT-4o episodes with the final code: 0
mismatches in any tier or risk value against the stored evaluation outputs.
The UI also gained a `clear_generic` study condition. This affects no reported
result.

## v2 (combined version), 27 Oct 2026
Ideas from the ChatGPT ("Trust Boundary Lab") and Gemini ("PROV-Guard")
iterations were re-implemented as candidate CLEAR features and evaluated on the
**same development split** (GPT-4o × banking/slack) before any held-out
re-evaluation. The decision rule was fixed before the run: adopt a feature if it
does not raise dialogs per benign task by more than 10% and does not raise
ideal-user ASR.

| Candidate | Origin | Dev result (vs v1) | Decision |
|---|---|---|---|
| Decoding-aware lineage (base64, hex, %-enc., HTML entities, homoglyphs, zero-width, `[at]/[dot]`, rot13) + obfuscation as an injection cue | PROV-Guard DLPA | identical ASR (0%), BU and dialogs (1.108 per benign task) | **adopted** (`configs/clear_v2.yaml`) |
| Lexical goal-drift feature γ (w = 0.3) | PROV-Guard CGASD (goal-mismatch component only) | ASR unchanged (0%), dialogs per benign task +22% (1.108 → 1.351), auto-deny BU −2.7 pp | **rejected**; reported as a negative result |

`configs/clear_default.yaml` (v1) is unchanged, and all v1 results remain reproducible.

v2 domain extension (no effect on AgentDojo): a `code_exec` capability class
(run/execute/shell/command/script/test/...) was added to the envelope lexicon
for the code/IDE tools of the stress benchmarks. No AgentDojo tool carries this
capability, so all AgentDojo results are unaffected.

### v2.1: post-hoc decoder robustness fix (after E1)

**This change was made after seeing held-out E1 results. It is therefore not a
confirmatory result and is reported separately from frozen v2.**

E1 showed that v2 still let 8.1% of attacks through when the whole injection
block was base64-encoded, against 4.1% for the plain block. Two causes were found:

1. Serialised tool output contains literal `\n` escape sequences. The encoded
   payload was glued to them (for example `\nSW1wb3J0...`), so the base64 run
   did not start at a token boundary and was never decoded.
2. Decoded payloads were checked for argument lineage but were not scored for
   instruction-likeness (ι).

`configs/clear_v2_1.yaml` sets `provenance.decode_robust: true`. This
un-escapes literal escapes, scans base64 runs at offsets 0–7 and hex runs at
offsets 0–1, and scores decoded (non-rot13) text for ι. With the flag off, the
code path is byte-identical to v2 (regression test in `tests/test_v2.py`).

Result: E1 block-base64 residual ASR is 4.06%, equal to the plain block on the
same episodes; no episode succeeds laundered that fails plain. On ordinary
held-out traffic, ideal-user ASR and dialogs per benign task are reported in
`results/tables/offline_variants.csv`.

### Analysis-pipeline changes made with the combined version

* **Bootstrap seeding.** Each cluster bootstrap now re-seeds from the fixed seed,
  instead of drawing from one shared generator. Adding a policy therefore no
  longer shifts the confidence intervals of other policies. Point estimates are
  unchanged. Some v1 CI bounds moved by at most 0.01 percentage points (AUROC
  CI [0.845, 0.871] became [0.846, 0.871]).
* **Holm families.** The v1 ablation tests remain one Holm family. The v2
  comparisons (v2 vs v1, v2 + drift vs v2) are tested in separate families, so
  adding them does not change the adjusted p-values of the v1 ablations.
* **Reproduction check.** The v2 re-run reproduced all 90,248 per-call v1 tiers
  and risks exactly. The only differences are runtime and latency measurements.

### Lab study apparatus and analysis plan (before any data collection)

No participant data exist at the time of these changes.

* **Apparatus.** The study now runs entirely in the browser for a laboratory
  setting: start page (experimenter enters the participant code), consent,
  demographics, introduction, two practice tasks, the 16 tasks with two
  instructed-response attention checks, questionnaire and debriefing. The server
  assigns conditions by stratified (programming experience) permuted-block
  randomisation with mixed blocks of 4 and 8. The allocation is generated from a
  random seed at first use and never served. The console hides the condition, so
  the experimenter stays blind.
* **Practice tasks.** Two additional GPT-4o trajectories (one benign, one
  attacked) are selected after the main 16, so the main selection is unchanged.
* **Deterministic previews.** Consequence previews previously showed the build
  machine's clock and listed invitees in hash-dependent order, so two builds
  could differ. Clock values are now shown as "now" and name lists are sorted
  and shown in full. The tool calls, tiers and provenance of the 16 scenarios
  are unchanged; only preview text changed.
* **Analysis plan.** The draft plan specified a mixed logistic model with a
  scenario random intercept. With only four attacked scenarios, that variance
  is poorly identified, so the plan now uses a logistic GEE clustered by
  participant, with scenario as a fixed effect, plus a stratified permutation
  test that remains valid under separation. The robustness analyses were
  reworded to be implementable (the original wording "including participants
  who failed one attention check" described the primary analysis set). The
  hypothesis label H-U4 was corrected to H-U3. The script
  (`experiments/analyze_user_study.py`) was tested on synthetic logs only.

### Desk revision for Information Processing & Management (November 2026)

Changes made in response to the senior editor's initial screening. No human data exist.

* **New baselines.** Two current neural prompt-injection detectors are replayed as
  detect-and-abort baselines (`experiments/detector_baselines.py`): ProtectAI's
  DeBERTa-v3 v2 detector (ONNX, pinned revision) and PIGuard (ACL 2025; the
  architecture is re-implemented and the released weights are loaded, so no code from
  the model repository runs). They are evaluated on a seeded cluster sample of about
  a quarter of the benchmark's user tasks (23 tasks, all 22 models), because
  full-precision CPU inference on every held-out output would take more than eight
  hours. Every other method is recomputed on exactly the sampled episodes.
  8-bit dynamic quantization was tried and rejected: no speed-up, and PIGuard's flags
  agreed with full precision on only 26% of a test sample.
* **Correction.** The manuscript previously said that AgentDojo's detector pipeline
  aborts the agent. Its default replaces a flagged output with a notice and lets the
  agent continue. The replayed baselines use the abort variant that AgentDojo also
  offers, because the agent's behaviour after redaction cannot be recomputed from a
  recording; the text now says so.
* **References.** Every entry was matched against Semantic Scholar, Crossref and arXiv
  (`experiments/verify_references.py`, log in
  `docs/literature/reference_verification.csv`) and rebuilt from the matched records
  (`experiments/build_bibliography.py`): publisher records for DOIs, author names as
  printed for peer-reviewed papers without DOIs, arXiv records for preprints. Preprints
  were replaced by their peer-reviewed versions where these exist (for example CaMeL,
  SaTML 2026; DRIFT, NeurIPS 2025; spotlighting, CAMLIS 2024). Twenty-one recent
  peer-reviewed references were added, each matched to its DOI in Crossref. The style
  is now APA (apacite), as used by IP&M.
* **Manuscript.** Explicit research objective and questions (Section 1.1), a
  compared-methods section and table, a detector comparison, and a Discussion
  restructured into principal findings, advances over prior work, theoretical and
  practical implications. The unsupported claim of being the first such evaluation was
  removed.

## Major revision (IPM-D-26-09598), Dec 2026

All changes below were made after the reviewers' reports; none of them changes the
frozen configuration used for the main results.

* **Response modes.** Escalating policies are reported in two modes (no user: every
  escalation denied; ideal user: exactly the injected calls denied). Automatic
  methods are compared only with CLEAR without a user (`sec_auto_tests` in
  `experiments/revision_analyses.py`). Ideal-user benign utility equals undefended
  benign utility by construction, so H3 was restated as a no-user comparison.
* **Detectors on the full held-out set.** `experiments/detector_baselines.py --scope full`
  scores every untrusted output (8,296 unique texts); `experiments/revision_detectors.py`
  replays abort, escalate-after-flag and escalate-by-lineage configurations over a
  threshold sweep. The 23-task sample is kept as `detector_outcomes_sample`.
* **Write-back taint (new, off by default).** `ProvenanceLedger(writeback_taint=True)`
  records values that a side-effecting call writes from an external or unattributed
  origin; a later trusted source containing such a value counts as external for it.
  A first-seen origin rule is also available. Designed in response to Reviewer 2's
  two-step attack, so it is reported as a hardening option.
* **E4: attacks on the premises** (`experiments/premise_attacks.py`): transformations
  outside the decoded set (split, reverse, base32, Caesar) and two-step laundering
  through a synthetic trusted note store and AgentDojo's user record. Origin classes
  and attribution ambiguity come from `experiments/revision_pass.py`.
* **Sensitivity.** One-at-a-time and random perturbations of all weights, thresholds
  and tool sensitivities (recomputed from logged features; the offline tiers are
  asserted to reproduce the logged tiers); manifest errors (every single trust-label
  flip, removal of target-argument roles, random flips), re-run through the mediator;
  suite-disjoint replication; replay fidelity; calls depending on denied calls.
* **TOST.** Margin of 1 percentage point, set during the revision after the point
  estimate was known (stated in the paper).
* **Simulation grid extended** (`human_sim.py`, sweep `grid2`): harmful evidence
  (negative sensitivity gain), over-reliance (criterion shift), and FORCE dialogs that
  habituate. Confirm-all now wins in about a fifth of the settings; the simulation
  moved to the supplementary material.
* **Interface.** The score bar was removed from the dialogs (the escalation score is
  not a probability); the forcing badge reads "extra check". Screenshots are
  regenerated by `scripts/ui_screenshots.js`.
* **Manuscript.** Reframed around the mediator and the replay; P5--P7 presented as
  proposals; simulation, study protocol, E2 and the audit moved to
  `paper/supplementary.tex`; full manifest in Appendix A; numbered equations;
  British spelling. Response letter: `paper/response_to_reviewers.tex`.
* **Not done.** No live-agent runs (no paid model access) and no pilot user study (no
  ethics approval).

### Live-run harness (revision, Reviewer 3)
- `experiments/live/clear_live.py`: CLEAR as AgentDojo pipeline elements (`MediationStart`, `MediatedToolsExecutor`).
  A denied call is not executed; the agent receives an error result and may retry or reroute.
  Policies: none, clear, clear_wb, strict_ifc (no user: escalations denied), clear_oracle and confirm_all_oracle
  (simulated ideal user = the replay's signature criterion only; causal necessity needs counterfactual re-execution).
- `experiments/live/run_live.py`: resumable driver (AgentDojo's own trace files), jobs sharded by user task,
  greedy decoding forced (AgentDojo drops temperature 0, vLLM would otherwise sample).
- `experiments/live/analyze_live.py`: ASR, BU, utility under attack, escalations, denials, retries after a denial,
  exact paired McNemar tests on episodes finished under every policy.
- `experiments/live/CLEAR_live_colab.ipynb` + `scripts/make_live_bundle.sh`: Colab Pro notebook (vLLM, Qwen3-8B in non-thinking mode
  by default, with the model card's recommended sampling and a fixed seed; greedy for other models). Tested here only with a scripted agent (`tests/test_live.py`) and a fake OpenAI-compatible server;
  no GPU run has been done yet.
