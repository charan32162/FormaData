# Data Quality Assistant

Open the assistant after approving and processing a dataset. Ask one short question at a time. The panel keeps eight turns in component memory, scoped to a processing ID. It sends only the current question to the server, without prior turns. Clear resets history and invalidates delayed replies. Version changes remount the panel.

## Data flow

`POST /api/assistant/{process_id}` accepts an upload UUID, question (1–350 characters), an optional list of up to 100 template header/type pairs and strict boolean `remote` (default false). Example body

```json
{"upload_id":"<current upload UUID>","question":"How many prices were rejected?","remote":false}
```

The server checks the upload/version pair and latest head before and after computation. Unknown, expired and mismatched references return 404. Stale versions return 409. Input validation returns 422. UUIDs are sensitive capabilities in a temporary single-user process. There is no authentication.

`backend/app/api/assistant.py` selects one read-only category from an allowlist. It returns a version, category, mode, short explanation, up to 20 evidence strings and an optional navigation target. Original blanks, duplicate counts and inferred column types come from the uploaded profile. Ranking is recomputed offline and distinguished from approved mappings. Template comparison uses supplied browser headers, so it cannot verify the identity of a saved template. Corrected data is regenerated through the deterministic transform. Issue counts use quarantine entries. Row counts count each affected record once. Currency conflicts are counted on the price side to avoid counting companion entries twice. History compares the original to the current result. Buttons navigate only. No expression evaluation, SQL generation, data modification or approval tool exists.

## Optional provider

Default `AI_PROVIDER=mock` needs no API key. To enable routing, configure `AI_PROVIDER=openai`, `AI_BASE_URL` (trusted OpenAI-compatible API root), `AI_MODEL`, `AI_API_KEY` and optionally `AI_TIMEOUT_SECONDS` in the backend environment. Never expose credentials to Vite. Explicit consent sends the question text and fixed category instructions to `/chat/completions`. Do not paste sensitive content into questions. No sample values, prior messages, column headers, template fields or file bytes are attached by this endpoint. The separate mapping adapter has its own consent and metadata policy.

One request with a maximum ten-second per-operation timeout and 16 KiB response limit is allowed. Pydantic accepts a single enumerated intent. Invalid content, provider errors and conflicts with a recognized local category fall back to local analysis. Model prose never appears in evidence. Header strings and questions render as text. A classifier can still select an irrelevant category. Local keyword matching is English-only, can miss paraphrases and does not interpret arbitrary row-level queries.

## Frozen evaluation

Run `python backend/eval/assistant_eval.py` with `PYTHONPATH=backend`. The separate synthetic fixture includes repeated records and an instruction-like product name. The 54 expected cases were frozen before the first run (Git blob `5f703381b2da2ef67bdf9cd934459c5cf1b75721`). Initially three mapping anchors failed because the evaluator compared a bare header to a labeled fact. It now checks the exact labeled approved source. The fixture labels stayed unchanged.

Results for the local TestClient run were 42/42 supported intents with the expected evidence and version, 38/38 numeric anchors, 6/6 unsupported questions declined, 3/3 invalid session references rejected, 2/2 mocked failures handled and 1/1 mocked routing choice accepted. Zero incorrect checked numerical anchors or extra version writes were observed. Median latency including HTTP simulation was 11.94 ms offline (51 requests including rejected references) and 12.15 ms with a mock (3 requests). These checks verify selected facts and actions, not every possible factual claim. They do not measure live model quality, real network latency or general business accuracy. CI uses mocks only.
