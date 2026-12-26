# semis-risk-lab

Risk analytics for ten semiconductor stocks, built from raw market data up to portfolio risk. Work in progress.

**Universe:** NVDA, AMD, AVGO, QCOM (design) · TSM, INTC, MU (manufacturing) · ASML, SNPS, CDNS (equipment and EDA)

**Benchmarks:** SOXX, SPY · **Period:** January 2016 to today, daily

## Status

| Stage | Status |
|---|---|
| Data pipeline (Python, SQLite) and SQL analysis | Done |
| Risk metrics: volatility, beta, Sharpe, drawdown, VaR, expected shortfall, tracking error | Done |
| Attribution: Brinson-Fachler and a Fama French 3-factor regression | Done |
| Time series: stationarity tests, rolling beta, GARCH(1,1) | Done |
| Machine learning: next-month realised volatility | Next |
| LLM extraction of 10-K risk factors, with every quote verified against the filing | Planned |
| Automated daily run with GitHub Actions | Planned |

## Run it

Windows, Python 3.12.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe pipeline.py
```

This rebuilds `data/semis.db` from nothing. The database is not committed; the pipeline recreates it.

## Pipeline

`pipeline.py` runs extract, transform and load in five functions.

- **Extract:** daily prices from Yahoo Finance through `yfinance`, and the daily Fama French 3 factors from the Ken French Data Library.
- **Transform:** adjusted closes reshaped to one row per ticker per date; missing prices dropped rather than filled; factor file parsed by locating its header and footer, converted from percent to decimals, and checked for missing-value codes.
- **Load:** both tables replaced inside a single transaction.

| Table | Columns | Primary key |
|---|---|---|
| `prices` | ticker, date, adj_close | (ticker, date) |
| `factors` | date, mkt_rf, smb, hml, rf | date |

## Risk analytics

`risk.py` reads prices and factors from `data/semis.db`. It does not download anything, so run `pipeline.py` first.

```powershell
.venv\Scripts\python.exe risk.py
```

For each of the ten stocks, SOXX, SPY and a fixed weight portfolio, it computes the annualised volatility, beta vs SOXX, Sharpe ratio, maximum drawdown, and one-day 95% historical VaR and expected shortfall. It also computes a correlation matrix of the 10 stocks, and the portfolio's tracking error and information ratio vs SOXX.

The results are written to [risk_report.md](risk_report.md).

Built with an AI-assisted workflow.

## Attribution

`attribution.py` reads from `data/semis.db` and writes [attribution_report.md](attribution_report.md).

```powershell
.venv\Scripts\python.exe attribution.py
```

- **Brinson-Fachler, one table per calendar year.** The portfolio is compared with an equal-weight benchmark of the same 10 stocks, in three segments: Design, Manufacturing, and Equipment and EDA. Each year's active return is split into allocation, selection and interaction effects. The method is holdings-based: weights are set each January and held to year end. The script stops with an error unless the effects add up to the active return calculated directly from the 10 stocks.
- **Fama French 3-factor regression.** The portfolio's daily excess return is regressed on the market, size (SMB) and value (HML) factors, with Newey-West standard errors (8 lags, from the Newey-West 1994 rule of thumb). SPY is run the same way as a sanity check: market loading 0.98, R squared 0.99.

Findings:

- The portfolio has a market loading of 1.37, a strong growth tilt (HML -0.53, t -17.9), no reliable size tilt (SMB t 0.7), and an R squared of 0.73.
- Alpha is 18.9% a year with a t of 4.0. This is not evidence of skill: the three factors have no sector factor, so the semiconductor boom shows up as alpha, and the weights were chosen with hindsight.
- The Equipment and EDA overweight added return in the 2022 sell-off and cost the most in strong markets. The Manufacturing underweight (MU, INTC) drove most of the shortfall in 2025 (-15.3%) and 2026 to date (-19.2%).

## Time series

`timeseries.py` reads from `data/semis.db` and writes [timeseries_report.md](timeseries_report.md) and the chart below.

```powershell
.venv\Scripts\python.exe timeseries.py
```

- **Stationarity.** An ADF test on NVDA's price and on the portfolio's cumulative value cannot rule out a unit root (p-values above 0.99). Daily returns are stationary (p-values below 0.0001). This is why the project models returns, not prices.
- **60-day rolling beta vs SOXX.** The portfolio's beta is recalculated each day over the last 60 trading days, about three months.
- **GARCH(1,1).** Measures how strongly the portfolio's volatility reacts to a shock and how slowly the shock fades.

![60-day rolling beta vs SOXX](rolling_beta.png)

Findings:

- The single full-period beta of 0.88 hides a change: the rolling beta averaged about 0.9 in most years, then 0.72 in 2026, with a low of 0.59 in September 2026.
- Volatility shocks fade slowly. GARCH persistence is 0.98, so half of a shock is still there after about 37 trading days.
- The long-run volatility implied by GARCH is 33.2% a year, close to the 31.7% measured directly from returns.

## Design decisions

- **Adjusted prices.** Returns use prices adjusted for splits and dividends, so a split does not appear as a loss.
- **Full refresh, never append.** Adjusted history is restated after every split and dividend, so each run reloads the full history.
- **Idempotent and crash safe.** Delete and insert run in one transaction, and the primary keys reject duplicates. Running twice gives identical row counts; a failed run rolls back to the previous data.
- **Source risk.** `yfinance` is an unofficial interface to Yahoo Finance and can break without notice. Extraction is isolated so a licensed data source could replace it without touching the rest.

## SQL

In `sql/`:

1. `01_daily_returns.sql`: daily returns with `LAG` and `PARTITION BY ticker`
2. `02_returns_join_factors.sql`: returns joined to the Fama French market factor
3. `03_annual_returns.sql`: annual total returns from year-end prices with `GROUP BY`

## Known limitations

- Factor data is published monthly, so the latest weeks of prices have no matching factors.
- No 2016 annual return, because the price history starts in January 2016.
- The latest year in the annual return query is year to date.
- All scripts must be run from the repo root, because the database path is relative.
- The portfolio weights were chosen in 2026, so the backtest contains hindsight.
- Historical VaR and expected shortfall only reflect losses seen in the sample period.
- The risk-free rate is carried forward for the days after the latest Fama French data.
- Attribution holds weights fixed within each year, while `risk.py` rebalances daily, so the yearly portfolio returns differ slightly between the two.
- Yearly attribution results are not combined into a multi-year total, because returns compound.
- The Fama French 3 factors include no sector factor, so sector performance appears as alpha.
- The regression stops at the last factor date; later price days are left out, not filled.
- Rolling beta can jump when a single large day enters or leaves the 60-day window.
- GARCH uses one set of parameters for the whole period, and treats rises and falls of the same size alike.
- GARCH forecasts the size of moves, not their direction.