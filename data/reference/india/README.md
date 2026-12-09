# Official reference data (OWNER: B writes, C reads)

One JSON file per source, a list of records. **Real figures only, copied from the official document, with its URL and date.** Never invent a price.

`nppa_ceiling.json`:
```json
[{"key": "paracetamol|650mg|tablet", "generic": "paracetamol", "strength": "650mg", "form": "tablet",
  "ceiling_per_unit": 0.0, "includes_gst": false, "source_url": "https://nppa.gov.in/...",
  "as_of": "YYYY-MM-DD", "quote": "exact line from the notification"}]
```
`jan_aushadhi.json`: `[{"key": "...", "name": "...", "unit_price": 0.0, "source_url": "...", "as_of": "..."}]`
`gst_rates.json`: `[{"category": "...", "hsn_prefix": "3004", "rate": 0.0, "source_url": "...", "as_of": "..."}]`

The key format is `generic|strength|form`, lowercase. C's matcher maps bill lines to these keys.

## Rules for C when judging a bill

1. **A medicine missing from `nppa_ceiling.json` has no ceiling price.** Never report it as overcharged. Only scheduled formulations have a ceiling; others (e.g. losartan, pantoprazole tablet, famotidine, levocetirizine) are limited only by the MRP printed on the pack.
2. **Compare per unit.** `ceiling_per_unit` is for one `unit` (1 tablet, capsule, ml, gm or vial). Compare the billed **unit** price, not the strip or line total, with `ceiling_per_unit`. Ceilings **exclude GST** (`includes_gst: false`). The most a line may cost is `ceiling_per_unit × qty × (1 + applicable GST rate)`, using the GST actually applicable on the bill date. GST may be added only if it is actually charged.
3. **Check the bill date.** Use a GST or ceiling row only if the bill is dated on or after the row's `effective_from`, and on or before `effective_to` when that is set. If no row covers the bill date, return `CANNOT_VERIFY` and do not judge the line. The NPPA rows apply from 2026-04-01, so an earlier bill is `CANNOT_VERIFY` for its ceiling.
4. **Matching GST rows.**
   - Rows with `"match": "hsn_prefix"`: pick the row with the **longest** `hsn_prefix` that is a prefix of the item's HSN code and whose date range covers the bill date.
   - Rows with `"match": "drug_name"` (the nil-rated lifesaving list, `hsn_prefix: null`): apply only when the bill line's generic name matches a name in `drugs_12_to_nil` or `drugs_5_to_nil`. Never apply them by HSN.
   - `rate` is a fraction (0.05 = 5%).
