# Explainable mapping and smart alternatives

## How a decision reaches the screen

The existing suggestion route passes profile metadata to the offline MockMappingProvider. This is a deterministic ranking heuristic. It uses no trained model. The original mapping response gains a candidates array containing up to three real headers, including the selected recommendation when ranked. Each item carries source_column, method, score, explanation, warnings and requires_review. The optional remote adapter retains its consent gate. It discards provider-supplied candidate lists and uses local alternatives. Local unresolved conflicts take precedence. No real remote request was tested.

1. Split camel case and acronym boundaries, lowercase, normalize punctuation, and account for duplicate suffixes. Use inventory phrases and synonyms. Exclude known unrelated contexts such as tax rates and reserved quantities. Numeric examples alone cannot create a match.
2. Start at 80 points for an exact alias, 65 for a complete phrase or token and 45 for a one-edit fallback when direct matches are absent. Typo matching uses single-word aliases of at least five characters and tokens of at least four.
3. Add 5 for a matching type hint. Subtract 10 for an incompatible numeric or date hint. Check up to three examples of 120 characters per column. Add 5 for all fitting, subtract 5 for mixed and 25 for none. Empty samples contribute zero. Cap typos at 50, floor scores at zero and divide by 100 for the API. Ties keep input order. These points rank candidates and have no probability interpretation.
4. Leave competing sources, conflicting roles and fully incompatible samples unselected. Flag typos, missing samples, compatibility warnings and scores under 65. A unique typo can be prefilled for review. A manual selection is still allowed. The native disclosure and buttons support keyboard navigation. Used sources are disabled and editing clears approval and previous results. The processing API still requires explicit approval and enforces unique assignments.
5. Format checks are deliberately shallow. Identifiers may be arbitrary text. A numeric-looking value can still fail the stricter deterministic cleaner. A capped list may omit relevant choices. Unsupported languages, supplier jargon and transposed letters remain difficult.

## Frozen comparison

The nine existing golden files were preserved. Eight separate synthetic supplier cases were authored after implementation and labeled before either engine was measured. They were excluded from tuning. They are a small author-created challenge set, not an independent external benchmark. The cases cover trade shorthand, competing prices, misspellings, misleading identities, mixed types, missing roles, regional vocabulary and context. No new labels were changed after measurement.

Run `python backend/eval/compare_mapping.py` twice with PYTHONPATH pointing first to the backend of a clean d08ce41 checkout and then to the working backend. Both runs use this same script and fixture set. Run `python backend/eval/run_eval.py --provider mock --suite all` separately for full transformed golden outputs.

| Metric | B1 golden | New golden | B1 held out | New held out |
|---|---:|---:|---:|---:|
| Top-1 decision | 45/45 | 45/45 | 24/40 | 35/40 |
| Top-3 recall | 43/43 | 43/43 | 15/29 | 24/29 |
| Wrong automatic suggestions | 0 | 0 | 3 | 0 |
| Ambiguities flagged and left blank | 1/1 | 1/1 | 2/2 | 2/2 |
| Correct abstentions | 2/2 | 2/2 | 9/11 | 11/11 |
| Review rate | 6.7% | 11.1% | 62.5% | 52.5% |
| Decision failures | 0 | 0 | 16 | 5 |
| Median per file, ms | 0.2144 | 0.4722 | 0.2324 | 0.3631 |

Top-1 compares the actual proposed source including labeled blanks. Top-3 counts only targets with a single labeled source. B1 supplied one choice at most. Neither set demonstrates a recall gain specifically from ranks two and three. Wrong automatic suggestions count mismatched suggested statuses. Review includes unmapped and needs_review statuses plus active candidate warnings or flags. This explains the two additional golden review decisions compared with the original status-only evaluator. All choices still require human approval.

The five misses were all abstentions on Goods Detail, Material Ref, Net Each, Free Balance and Snapshot Day. The original engine also missed these. Extra matching work increased median latency by 0.1307 ms on the new set. These are local timings over 100 calls per file on prepared profiles, excluding HTTP, upload, rendering and cleaning. No production performance claim is implied.

## Interview questions

**Why use rules?** They run offline and let a reviewer see the evidence for each choice.

**Why avoid automatic price selection?** Purchase and selling prices can both be valid numbers but answer different business questions.

**Why bound samples?** A few examples provide format clues at predictable cost. Full validation still examines every mapped row.

**How do edits affect approval?** An edit invalidates the current result and any pending response. The user reviews and approves again.

**Why report both accuracy and recall?** Accuracy tests the chosen action, including abstention. Recall checks whether a correct source was available among the offered choices.
