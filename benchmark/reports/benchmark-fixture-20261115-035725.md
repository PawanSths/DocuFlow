# DocuFlow benchmark: fixture (rules-v1)

Generated 2026-11-15T03:57:25+00:00 on Windows-11-10.0.26200-SP0 (4 logical CPUs). Dataset: 30 synthetic invoices. Prompt invoice-v2.

| Metric | Value |
|---|---|
| Documents processed / failed | 30 / 0 |
| Field exact match | 93.3% (444/476) |
| Date accuracy | 87.0% |
| Numeric accuracy (±0.01) | 100.0% |
| Text field accuracy | 91.3% |
| Line items precision / recall / F1 | 100.0% / 96.3% / 98.1% |
| Schema-valid: first try / after retry / failed | 30 / 0 / 0 |
| Missing-field detection | 100.0% |
| Unsupported-value rate | 0.0% |
| Time per document avg / p95 | 2.849 s / 13.36 s (parse avg 2.656 s, extract avg 0.006 s) |
| Tokens per document (prompt / completion) | 0 / 0 |
| Cost per document | 0 (local) |
| Human correction rate (your real reviews) | no reviews yet |

## Accuracy by group

| Group | Documents | Field accuracy |
|---|---|---|
| digital | 24 | 93.4% |
| layout:classic | 8 | 100.0% |
| layout:compact | 7 | 85.6% |
| layout:european | 7 | 98.2% |
| layout:modern | 8 | 87.7% |
| scanned | 6 | 92.6% |

## Per-field accuracy

| Field | Correct / present | Accuracy |
|---|---|---|
| invoice_number | 30/30 | 100.0% |
| currency | 30/30 | 100.0% |
| purchase_order_number | 13/13 | 100.0% |
| supplier_name | 15/30 | 50.0% |
| supplier_address | 20/30 | 66.7% |
| supplier_tax_id | 19/19 | 100.0% |
| supplier_email | 20/20 | 100.0% |
| supplier_phone | 13/13 | 100.0% |
| buyer_name | 30/30 | 100.0% |
| buyer_address | 30/30 | 100.0% |
| buyer_tax_id | 5/5 | 100.0% |
| payment_terms | 19/19 | 100.0% |
| bank_details | 19/19 | 100.0% |
| invoice_date | 23/30 | 76.7% |
| due_date | 24/24 | 100.0% |
| subtotal | 30/30 | 100.0% |
| discount | 4/4 | 100.0% |
| tax_rate | 28/28 | 100.0% |
| tax_amount | 28/28 | 100.0% |
| other_charges | 6/6 | 100.0% |
| total_amount | 30/30 | 100.0% |
| amount_due | 8/8 | 100.0% |

## Documents

| Id | Layout | Scanned | Status | Field accuracy | Line items | Seconds |
|---|---|---|---|---|---|---|
| inv_001 | classic | no | VALIDATED | 100.0% | 12/12 | 1.047 |
| inv_002 | modern | no | VALIDATED | 87.5% | 2/2 | 0.734 |
| inv_003 | compact | no | VALIDATED | 86.7% | 12/12 | 0.782 |
| inv_004 | european | no | VALIDATED | 100.0% | 7/7 | 0.531 |
| inv_005 | classic | no | VALIDATED | 100.0% | 1/1 | 0.406 |
| inv_006 | modern | no | VALIDATED | 84.6% | 2/2 | 0.453 |
| inv_007 | compact | no | VALIDATED | 85.7% | 10/10 | 0.516 |
| inv_008 | european | no | VALIDATED | 100.0% | 1/1 | 0.438 |
| inv_009 | classic | no | VALIDATED | 100.0% | 8/8 | 0.531 |
| inv_010 | modern | no | VALIDATED | 86.7% | 9/9 | 0.485 |
| inv_011 | compact | no | VALIDATED | 87.5% | 12/12 | 0.562 |
| inv_012 | european | no | VALIDATED | 100.0% | 1/1 | 0.468 |
| inv_013 | classic | no | VALIDATED | 100.0% | 7/7 | 0.485 |
| inv_014 | modern | no | VALIDATED | 86.7% | 10/10 | 0.578 |
| inv_015 | compact | no | VALIDATED | 85.7% | 1/1 | 0.454 |
| inv_016 | european | no | VALIDATED | 100.0% | 1/1 | 0.438 |
| inv_017 | classic | no | VALIDATED | 100.0% | 10/10 | 0.61 |
| inv_018 | modern | no | VALIDATED | 88.2% | 7/7 | 0.547 |
| inv_019 | compact | no | VALIDATED | 85.7% | 10/10 | 0.563 |
| inv_020 | european | no | VALIDATED | 100.0% | 6/6 | 0.484 |
| inv_021 | classic | no | VALIDATED | 100.0% | 5/5 | 0.484 |
| inv_022 | modern | no | VALIDATED | 88.2% | 5/5 | 0.5 |
| inv_023 | compact | no | VALIDATED | 81.2% | 4/4 | 0.437 |
| inv_024 | european | no | VALIDATED | 100.0% | 9/9 | 0.515 |
| scan_01 | classic | yes | VALIDATED | 100.0% | 12/12 | 16.266 |
| scan_02 | modern | yes | VALIDATED | 93.8% | 2/2 | 12.0 |
| scan_03 | compact | yes | VALIDATED | 86.7% | 12/12 | 10.734 |
| scan_04 | european | yes | VALIDATED | 88.2% | 0/7 | 13.36 |
| scan_05 | classic | yes | VALIDATED | 100.0% | 1/1 | 8.125 |
| scan_06 | modern | yes | VALIDATED | 84.6% | 2/2 | 11.938 |

## Method

Field exact match counts fields present in the ground truth; text is compared ignoring case, spaces and punctuation, dates must be the same day, amounts must match within 0.01. A failed extraction counts all its fields as wrong. Missing-field detection counts absent fields left null (successful extractions only). Line items are matched greedily (description similarity >= 80 and equal quantity, unit price and line total). The documents are synthetic, so real invoices may score differently. The fixture rules and these synthetic invoices were written in the same project, so fixture scores are likely optimistic; treat them as a regression check, not as real-world accuracy.
