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
