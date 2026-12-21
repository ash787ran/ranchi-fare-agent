# YYZ -> India Split-Hub Fare Agent Contract

## Architecture Order
1. **Inputs & Green/Amber/Red Month Window**: Collect dates or target month + duration, passenger counts (`adults`, `children`), optional `hub` (`ALL`, `DEL`, `CCU`, `BLR`), optional `destination` (blank `""` = Gateway-Only India mode; 3-letter IATA like `IXR`, `PAT`, `BOM` = Split-Hub mode), and `target_cad`.
2. **International Flight Analysis (Top)**: Evaluate long-haul `YYZ <-> Hub` options, international baggage coverage, and `>=CA$150` date-shift savings.
3. **Domestic Flight Analysis (Bottom, Conditional)**: Only run when `destination` is provided. Evaluate `Hub <-> Destination` legs, domestic baggage add-ons, `>=4h` transfer buffer safety, split-PNR risk, and `DATA_DRIFT` flags. When `destination` is blank, omit domestic legs and bypass transfer buffer penalties.

## Guardrails
- Always compute all-in CAD totals for the selected passenger count.
- Enforce a `>=4h` layover buffer target on split domestic connections.
- Highlight date/month shifts that save `>=CA$150`.
- Flag `DATA_DRIFT` when live or scanned prices diverge from baseline estimates.
