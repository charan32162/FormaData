# Local API 0.2.0 · Phase A

Use the same local endpoints. Migrate the UI and API together. Existing CSV inputs and the five mapping targets remain supported. This change breaks older processing requests, numeric preview consumers and parsers assuming exactly five output columns.

## Upload and suggest

`POST /api/uploads` accepts multipart field `file`. The response adds `skipped_blank_records` and `remote_available`. Empty physical records outside quotes are skipped and counted. Whitespace-only fields and explicitly empty quoted fields are processed. Quarantine row numbers count parsed records from one, excluding header and skipped empty records. Headers must fit 255 characters after disambiguation. Type hints use the first 256 nonblank values at most. Missing counts and validation cover every row.

`POST /api/mappings/suggest` accepts `{"upload_id":"…"}`. Local matching is the default even with the remote adapter configured. A separate request with `"allow_remote":true` opts in to a configured provider. The additive candidates array and current heuristic scores are described in [smart mapping](smart-mapping.md). Competing candidates are left blank and marked `needs_review`. Select one or explicitly leave optional fields out. Server-side provider validation rejects a recognized identifier as an automatic name proposal. A manual choice still requires an explicit approval.

## Process

`POST /api/process` accepts a list of one to five applied mappings. Omit unselected targets. Only a literal JSON boolean true approves a mapping. A currency source can accompany a price in the same approval.

```json
{
  "upload_id": "replace-with-upload-id",
  "mappings": [
    {"target_field": "name", "source_column": "Product", "approved": true},
    {"target_field": "price", "source_column": "Price", "currency_column": "Currency", "approved": true},
    {"target_field": "stock", "source_column": "Qty", "approved": true}
  ]
}
```

Unknown fields or sources, reused targets or sources (including currency), a missing name mapping, unapproved items, missing approval, null or blank mapped sources and extra mapping properties produce 422. An expired or evicted upload produces 404. A true flag is an explicit client assertion. Identity and durable approval records are outside Phase A.

- **Dates** accept complete four-digit-year numeric dates using consistent dot, hyphen or slash separators, compact YYYYMMDD, and English month names such as 14 March 2024 or March 14, 2024. A valid time suffix using T or a space is allowed. The calendar date as written is retained without time-zone conversion. Ambiguous year-last dates, relative phrases, times alone, partial dates and two-digit years are quarantined.
- **Amounts** retain Decimal precision. Signed and spaced common formats are supported. A single separator followed by three digits remains ambiguous. Fractional precision is preserved without rounding. Stock must be an integer in 0 through 9,223,372,036,854,775,807. Currency signs in stock, overflow, negatives and fractional quantities are quarantined.
- **Currency** is a sixth derived output field listed separately in `GET /api/schema`. Mapping coverage still uses five targets. Evidence can come from the price header, a price cell, or a separately approved companion column. The UI offers companion headers containing the token Currency or CCY, including camel-case names such as priceCurrency. The API can use any existing unique source. Recognized codes are USD, EUR, INR, GBP, CAD, AUD, NZD, SGD, HKD, JPY, CNY and CHF. € and ₹ map to EUR and INR. $ and £ remain literal symbols unless compatible explicit evidence disambiguates them. A conflicting amount is blank with `CURRENCY_CONFLICT`. When a price is rejected, a nonblank approved companion is also preserved in quarantine with the associated reason. Unsupported free-form money formats may be rejected. There is no exchange-rate conversion.
- **Warnings** are in `currency_warnings` and validation `summary.currency_warnings`. AMBIGUOUS_CURRENCY marks unresolved symbols. MIXED_CURRENCY indicates multiple distinct markers. MISSING_CURRENCY indicates priced rows with and without evidence. EXCLUDED_CURRENCY_COLUMN indicates a recognizable companion header was left out. Uniformly unmarked values keep currency blank. Warnings require attention but do not count as rejected values. Do not aggregate unresolved units.
- **Previews** use strings or null. Parse numeric strings with a decimal or arbitrary precision integer implementation if arithmetic is necessary. Numeric coercion in JavaScript or spreadsheet software can lose precision. `quality_score` keeps its existing API key and formula. The UI labels it mapped completeness. It is independent of coverage and row acceptance.

## Results and retention

The four `GET /api/exports/{process_id}/` suffixes remain `cleaned.csv`, `validation.json`, `quarantine.csv` and `quarantine.json`. The CSV header is `name,sku,price,stock,date,currency`. Rejected target cells are blank. Import precise columns as text in spreadsheet programs. The validation report contains all issues and quarantine details. JSON preserves raw rejected values. Both CSV variants escape formula-leading text. Inline previews cover eight rows and up to 200 issues and rejected values.

An edited mapping immediately clears the current result and approval. The disabled results step prevents navigating back to a superseded export. A previously copied process URL still addresses an immutable old result until session expiry or eviction. No server-side revocation or durable user identity is implied.
