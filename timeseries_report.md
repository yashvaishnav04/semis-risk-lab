# Time series report: stationarity, rolling beta and GARCH

## Stationarity (ADF test)

| Series | Test statistic | p-value | Verdict |
|---|---|---|---|
| NVDA price | 1.43 | 0.9973 | Unit root not ruled out |
| NVDA daily return | -18.90 | <0.0001 | Stationary |
| Portfolio cumulative value | 1.60 | 0.9978 | Unit root not ruled out |
| Portfolio daily return | -17.56 | <0.0001 | Stationary |

The ADF test starts by assuming the series has a unit root, and a small p-value rejects that assumption.
