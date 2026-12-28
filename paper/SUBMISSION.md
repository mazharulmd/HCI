# Submission package: *Information Processing & Management* (Elsevier)

## Major revision (IPM-D-26-09598)

Build: `scripts/build_paper.sh` (manuscript, supplement, response; the response
takes its section and table numbers from the other two through `xr-hyper`, so
build in that order), then
`python scripts/latex_to_docx.py --out paper/submission_ipm/Manuscript_anonymized.docx`.

| Editorial Manager item type | File in `paper/submission_ipm/` |
|---|---|
| Cover letter (required) | `Cover_letter_revision.docx` |
| Revised manuscript without author details (marked up) (required) | `Manuscript_anonymized_marked_up.pdf` (`scripts/make_marked_up.sh`: changes since the reviewed version, commit 55e4a15; added text highlighted in yellow, deleted text small and red) |
| LaTeX source files (required) | `Manuscript_LaTeX_source.zip`: clean manuscript `main.tex` and marked-up `Manuscript_anonymized_marked_up.tex` (both compile with pdfLaTeX + BibTeX), `references.bib`, `.bbl` files and figures `Fig1.pdf`–`Fig6.pdf` (named by figure number), all in one folder because Editorial Manager cannot process subfolders (tables are merged into the `.tex` files); no `supplementary.tex`. Built by `scripts/make_marked_up.sh` |
| Title page with author details (required) | `Title_page.docx` |
| Response to reviewers | `Response_to_reviewers.pdf` or `.docx` (`python scripts/response_to_docx.py`, after the PDFs are built); the reply boxes take `Reply_boxes_for_Editorial_Manager.txt` |
| Highlights | `Highlights.docx` |
| Supplementary material | `Supplementary_material.pdf` or `.docx` (`python scripts/latex_to_docx.py --source supplementary --out paper/submission_ipm/Supplementary_material.docx`) |
| Abstract field (Manuscript Data step) | paste `Abstract_for_Editorial_Manager.txt` (Reviewer 3 asked for the two abstracts to match) |

Before uploading:

* Paste the revised abstract from `main.tex` into the Editorial Manager abstract
  field (Reviewer 2 noted that the field still held the old abstract).
* Do **not** open and re-save `Manuscript_anonymized.docx` in Word: Word writes
  the account name into the document properties (this happened in the first
  upload). If it must be edited, run File > Info > Inspect Document > Document
  Properties and Personal Information > Remove All before uploading.
* Check the PDF that Editorial Manager builds: it is rendered from the DOCX.
* Live runs: one open-weight agent (Qwen3-8B-FP8, all 1,046 episodes, six
  policies) is reported in Section "Live agent evaluation", Supplementary S8,
  the response (Reviewer 2 point 5, Reviewer 3 live request) and the cover
  letter. The response says plainly that the two models Reviewer 3 named were
  not run. Regenerate the live numbers with
  `python experiments/live/analyze_live.py <logdir> --out results/live/qwen3-8b-fp8`
  and `python experiments/live/live_tables.py results/live/qwen3-8b-fp8`.
* No pilot study was run; the response says Reviewer 3's reframing option was
  taken.
* The main text is longer than the reviewed version (about 13,200 against 10,600
  words between abstract and references); the response says so.

The review is **double-anonymized**: the manuscript contains no author names,
affiliations or identifying links; author details are only on the title page.

## Building the package

```bash
scripts/build_paper.sh                                   # paper/main.pdf (anonymized manuscript)
python scripts/latex_to_docx.py --out paper/submission_ipm/Manuscript_anonymized.docx
python scripts/latex_to_docx.py --source supplementary --out paper/submission_ipm/Supplementary_material.docx
```

The upload files (manuscript PDF/DOCX/LaTeX zip, highlights, title page, cover
letter) are kept in `paper/submission_ipm/`, which is **not** tracked by git,
because the title page and cover letter contain the authors' personal details.

## Upload checklist (required files on the submission form)

| Upload type | File |
|---|---|
| Cover letter (with the point-by-point response to the editor) | `Cover_letter_with_response.docx` (or `.pdf`) |
| Manuscript without author details | `Manuscript_anonymized.docx` or `Manuscript_anonymized.pdf`; LaTeX source in `Manuscript_LaTeX_source.zip` |
| Highlights | `Highlights.docx` (editable file, 5 bullets of 15–30 words, as the senior editor asked) |
| Title page with author details | `Title_page.docx` (or `.pdf`; LaTeX: `Title_page.tex`) |
| Supplementary material | `Supplementary_reference_verification.csv` (how every reference was verified) |

## Journal requirements checked

* Abstract of at most 250 words (250, counted on the PDF text).
* 1–7 keywords (7).
* Highlights: 5 bullets of 20–23 words, as the senior editor asked (15–30 words each).
* References in APA style (apacite); every entry verified (see the supplementary table).
* Generative-AI declaration placed directly before the references.
* Data availability statement with the repository link withheld for review.
* No author-identifying text or document metadata in the manuscript files.

Elsevier's own pages could not be opened from the preparation environment; the
abstract and keyword limits were taken from search results quoting the
journal's Guide for Authors. Re-check the Guide for Authors when submitting.

## Before submitting, the authors must confirm

1. Acknowledgements ("None"), funding ("no specific grant") and the competing-interest
   statement on the title page.
2. The cover letter's statements that all authors approve the submission and that
   the manuscript is not under consideration elsewhere.
3. The generative-AI declaration: it states that the authors reviewed and edited
   the content and take full responsibility for it, so every author should read
   the manuscript.
4. The CRediT author contribution statement is not part of the package because
   each author's roles must come from the authors; the journal requests it at
   revision or acceptance.
5. Optional: 26 bibliography entries still end in "et al." and 18 arXiv entries lack
   an arXiv identifier (see `references.bib`).
6. On acceptance, restore the repository link in the data availability statement.

## What the paper does not claim

* No human participants were studied. The user study is a proposed protocol with
  an apparatus and a power analysis; every result about people is from a labelled
  simulation.
* The main evaluation replays recorded AgentDojo trajectories. Live results
  cover one open-weight 8B agent with one run per episode; 59 runs exceeded the
  context window and 14 episodes are excluded from every policy.
