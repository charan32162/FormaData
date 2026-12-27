# Four-row inventory demo

Start the local UI and API in mock mode using the [README](../README.md). Use synthetic files only.

1. Choose **New data job**, then download the sample from the upload area. The same file is [in the demo directory](../demo/product_inventory_messy.csv). It has a header and four data rows.
2. Upload it. Open **Upload & profile** to inspect examples. The pre-validation status is **Unchecked**. Return to **Review mapping**. Item Description supplies name, MRP supplies price, Available Qty supplies stock and Created On supplies date. Leave SKU unmapped. Vendor Notes is excluded.
3. Confirm all choices with the checkbox and choose **Approve & clean**. Both previews should show one Valid and three Review labels. The five rejections belong to three rows.

| Parsed row | Expected result |
|---|---|
| 1 · Desk Lamp | Accepted. Exact price 1200.00, currency marker $, stock 8, date 2024-01-03. |
| 2 · Side Table | Price 840, currency INR, stock 12. Quarantine 03/02/2024 as ambiguous. |
| 3 · Wall Clock | Price 1050.5 with no currency. Missing stock is quarantined. |
| 4 · Reading Chair | Three rejected values. The amount is unsupported, stock is negative and the date is invalid. |

There are four mapped targets out of five and eleven populated cells out of sixteen. The displayed 80% coverage and 69% mapped completeness describe different properties. The derived currency column is outside both denominators. Inspect mixed, ambiguous and missing currency warnings. A valid row can still require a business decision about units.

Download the cleaned CSV (four parsed records), validation JSON and both quarantine formats (five entries each). Check the rejected originals in JSON. A CSV reader may auto-convert precise numbers, so import numeric columns as text for exact inspection.

**Edit exercise.** Return to mapping, unmap MRP and verify the results step is disabled. Confirm the new selection and reprocess. The revised run has four rejected values. Review the newly excluded source column. The old approval cannot be reused.

**Challenge exercise.** Upload [challenge 01](../backend/eval/golden/challenge_01.csv). Product Code should supply SKU and Name should supply the product name. Unit Price and List Price compete, so select one manually. In [challenge 02](../backend/eval/golden/challenge_02.csv), check how exact integers above the JavaScript safe range, mixed units and a clock-dependent date are handled. No provider credentials are needed.

## Supplier demonstration in five minutes

1. Open **New data job** and select [supplier.xlsx](../demo/supplier.xlsx). Switch from Instructions to Inventory and import. Open Upload & profile for types and missing counts. The [flat JSON sample](../demo/supplier.json) contains equivalent data.
2. Review all five mappings and approve. Inspect the nine rejected cells and four affected rows. Ask the assistant “What should I fix first?” and open repairs.
3. In row 2 review 4O.50 → 40.50. For this synthetic exercise assume supplier confirmation of Desk lamp, stock 7 and 2026-04-03. Enter them manually. Preview the batch and confirm. One additional row qualifies. Ask “Compare versions”.
4. Download the current result as CSV, XLSX or JSON. Export the correction report. Restore version 1 under version history and verify that all nine issues return.
5. Use the [week-by-week guide](templates.md) to save a week 1 template, review reordering in week 2 and choose between changed headers in week 3. A saved template never supplies approval. The [gallery](gallery.md) shows the interface in both themes.
