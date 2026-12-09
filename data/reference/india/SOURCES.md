# Sources for the India reference data

Everything was fetched on 2026-12-10 with plain `curl` (no browser headers), one document at a time. Text was pulled out with `pypdf`. Each quoted row was checked by an exact string match against that text.

## nppa_ceiling.json (56 rows)
- **NPPA Order S.O. 1575(E), 25 March 2026** (Gazette of India Extraordinary No. 1510). It covers the revision in ceiling prices of 767 scheduled formulations under NLEM 2022, based on WPI (+0.64956%). The prices apply from 1.4.2026.
  URL: https://nppa.gov.in/storage/uploads/tender/0fd8be342c35d5a46a13b281cadc5e4f.pdf
  Found through: nppa.gov.in → Circulars/Orders (`/en/view_more?id=4`), entry dated 27-Mar-2026.
  GST: the order says the prices are "ceiling prices exclusive of Goods and Services Tax applicable, if any", so every row has `includes_gst: false`.
  The order sets the price for one unit (1 Tablet / 1 Capsule / 1 ML / 1 GM / 1 Vial); this is kept as `unit`. For a pack, the ceiling is the unit price × the unit count + GST (DPCO para 11).
- Checked for later changes: the 2026 Circulars/Orders list up to 08-Dec-2026. The review-order revisions dated 27 May 2026 (S.O. 2681(E), benzathine benzylpenicillin), June 2026 (BCG/MR vaccines, anti-tetanus Ig, carboplatin/cisplatin), July 2026 (anti-rabies Ig) and Nov 2026 (oxaliplatin), plus the IV-fluid orders, touch none of the 56 rows.
- Also opened: S.O. 1581(E), 25.03.2026, the NLEM 2015 WPI list (https://nppa.gov.in/storage/uploads/tender/0d883ca9b600c8a13cec452376176fc4.pdf). None of the target oral medicines are in it.

## gst_rates.json (3 rows)
- **GST Council FAQs on the 56th meeting** (PIB, 03 Sep 2025), hosted on gstcouncil.gov.in: https://www.gstcouncil.gov.in/sites/default/files/2025-09/faq.pdf. Q1: the rate changes take effect from 22 September 2025. Q22: "All drugs/ medicines have been prescribed a concessional rate of GST of 5%, except those specified at nil rate."
- **Recommendations of the 56th GST Council** (PIB, 03 Sep 2025), hosted on gstcouncil.gov.in: https://gstcouncil.gov.in/sites/default/files/2025-09/press_release_press_information_bureau.pdf. It gives the 12% to 5% move for medicines and the nil list (33 drugs from 12%, 3 drugs from 5%; the names are in Annexure-I, S.No. 109 and 110). It also gives the 12% to 5% move for wadding, gauze and bandages.
- **Earlier rate:** before 22 Sep 2025, medicines under HSN 3004 were taxed at 12%, the 33 lifesaving drugs at 12% and the 3 drugs at 5% (all per the press release above).
- **Checked for later changes:** the 57th GST Council press release (08 Oct 2026, https://www.gstcouncil.gov.in/sites/default/files/2026-10/press_release.pdf) covers process reforms. It does not mention medicines or drugs.
- `rate` is a fraction (0.05 = 5%), and `rate_percent` gives the same value as a percent.

## jan_aushadhi.json (0 rows): gap
- janaushadhi.gov.in, including `/product-portfolio/product-mrp-list`, is a JavaScript-only single-page app. Neither curl nor WebFetch returns any product data from it.
- The PIB annexure "list of 2110 generic medicines under PMBJP till 31.12.2025" (https://static.pib.gov.in/WriteReadData/specificdocs/documents/2026/feb/doc202626781701.pdf) has drug code, name and unit size, but **no MRP**.
- The only MRP lists found were on pmbi.co.in (old 2015 to 2017 files, not on the allowlist) and on third-party sites. Those were not used.
- **Ways to close the gap** (need the controller's approval): render the official MRP-list page in a real browser (Playwright), or get the official PMBI price-list PDF.

## Rules for using this data (also in README.md)
- **No row means no ceiling.** A medicine missing from nppa_ceiling.json has no NPPA ceiling price. Never report it as overcharged.
- **Compare per unit.** Compare the billed unit price with `ceiling_per_unit`. Ceilings exclude GST, so allow `ceiling_per_unit × qty` plus the GST actually applicable on the bill date.
- **Match the bill date.** Judge a line only when the bill date falls inside the row's `effective_from`/`effective_to` range. If no row covers the date, the line is CANNOT_VERIFY.
- **GST matching.** Use the longest `hsn_prefix` match. Apply the nil-rated row (`hsn_prefix: null`, `match: drug_name`) only by the drug names it lists.
- **Historical 12% row.** The HSN 3004 row at 12% (`effective_to` 2025-09-21) quotes the 56th GST Council press release word for word: "Reduction of GST on all other drugs and medicines from 12% to 5%." That source does not state a start date for the 12% rate, so `effective_from` is null.

## Gaps (left out on purpose)
- No NPPA ceiling price exists in the 2026 lists for: losartan, pantoprazole tablet 40 mg (only pantoprazole 40 mg **injection** is scheduled), ranitidine, famotidine, levocetirizine. These drugs are not scheduled (not in NLEM 2022), so their MRP is governed by the 10%-a-year rise limit (DPCO para 20), not by a ceiling.
- GST notification 9/2025-Central Tax (Rate), dated 17.09.2025, could not be opened:
  - taxinformation.cbic.gov.in is JavaScript-only.
  - The gstcouncil.gov.in CGST-rate list stops at 08/2025.
  - The GST rows therefore cite the GST Council's own FAQ and press release, not the notification.
