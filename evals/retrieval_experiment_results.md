# Guidance retrieval experiment

A hit means the expected source file appeared in the top three. All ranking happened after jurisdiction filtering.

| Query | Query type | Dense hit | Sparse hit | Hybrid hit |
| --- | --- | --- | --- | --- |
| Form FDA 3926 | literal identifier | yes | yes | yes |
| EA eRequest | literal identifier | yes | yes | yes |
| C.08.010(1)(a) | literal identifier | yes | yes | yes |
| Letter of Authorization | literal identifier | yes | yes | yes |
| 21 CFR 312 | literal identifier | yes | yes | yes |
| who can ask for an unapproved medicine for a single patient | semantic paraphrase | yes | yes | yes |
| can the company refuse to supply the drug | semantic paraphrase | yes | yes | yes |
| does an ethics committee have to approve this | semantic paraphrase | yes | no | yes |
| how do I submit a request in an emergency | semantic paraphrase | yes | yes | yes |
| what does the regulator actually authorise | semantic paraphrase | yes | yes | yes |

## Top-three results

### Form FDA 3926

- Query type: literal identifier
- Jurisdiction: United States
- Expected source: `us_fda_single_patient_expanded_access_request.md`
- Dense: `us_fda_expanded_access_information_for_physicians.md#12, us_fda_single_patient_expanded_access_request.md#2, us_fda_expanded_access_information_for_physicians.md#13`
- Sparse: `us_fda_single_patient_expanded_access_request.md#2, us_fda_expanded_access_information_for_physicians.md#12, us_fda_expanded_access_ind_overview.md#2`
- Hybrid: `us_fda_expanded_access_information_for_physicians.md#12, us_fda_single_patient_expanded_access_request.md#2, us_fda_expanded_access_information_for_physicians.md#13`

### EA eRequest

- Query type: literal identifier
- Jurisdiction: United States
- Expected source: `us_fda_expanded_access_information_for_physicians.md`
- Dense: `us_fda_expanded_access_information_for_physicians.md#15, us_fda_expanded_access_information_for_physicians.md#12, us_fda_single_patient_expanded_access_request.md#1`
- Sparse: `us_fda_expanded_access_information_for_physicians.md#15, us_fda_expanded_access_information_for_physicians.md#12, us_fda_expanded_access_ind_overview.md#0`
- Hybrid: `us_fda_expanded_access_information_for_physicians.md#15, us_fda_expanded_access_information_for_physicians.md#12, us_fda_expanded_access_ind_overview.md#2`

### C.08.010(1)(a)

- Query type: literal identifier
- Jurisdiction: Canada
- Expected source: `canada_special_access_program_guidance.md`
- Dense: `canada_special_access_program_guidance.md#13, canada_special_access_program_guidance.md#12, canada_special_access_program_guidance.md#1`
- Sparse: `canada_special_access_program_guidance.md#12, canada_special_access_program_guidance.md#13, canada_special_access_program_guidance.md#25`
- Hybrid: `canada_special_access_program_guidance.md#12, canada_special_access_program_guidance.md#13, canada_special_access_program_guidance.md#15`

### Letter of Authorization

- Query type: literal identifier
- Jurisdiction: Canada
- Expected source: `canada_special_access_program_guidance.md`
- Dense: `canada_special_access_program_guidance.md#47, canada_special_access_program_guidance.md#26, canada_special_access_program_guidance.md#55`
- Sparse: `canada_special_access_program_guidance.md#26, canada_special_access_program_guidance.md#25, canada_special_access_program_guidance.md#55`
- Hybrid: `canada_special_access_program_guidance.md#26, canada_special_access_program_guidance.md#47, canada_special_access_program_guidance.md#55`

### 21 CFR 312

