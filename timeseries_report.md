# Time series report: stationarity, rolling beta and GARCH

## Stationarity (ADF test)

| Series | Test statistic | p-value | Verdict |
|---|---|---|---|
| NVDA price | 1.43 | 0.9973 | Unit root not ruled out |
| NVDA daily return | -18.90 | <0.0001 | Stationary |
| Portfolio cumulative value | 1.60 | 0.9978 | Unit root not ruled out |
| Portfolio daily return | -17.56 | <0.0001 | Stationary |

The ADF test starts by assuming the series has a unit root, and a small p-value rejects that assumption.

## 60-day rolling beta vs SOXX

![60-day rolling beta vs SOXX](rolling_beta.png)

| Name | All days | Average of rolling | Lowest | Lowest date | Highest | Highest date | Latest |
|---|---|---|---|---|---|---|---|
| Portfolio | 0.88 | 0.89 | 0.59 | 2026-09-04 | 1.06 | 2025-02-13 | 0.68 |
| NVDA | 1.09 | 1.21 | 0.31 | 2026-07-10 | 2.61 | 2016-11-14 | 0.51 |

| Year | Portfolio | NVDA |
|---|---|---|
| 2016 | 0.90 | 1.22 |
| 2017 | 0.91 | 1.81 |
| 2018 | 0.90 | 1.28 |
| 2019 | 0.90 | 1.28 |
| 2020 | 0.92 | 1.13 |
| 2021 | 0.91 | 1.15 |
| 2022 | 0.93 | 1.39 |
| 2023 | 0.90 | 1.31 |
| 2024 | 0.93 | 1.12 |
| 2025 | 0.87 | 0.93 |
| 2026 | 0.72 | 0.52 |

Each rolling beta uses only the last 60 trading days, about three months, so the first 59 days have none.

## GARCH(1,1) on portfolio daily returns

| Name | Meaning | Value |
|---|---|---|
| mu | Average daily return, in % | 0.1812 |
| omega | Constant part of daily variance, in % squared | 0.0816 |
| alpha | Reaction to yesterday's surprise move | 0.0904 |
| beta | Carry-over of yesterday's variance | 0.8910 |
| persistence | alpha + beta: how slowly shocks fade | 0.9814 |
| half-life | Time for half of a shock to fade | 36.8 trading days |
| long-run volatility | Level the forecast settles back to | 33.2% a year |
| realised volatility | Measured over the whole sample | 31.7% a year |

GARCH forecasts the size of moves, not their direction.

The alpha and beta here are GARCH settings, not the Fama French alpha or the beta vs SOXX.
