# FormaData demo guide

FormaData starts with the offline mock mapping provider, so this demo requires no API key and makes no LLM request.

## Try it locally

1. Start the backend and Vite frontend using the Windows commands in the README.
2. Select **Data workspace** and download **sample supplier CSV**, or use `demo/product_inventory_messy.csv`.
3. Upload the downloaded CSV. It contains five rows and supplier-style headers, currencies, missing stock, an ambiguous date, and invalid values.
4. Review the profile and proposed Product Inventory mappings. Manually change any source selection you want to test.
5. Approve and clean. Inspect accepted and quarantined row counts, the original and cleaned previews, issue explanations, and preserved source values.
6. Download the cleaned CSV, validation report JSON, and quarantine CSV or JSON.

The downloadable example is input data only. It does not preload fabricated results or processing history. The overview illustrations are labeled as illustrative; live metrics remain empty until a real upload is processed.

## Expected behavior

- The mock provider maps product name, price, stock, and date from matching headers; it may leave SKU unmapped.
- The date `03/02/2024` is intentionally ambiguous and is quarantined rather than interpreted as month-first or day-first.
- Missing stock, malformed price/date values, and negative stock remain represented in the output rows, with rejected cells blank and original values in the quarantine report.
- `Vendor Notes` is an irrelevant column and remains visible only in the source preview; it is not mapped to the target schema.
- The cleaned export retains all five parsed data rows. Do not treat a quarantined row as valid without reviewing the reasons and original values.

## Golden evaluation

Six synthetic fixtures under `backend/eval/golden/` test different headers and representations. Run `python backend/eval/run_eval.py` for deterministic offline mock results. This is a small smoke evaluation, not a real-provider accuracy claim or a browser E2E test. To run the separate remote evaluation requires explicit `--provider real` and a configured provider key.
