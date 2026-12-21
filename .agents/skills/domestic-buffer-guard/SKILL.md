# Domestic Buffer Guard Skill

- When a final Indian destination (such as `IXR`) is active, evaluate `Hub <-> Destination` connecting legs and domestic baggage fees.
- Score outbound and return layover buffers against the `>=4h` split-PNR safety threshold.
- Surface `DATA_DRIFT` warnings clearly when fare data is stale, estimated, or inconsistent across stages.
- When no final destination is selected, bypass domestic transfer penalties and report gateway-only status.