- Query type: literal identifier
- Jurisdiction: United States
- Expected source: `us_fda_expanded_access_information_for_physicians.md`
- Dense: `us_fda_expanded_access_information_for_physicians.md#9, us_fda_expanded_access_information_for_physicians.md#7, us_fda_single_patient_expanded_access_request.md#2`
- Sparse: `us_fda_expanded_access_information_for_physicians.md#9, us_fda_expanded_access_information_for_physicians.md#7, us_fda_expanded_access_information_for_physicians.md#6`
- Hybrid: `us_fda_expanded_access_information_for_physicians.md#9, us_fda_expanded_access_information_for_physicians.md#7, us_fda_expanded_access_information_for_physicians.md#6`

### who can ask for an unapproved medicine for a single patient

- Query type: semantic paraphrase
- Jurisdiction: Canada
- Expected source: `canada_request_drug_special_access_program.md`
- Dense: `canada_special_access_program_guidance.md#33, canada_special_access_program_guidance.md#55, canada_request_drug_special_access_program.md#1`
- Sparse: `canada_special_access_program_guidance.md#16, canada_request_drug_special_access_program.md#1, canada_special_access_program_guidance.md#38`
- Hybrid: `canada_request_drug_special_access_program.md#1, canada_special_access_program_guidance.md#33, canada_special_access_program_guidance.md#36`

### can the company refuse to supply the drug

- Query type: semantic paraphrase
- Jurisdiction: Canada
- Expected source: `canada_special_access_program_guidance.md`
- Dense: `canada_special_access_program_guidance.md#53, canada_request_drug_special_access_program.md#8, canada_special_access_program_guidance.md#28`
- Sparse: `canada_special_access_program_guidance.md#57, canada_special_access_program_guidance.md#58, canada_special_access_program_guidance.md#39`
- Hybrid: `canada_special_access_program_guidance.md#53, canada_special_access_program_guidance.md#32, canada_request_drug_special_access_program.md#8`

### does an ethics committee have to approve this

- Query type: semantic paraphrase
- Jurisdiction: United States
- Expected source: `us_fda_single_patient_expanded_access_request.md`
- Dense: `us_fda_expanded_access_information_for_physicians.md#13, us_fda_single_patient_expanded_access_request.md#3, us_fda_single_patient_expanded_access_request.md#0`
- Sparse: `us_fda_expanded_access_information_for_physicians.md#1, us_fda_expanded_access_information_for_physicians.md#6, us_fda_expanded_access_information_for_physicians.md#15`
- Hybrid: `us_fda_expanded_access_information_for_physicians.md#6, us_fda_single_patient_expanded_access_request.md#3, us_fda_single_patient_expanded_access_request.md#2`

### how do I submit a request in an emergency

- Query type: semantic paraphrase
- Jurisdiction: United States
- Expected source: `us_fda_single_patient_expanded_access_request.md`
- Dense: `us_fda_single_patient_expanded_access_request.md#1, us_fda_single_patient_expanded_access_request.md#2, us_fda_expanded_access_information_for_physicians.md#12`
- Sparse: `us_fda_expanded_access_information_for_physicians.md#8, us_fda_single_patient_expanded_access_request.md#1, us_fda_expanded_access_information_for_physicians.md#0`
- Hybrid: `us_fda_single_patient_expanded_access_request.md#1, us_fda_expanded_access_information_for_physicians.md#8, us_fda_expanded_access_information_for_physicians.md#12`

### what does the regulator actually authorise

- Query type: semantic paraphrase
- Jurisdiction: Canada
- Expected source: `canada_special_access_program_guidance.md`
- Dense: `canada_special_access_program_guidance.md#55, canada_special_access_program_guidance.md#47, canada_special_access_program_guidance.md#42`
- Sparse: `canada_special_access_program_guidance.md#51, canada_special_access_program_guidance.md#28, canada_health_canada_special_access_programs.md#6`
- Hybrid: `canada_special_access_program_guidance.md#55, canada_special_access_program_guidance.md#56, canada_special_access_program_guidance.md#53`
