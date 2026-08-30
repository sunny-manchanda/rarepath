# RarePath

RarePath turns a de-identified rare-disease case into a verified trial shortlist and a country-specific access pathway, and reports which facts are missing—without ever assessing eligibility.

## The problem

Rare-disease trial discovery is difficult because records are spread across fragmented registries, disease names and abbreviations vary, structured fields can be incomplete, and long free-text criteria hide the facts a reviewer still needs. A narrow search can miss a relevant trial; a broad search can return unrelated diseases with deceptively similar names.

RarePath makes that discovery process traceable. It keeps the registry record, the rule that produced each result, and the official source behind each access-pathway statement visible to a human reviewer.

## What it does—and does not do

| RarePath does | RarePath does not |
| --- | --- |
| Accept a limited, de-identified case and reject obvious direct identifiers at intake. | Collect names, dates of birth, contact details, hospital names, or record numbers. |
| Retrieve candidate trial records from a saved ClinicalTrials.gov v2 response. | Promise that the saved data is current or complete. |
| Separate confirmed disease aliases, related conditions, and unrelated or lookalike conditions. | Diagnose a disease or replace confirmation by a clinician. |
| Apply five transparent checks to structured fields: recruitment, study type, country, sex, and age. | Interpret a “pass” as eligibility. It means only that those five checks did not rule the record out. |
| Split written inclusion and exclusion criteria and list the kinds of facts they require. | Decide that a patient satisfies any written criterion. |
| Report missing, unclear, or uncategorised facts for human follow-up. | Fill gaps by guessing or inferring patient facts. |
| Quote same-country FDA or Health Canada guidance for the access pathway, with source details and retrieval dates. | Give medical advice, recommend treatment, or guarantee access to a drug or trial. |

**RarePath never states that a patient is eligible. Only a trial site can determine eligibility.**

## Architecture

In plain language, the application moves a case through this sequence:

```text
De-identified intake
  → normaliser
  → ClinicalTrials.gov retrieval
  → three-tier condition gate
  → five structured-field gates
  → criteria segmentation
  → criterion classification and missing-fact matrix
  → country connector
  → human review interrupt
  → approved case brief
```

- **Normaliser:** cleans the disease name and expands a recognised name into a curated set of exact aliases.
- **Retrieval:** builds the equivalent ClinicalTrials.gov v2 query but, by default, reads the saved fixture so a run is repeatable and offline-first.
- **Three-tier condition gate:** labels each record `CONFIRMED`, `RELATED`, or `UNRELATED`. Explicit lookalikes take precedence over accepted aliases.
- **Five deterministic gates:** compare recruitment status, study type, trial-site country, sex, and age using structured fields. Each produces a visible reason and source value. `UNKNOWN` and `OUT_OF_COUNTRY` are review states, not failures of eligibility.
- **Criteria segmentation:** preserves the inclusion/exclusion sections, bullets, continuations, and nesting of the registry's written criteria.
- **Criterion classification:** names the category of fact a criterion asks for, such as age, prior therapy, a lab value, or genetic variant. It does not compare the criterion with the patient.
- **LangGraph with a human interrupt:** LangGraph acts as the workflow traffic controller. A SQLite checkpoint saves progress; a reviewer must approve, reject, or request more information before a final brief can be produced.
- **Country connectors:** separate U.S. FDA and Health Canada connectors enforce a same-country boundary, retrieve only locally saved official guidance, return an exact supporting sentence, and abstain when the answer is not stated.

The interface is a small Streamlit web application. The workflow and its saved review state live in `graph.py`; the individual rules remain in focused modules so they can be inspected and tested separately.

## Deterministic steps versus the single model step

Most of RarePath is deterministic: the same inputs and saved data produce the same result under explicit rules.

| Deterministic (ordinary code and fixed rules) | Single hosted language-model step |
| --- | --- |
| Intake validation and direct-identifier checks | Classify the type of fact requested by one written criterion |
| Disease cleanup and exact alias/lookalike matching | The model sees the criterion text only—not the patient case |
| ClinicalTrials.gov fixture loading and field parsing | Output is restricted to one allowed category in structured JSON |
| Three-tier condition classification | Temperature is zero, the result is cached by a text hash, and one retry is allowed |
| Recruitment, study type, country, sex, and age gates | Missing credentials or an invalid response becomes `UNCLEAR`; the pipeline does not guess |
| Inclusion/exclusion text segmentation and missing-field lookup | The model never assesses eligibility or whether a criterion is met |
| Country filtering, evidence-phrase checking, exact quotation, citations, checkpoints, and routing |  |

The guidance search also uses a local embedding model to rank passages. It is not given patient details and does not write the pathway answer: ordinary code selects an exact source sentence or returns “not stated in the available guidance.”

## Trial retrieval measurements

The search experiments exposed the usual precision/recall trade-off. Here, **precision** means the share of returned records whose submitted condition field genuinely named the target disease or a curated alias.

| ClinicalTrials.gov query approach | Results | Measured precision | Decision |
| --- | ---: | ---: | --- |
| Unquoted condition search | 48 | 55% | Too many unrelated matches |
| Quoted condition search | 37 | 78% | Better candidate-producing query |
| Exact condition-field search | 28 | 100% on the condition field | Rejected because it hid an abbreviation-only `SMA` record |
| Final broad query plus exact alias/lookalike gate | 29 of 29 | 100% in the evaluated set | Kept all 29 known relevant condition records while removing broad-query noise |

The record that exposed the exact-field search's blind spot was `NCT06322654`: it was present only in the broader result set and used the abbreviation `SMA` in its condition field.

