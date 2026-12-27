# Final development log

Baseline main 3cb4d7d verified clean against origin. The clean checkout and CI run [52085593905](https://github.com/charan32162/FormaData/actions/runs/52085593905) established 213 cases, 45/45 golden mappings, 120/120 cells and 35/40 held-out decisions.

## Multi-format integration

Branch feature/formadata-multiformat. Keep CSV compatibility and build one shared profile registration step. Workbook inspection is stateless. Require explicit sheet selection. Reject unsupported structures. Next verify adapters, then assistant, interface, engineering checks, documentation and clean release verification.

### Format verification

Adapters, exports, workbook selector, Docker inputs, demo files, benchmark and regression coverage completed. See [formats](formats.md). Local verification passed 172 backend, 30 database, 4 draft and 22 Playwright cases (228 total). TypeScript, build and nine golden datasets passed. Held-out decisions remain 35/40. The initial 30-second workbook guard interrupted the 100k trial. Repeating with a bounded 90-second deadline. Next verify Actions and merge.

PR #8 caef7b1 merged as 4e669cc after runs 52090059301, 52090052463 and main 52090287997 passed. Final 100k XLSX parsing median 33.49 s. Assistant branch started. Frozen evaluation cases Git blob 5f703381b2da2ef67bdf9cd934459c5cf1b75721.

## Assistant verification

Read-only assistant router, React panel, docs/ai-assistant.md, tests and frozen CI evaluation added. Distinct component keys fixed stale history after repair. Local suite now 231 (174 backend, 30 database, 4 draft, 23 Playwright). All 54 assistant cases passed including 38 numerical anchors and 3 mocked provider scenarios. Initial label mismatch corrected in evaluator with unchanged fixture. No live provider calls. Next integrate, then work on presentation.

PR #9 initial push passed. Run 52091217995 timed out during Ubuntu index retrieval before Playwright started. Bound installation attempts and retry up to three times with a hard failure if none succeeds. Browser tests remain mandatory.

## Workspace design

Assistant PR #9 merged as 450a26c after 90fc46f. Runs 52093165684, 52093159739 and 52093374560 all passed. The premium UI branch adds the current-session overview, visual tokens, navigation, theme controls and responsive browser scenarios. First screenshot review identified low contrast in dark mapping, metrics and preview labels. Adjusted the theme and keyboard navigation.

Workspace review passed at 320, 390, 768, 1024, 1440 and 1920 CSS pixels. Reviewed both themes, fixed dark mapping labels and adjusted dense tables. Full Playwright suite 25 including 5 template logic cases plus 4 draft tests. Repeated the two layout scenarios after polish. Expected cumulative suite 233. Next integration review, CI, portfolio and clean checkout.

## Integrated verification

PR #10 966fb07 merged as 86590f7. Workflows 52144285029, 52144277865 and 52144590976 passed. Review found a missing expiry reset in the parent workspace, ambiguous duplicate Excel coordinates and scientific notation in small Excel values. Added checks and regressions. Added CI completeness checks for pytest and both Playwright configurations. Version history had no tags, FastAPI was 0.2.0 and npm 0.1.0. Synchronized both to 0.3.0 for the proposed portfolio release.

CI quality review and local regression passed 235 tests (175 backend, 30 PostgreSQL, 4 draft, 26 Playwright) plus all 54 evaluation cases. Backend requirements are pinned from requirements.in, matching the tested interpreter environment. Held-out regression floor enforces the unchanged 35/40 and 24/29 baseline with no incorrect automatic choices. Reported five unresolved terms remain. Three-run repair and adapter benchmarks are being repeated on this checkout.

## Portfolio documentation

PR #11 417b20b merged as 06a51fa after runs 52145350169, 52145342085 and main 52145586822 passed. Updated README, gallery, verification, API and setup references. Integrated 100k XLSX median 39.86 seconds for parsing, 26.49 seconds for serialization. See [verification](verification.md) for all trials and prior comparisons. Remaining gates are documentation CI, fresh install, Docker smoke checks, remote image verification and the portfolio release. The release notes and Actions history are the final post-merge record.

All repository-relative links checked locally. The gallery contains 44 new browser captures including 11 views in both themes and two viewport sizes. Earlier screenshots remain available for historical documentation.
