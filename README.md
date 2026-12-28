# semis-risk-lab

Risk analytics for ten semiconductor stocks, built from raw market data up to portfolio risk.

[![Portfolio growth against SOXX and SPY, with return, volatility, Sharpe ratio, beta, drawdown and VaR](https://yashvaishnav04.github.io/semis-risk-lab/performance.png)](https://yashvaishnav04.github.io/semis-risk-lab/)
[![Portfolio against equal weights, and risk contribution by holding](https://yashvaishnav04.github.io/semis-risk-lab/risk.png)](https://yashvaishnav04.github.io/semis-risk-lab/)
[![Active return by year, and alpha against three benchmarks](https://yashvaishnav04.github.io/semis-risk-lab/alpha.png)](https://yashvaishnav04.github.io/semis-risk-lab/)
[![Risk table for the ten holdings, the portfolio, SOXX and SPY](https://yashvaishnav04.github.io/semis-risk-lab/holdings.png)](https://yashvaishnav04.github.io/semis-risk-lab/)
[![Correlation matrix, and forecast error by model](https://yashvaishnav04.github.io/semis-risk-lab/models.png)](https://yashvaishnav04.github.io/semis-risk-lab/)

The pictures above update after each weekday run. The [interactive version](https://yashvaishnav04.github.io/semis-risk-lab/) has more charts and adjustable weights. The results written below use data to 20 October 2026.

**Universe:** NVDA, AMD, AVGO, QCOM (design) · TSM, INTC, MU (manufacturing) · ASML, SNPS, CDNS (equipment and EDA)

**Benchmarks:** SOXX, SPY · **Period:** January 2016 to today, daily

## Status

| Stage | Status |
|---|---|
| Data pipeline (Python, SQLite) and SQL analysis | Done |
| Risk metrics: volatility, beta, Sharpe, drawdown, VaR, expected shortfall, tracking error | Done |
| Attribution: Brinson-Fachler and a Fama French 3-factor regression | Done |
| Time series: stationarity tests, rolling beta, GARCH(1,1) | Done |
| Machine learning: next-month realised volatility | Done |
| Automated daily run with GitHub Actions | Done |
| Live dashboard on GitHub Pages, shown in this README | Done |

## Run it

Windows, Python 3.12.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe pipeline.py
```

This rebuilds `data/semis.db` from nothing. The database is not committed; the pipeline recreates it.

## Pipeline

`pipeline.py` runs extract, transform and load in five functions, and checks the prices before saving them.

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
- Alpha is 18.9% a year with a t of 4.0. This is not evidence of skill: adding a semiconductor sector factor lowers it to 10.7%, and an equal-weight portfolio of the same stocks lowers it to 1.0% (see [fair_test_report.md](fair_test_report.md)). The rest reflects stocks selected with hindsight.
- The Equipment and EDA overweight added return in the 2022 sell-off and cost the most in strong markets. The Manufacturing underweight (MU, INTC) drove most of the shortfall in 2025 (-15.3%) and 2026 to date (-19.2%).

## Alpha against comparable benchmarks

`fair_test.py` measures the portfolio's alpha against three benchmarks, each closer to what it holds, and writes [fair_test_report.md](fair_test_report.md). It also reports each holding's share of portfolio variance and the five largest drawdowns.

| Benchmark | Annualised alpha | 95% confidence interval |
|---|---|---|
| Fama French 3 factors | 18.9% | 9.6% to 28.3% |
| 3 factors plus semiconductor sector | 10.7% | 6.0% to 15.3% |
| Equal weight, same ten stocks | 1.0% | -1.4% to 3.5% |

## Dashboard

`dashboard.py` fills `dashboard_template.html` with the latest results and writes `site/index.html`, which GitHub Pages publishes after each run on `main`.

- **Headings follow the data.** Each heading that states a result is chosen by a rule. For example, "added significant value" appears only if the whole 95% confidence interval is above zero.
- **Pictures.** GitHub cannot run a dashboard inside a README, so `pictures.py` takes pictures of the page after each run, and this README shows the newest ones.
- **Weight analysis.** Visitors can change the weights and compare the result with the equal-weight benchmark.
- **Failed runs.** If any step fails, nothing is published and the last dashboard stays online with its data date.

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

## Machine learning

`ml.py` reads from `data/semis.db` and writes [ml_report.md](ml_report.md).

```powershell
.venv\Scripts\python.exe ml.py
```

It tests whether a model can predict the portfolio's volatility next month better than two simple rules.

- **Inputs.** This month's volatility, last month's, the three-month average, and this month's return.
- **Simple rules.** Rule 1 repeats this month's volatility. Rule 2 uses the average of all months so far.
- **Models.** Regression on one input, regression on all four, ridge regression, and a random forest.
- **Testing.** Five test years in time order. Each model learns only from earlier months, and its settings were fixed before seeing the results.

| Method | Average error (points of annualised volatility) |
|---|---|
| Regression, one input | 7.4 |
| Ridge, four inputs | 8.0 |
| Rule 1: same as this month | 8.0 |
| Regression, four inputs | 8.1 |
| Random forest, four inputs | 8.1 |
| Rule 2: average so far | 8.9 |

Findings:

- The simplest model had the lowest error. It beat rule 1 in 4 of 5 years, by 0.6 points on average.
- That lead is not reliable. Without the best test year it falls to 0.05 points.
- More inputs and a more complex model did not help. Ridge, the random forest and the four-input regression each beat rule 1 in only 2 of 5 years.

## Daily run

`.github/workflows/daily.yml` runs the whole project on GitHub Actions, Monday to Friday at 06:23 UTC. It can also be started by hand with the "Run workflow" button.

Each run starts on a fresh Linux machine. It installs Python and the packages, downloads prices and factors, runs the five analysis scripts, shows the risk report on the run page, saves all reports for download and publishes the dashboard.

- **Data check.** `pipeline.py` stops with an error before saving anything if one of the 12 tickers is missing or its newest price is more than 5 days old. Five days covers weekends and US market holidays.
- **One ticker at a time.** In testing, parallel downloads locked the `yfinance` cache and ASML was lost. The data check caught it, and downloads now run one by one.
- **The repo does not change.** The reports and numbers in this repo use data to 20 October 2026. Fresh reports are saved with each run, and only the dashboard shows the latest data.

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
- The machine learning test has only 126 monthly rows and one portfolio, so small differences between methods may be luck.
- Model settings were fixed in advance and not tuned, so other settings could score differently.
- The best model was picked on the same five test years used to score it, so its error may look better than it would on new months.
- Yahoo Finance may limit or refuse cloud computers. The run then stops with an error.
- Scheduled runs can start late, and GitHub switches the schedule off after 60 days without activity in the repo.
- Package versions are not fixed, so a new release can change or break a run.
- Saved reports are kept for 90 days, and downloading them needs a GitHub account.