### Why MeSH identifiers were checked but not used

MeSH (Medical Subject Headings) identifiers looked like a possible way to avoid spelling differences, but they were not safe as the deciding filter:

- identifier coverage in the evaluated registry records was incomplete, so requiring MeSH would hide valid records; and
- the lookalike disease—spinal and bulbar muscular atrophy—shares the target disease's MeSH identifier as an ancestor, so ancestry alone cannot distinguish it from spinal muscular atrophy.

RarePath therefore uses a broad candidate query followed by an auditable condition-field gate with explicit accepted aliases, related conditions, and rejected lookalikes.

## Data sources

### Clinical trial records

Trial data comes from the [ClinicalTrials.gov API v2](https://clinicaltrials.gov/data-api/api). The application is fixture-first: it uses the raw responses in `data/fixtures/` by default rather than silently making a live request. The included snapshots were retrieved on 26–27 August 2026 UTC, and their request URLs and timestamps are saved alongside them in metadata JSON files.

### Official access guidance

The local guidance corpus contains six official documents, all retrieved on **28 August 2026**:

| Jurisdiction | Official document | Retrieved |
| --- | --- | --- |
| United States | [IND Applications for Clinical Treatment (Expanded Access): Overview](https://www.fda.gov/drugs/investigational-new-drug-ind-application/ind-applications-clinical-treatment-expanded-access-overview) | 2026-08-28 |
| United States | [Expanded Access — Information for Physicians](https://www.fda.gov/news-events/expanded-access/expanded-access-information-physicians) | 2026-08-28 |
| United States | [For Physicians: How to Request Single Patient Expanded Access (Compassionate Use)](https://www.fda.gov/drugs/investigational-new-drug-ind-application/physicians-how-request-single-patient-expanded-access-compassionate-use) | 2026-08-28 |
| Canada | [Health Canada's Special Access Programs](https://www.canada.ca/en/health-canada/services/drugs-health-products/special-access.html) | 2026-08-28 |
| Canada | [Request a drug through the Special Access Program](https://www.canada.ca/en/health-canada/services/drugs-health-products/special-access/drugs.html) | 2026-08-28 |
| Canada | [Special Access Program for drugs: Guidance document for industry and practitioners](https://www.canada.ca/en/health-canada/services/drugs-health-products/special-access/drugs/guidance.html) | 2026-08-28 |

Saved Markdown copies preserve the source, title, URL, authority, jurisdiction, and retrieval date. Country connectors refuse cross-country use and abstain if their own jurisdiction's saved guidance does not explicitly state an answer.

## Guidance retrieval experiment

The six documents were split into a **113-chunk corpus**. Ten fixed questions tested whether the expected official source appeared in the top three results after country filtering:

| Retrieval method | Top-three hits |
| --- | ---: |
| Dense semantic retrieval | 10/10 |
| Sparse keyword retrieval | 9/10 |
| Hybrid dense-plus-sparse retrieval | 10/10 |

Hybrid retrieval added nothing to dense retrieval on this small corpus, so it was not kept as the selected approach. The full question-by-question evidence is in `evals/retrieval_experiment_results.md`; the comparison implementation remains in the repository so the result can be reproduced.

## Run it from a clean clone

You need Git and Python 3.12. The commands below create an isolated Python environment inside the project, install the exact dependency versions in `requirements.txt`, and start the local web interface.

### Windows PowerShell

```powershell
git clone <repository-url>
cd rarepath
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
streamlit run app.py
```

### macOS or Linux

```bash
git clone <repository-url>
cd rarepath
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env
streamlit run app.py
```

Then open the local address printed by Streamlit, normally `http://localhost:8501`.

The repository includes cached criterion classifications, so the saved demonstration can run without a model key. To classify a criterion that is not already cached, put a Fireworks API key in `.env` as `FIREWORKS_API_KEY=...`. Never commit `.env`. Without a key, an uncached classification is safely reported as `UNCLEAR`.

The saved guidance index is included. Rebuild it only after changing the six source documents:

```powershell
python rag/ingest_guidance.py
```

Useful offline checks are plain Python scripts:

```powershell
python scripts/test_normalizer.py
python scripts/test_block2.py
python scripts/test_block3.py
python scripts/test_block4.py
python scripts/test_block5.py
python scripts/test_block6.py
python scripts/test_block7.py
```

## Limitations

- The current trial workflow reads a saved ClinicalTrials.gov fixture, not live registry data, so trial status, sites, and criteria may have changed.
- The curated disease vocabulary currently focuses on spinal muscular atrophy; another rare disease needs its own reviewed aliases and lookalikes.
- Only the United States and Canada have country connectors.
- The five structured gates cover only recruitment status, study type, country, sex, and age. They do not interpret the full protocol or medical record.
- Written criteria may be ambiguous, nested, incomplete, or poorly formatted. `UNCLEAR` and missing facts require human review.
- The guidance retrieval experiment used only ten questions and 113 chunks. Its result should not be generalised to a larger or different corpus without retesting.
- Saved official guidance can become outdated after its recorded retrieval date.
- A “passed” gate result is a screening convenience, not an eligibility decision.

## Disclaimer

RarePath is a research and decision-support prototype. It does not determine clinical-trial eligibility, diagnose disease, recommend treatment, provide medical or legal advice, or guarantee trial enrolment or expanded/special access. Only the trial's authorised site can determine eligibility, and access decisions remain with the responsible clinicians, sponsors or manufacturers, ethics bodies, and regulators. Verify all trial records and official guidance at their original sources before acting.
