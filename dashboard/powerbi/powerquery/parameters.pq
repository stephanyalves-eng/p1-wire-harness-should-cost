// Power Query parameter. DataRoot: absolute folder of the exported CSVs, e.g.
//   C:\path\to\p1-wire-harness-should-cost\dashboard\data
// Build it with: python -m src.export
"<REPO>\dashboard\data" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]
