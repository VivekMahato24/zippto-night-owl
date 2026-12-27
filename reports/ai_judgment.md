# AI judgment — transparent record of assisted work

**What AI did:** drafted the Python/SQLite pipeline, proposed the unit economics allocation and user-level A/B tests, implemented the dashboard, generated the report, and ran reproducibility checks. Calculations come from the uploaded CSVs, not from language-model estimates.

**How it was checked:** duplicate IDs were inspected field by field after timezone/city normalization; dimensions were checked for unique keys and complete joins; negative refunds were reconciled with original delivered orders; all 896 scheduled store-nights were explicitly generated; store cost and margin totals were independently reconciled; all 12 SQLite queries were re-executed and matched to stored answers; treatment fee compliance was checked. See outputs/validation.txt and validate.py.

**A place AI was wrong:** the initial project planning suggested simply removing duplicates and treating the rest as cleaned data. Exact row deduplication alone removes only 1,133 rows, leaving 2,569 copies distinguished by timezone/source or city alias. Inspection of normalized duplicate pairs proved their business values match. The final pipeline corrects this, removing 3,702 duplicate rows. Also, an earlier assistant plan referred to a deadline and scoring split; those should be verified from the competition portal, not treated as analytical facts.

**What remains human judgment:** review the challenge data policy before making the pseudonymous dataset public; verify account-specific submission links; interpret the repeat rate as descriptive rather than proof of causality; do not generalize this eight-week experiment to long-term retention.

**Credit:** AI assisted substantially with analysis and packaging; the participant should independently review and be able to explain every metric before submission.
