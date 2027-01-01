# Clause dataset

| Data | Clauses | Use |
| --- | ---: | --- |
| Synthetic training | 321 | Fit the topic models |
| Synthetic validation | 87 | Set abstention and select the serving model |
| Original synthetic test | 60 | Evaluate once configuration is fixed |
| Frozen public-source challenge | 12 | Compare with Phase 5 |
| Public-source generalisation | 74 | Measure transfer to different wording |

The Phase 5B additions are 181 synthetic training clauses and 39 separately written synthetic validation clauses, each in a separate extension file. They cover Indian internships and hiring terms such as CTC, LPA, stipends, variable compensation, reimbursements, service bonds, training agreements and conditional payment. They also include neutral policy references, denied payments, overlapping subjects, and wording with no clear topic. All training and validation text is fictional and contains no real personal information.

The 12-row challenge is unchanged. The loader verifies its SHA-256 hash `5f0feb47546a989c165ef3591747a5ea8d0462065231a7f160ffdc35666b4e44`. The new holdout contains 74 annotated paraphrases across 14 topics. They are based on 28 publicly accessible government and regulator sources, including published Indian internship and recruitment terms, overseas employment guidance and examples of misleading recruitment. Every row records the source URL. The paraphrases and their annotations were prepared for this evaluation. They have not been independently double-annotated. These are clause-level tests, and the cross-jurisdiction wording and topic mix do not represent a sample of actual applicant documents. Both public-source sets are held out from fitting, threshold tuning and model selection.

Files use pipe-separated columns. Commas separate topic labels and semicolons separate expected concern categories. The models train on topic labels. Concern annotations identify provisions a reader may want to query, including repayment terms that can also occur in ordinary employment agreements. They do not establish fraud or a clause's legality. For example, a waived fee is a fee exemption and a neutral payroll-data request can be a personal-information topic. Both can be classified without creating a concern. An empty topic list is a valid abstention target.

The cross-split check normalises digits and punctuation and rejects wording at or above 0.83 similarity. The highest measured similarity across the five splits is 0.7136. The check detects closely repeated wording. Paraphrases and concepts can still overlap. Separate rows drawn from the same public source may be correlated.

## Contextual concerns

The topic files above were preserved. The Phase 5C concern scorer uses only `synthetic/concern_development.psv`. It has 103 training passages (56 positive) and 34 validation passages (14 positive). The examples are fictional and include candidate obligations, employer-paid expenses, negated fees, ordinary payroll and portal activity, optional equipment, compensation terms, and notice and repayment language. A blank category records a negative example. The model learns a binary review signal. The runtime context gate assigns categories.

The original topic holdouts and synthetic test are concern regression sets. `independent/concern_holdout.psv` was prepared as an initial concern holdout. Its first results are recorded, and it became a regression set when its errors influenced the rule revision. The final concern holdout is `independent/concern_final_holdout.psv`. Both files carry source URLs and fixed SHA-256 hashes in the evaluation script. Public examples are annotated paraphrases and short applicant-facing adaptations of published material. They include repayment agreements, internship terms, and recruitment warnings or policies. Categories indicate a provision worth asking about. A public employer can have a real application fee, conditional stipend, or repayment agreement without any allegation of fraud.

Annotations were prepared for this project and did not undergo blinded second review. Multiple examples from one source can be correlated. Many are policy, contract, or advisory excerpts, and the datasets are small, English-language, and not representative of a production stream. Coverage for contradictions and some other categories relies on targeted tests in addition to scored examples. The concern evaluator checks wording overlap across its development, regression, and held-out splits and verifies every returned evidence span against the original text.

## Financial obligations

`synthetic/financial_obligation_development.psv` contains 40 invented cases for iteration, including benign reimbursements, exemptions, taxes, no-service scenarios, and multi-label repayment and minimum-service clauses. Phase 5D uses these examples for rule development and does not fit a new model.

`independent/financial_obligation_holdout.psv` is the first public-source evaluation. It was promoted to regression coverage after its false positives informed a revision. The original score is preserved in the report. `independent/financial_obligation_final_holdout.psv` contains separate annotated paraphrases from publicly available agreements, recruitment material and guidance. The final set was scored after rule development ended. Source URLs and file hashes are recorded. Neither holdout contains private offer letters or personal identifiers.

The scoring unit is an example and a financial-penalty or employment-bond category. A clause can receive both categories. These labels mean that a financial or service term is worth checking. An exemption, employer-paid benefit, ordinary payroll adjustment, and unrelated use of “service” are negative examples. Manual review suggestions from the topic classifier are outside the concern scores. The evaluations count structured field presence and verify exact offsets. Field extraction gets targeted tests rather than a field-accuracy claim on the unannotated public text.
