# Reusable inventory mappings

## Local workflow

After a successful **Approve & clean** operation, enter a template name in the results screen and choose **Save as template**. On a later upload, choose a saved name and **Apply template**. This action replaces the draft mapping and clears approval and any current results. Check the comparison and alternatives, resolve Product name, and explicitly approve again. Only **Update template** followed by confirmation replaces the selected saved rules. Use **Manage templates** to rename, export, import or delete. Delete requires confirmation.

## Three-week supplier demo

1. Upload [week 1](../demo/week-1.csv). Verify the five suggestions and select Currency as the price companion. Approve and clean. Save as Oak & Linen.
2. Reload, upload [week 2](../demo/week-2.csv), and apply Oak & Linen. The source order changed but the names and type hints still match. Review the restored currency selection and approve the new rows.
3. Upload [week 3](../demo/week-3.csv) and apply the same template. Unit Price and Stock are missing. Selling Price and Discount are new. Record Date now contains pending and a date, changing the hint from date to text. Expand the price alternative and select Selling Price yourself. Reselect Currency, leave Stock out and review Record Date. Mapping Record Date preserves the invalid value in quarantine. Approve again. Only update the saved template if this new layout should replace the previous one.

[Desktop review](images/templates-1440.png) · [Mobile review](images/templates-390.png)

## Architecture and comparison

The CSV reader reports duplicate header groups using the actual disambiguated source names. This avoids guessing from numeric suffixes. The React panel uses pure helpers in `frontend/src/templates.ts`. The existing smart mapping response supplies replacement candidates. No template library or template ID is sent to the API. The process request still contains the approved source choices.

- **Compatible** means the names and types match with no review issues. Reordering alone is safe because matching uses exact names.
- **Needs review** lists additions, removals, type changes, duplicates, unresolved assignments and currency warnings. A missing header can point to a new candidate for the same target. A suggestion does not select the replacement. Duplicated, competing or flagged sources are left for manual selection. Duplicate-header uploads cannot be saved until their headers are fixed.
- **Blocking issue** means Product name is unresolved. The process button stays disabled until the name and review checkbox are supplied. Optional targets may remain blank. The comparison records the situation at application time. Editing a selection does not rewrite that history.

Currency comparison considers the companion header, changed currency-related headers and a bounded check for differing recognized codes or symbols in current examples. Examples may come from different records. The warning cannot prove a row-level conflict. A change from one consistent currency to another under unchanged headers cannot reliably be detected because previous values are never saved. Full validation still runs on approval.

## Template format and privacy

One UTF-8 JSON object per export. Example with one required field only.

```json
{
  "format": 1,
  "schema": "product_inventory",
  "version": 1,
  "id": "2aa9d5bf-345e-41df-8291-9d3f6ab349fc",
  "name": "Shop inventory",
  "created": "2026-04-01T10:00:00.000Z",
  "modified": "2026-04-01T10:00:00.000Z",
  "columns": [{"header":"Product","type":"text"}],
  "mappings": [{"target":"name","source":"Product"}]
}
```

The optional `currency` key belongs only to a price mapping. Columns are the original parsed header order with types text, date, number or empty. The format allows 100 columns, five unique inventory targets, one use per source, names up to 80 characters and headers up to 255. Import validates versions, UUID shape, canonical UTC timestamps, membership, required name, uniqueness and allowed keys. Files over 64 KiB are rejected. Text renders through React. No expressions run. Duplicate library IDs and names are rejected. Delete an existing copy before restoring its exported ID.

The browser stores at most 30 templates under `formadata.inventory.templates.v1` in localStorage on this origin. Other browser profiles and origins do not share this library. Storage may be cleared, blocked or unavailable. Corrupt storage can be cleared explicitly. Names and headers may themselves reveal sensitive information. Use nonsensitive labels. Anyone with access to this browser profile or scripts running on the origin could read them. Removing a template does not remove separately downloaded files. A template is never evidence of identity or permission.

## Interview questions

**Why store headers instead of positions?** Suppliers often rearrange columns. Matching by name preserves the meaning of each assignment.

**Why separate the saved plan from approval?** New rows and column meanings can differ. Each upload requires its own decision.

**Why use localStorage?** Small metadata objects fit the local workflow without creating an anonymous shared database.

**How do you handle renamed fields?** The old source stays unresolved and smart candidates suggest replacements. The user selects the correct one.

**How do you test privacy?** Tests inspect the stored and exported JSON for known sample values and reject unexpected properties on import.
