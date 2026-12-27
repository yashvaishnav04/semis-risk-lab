import sqlite3

import pandas as pd
import statsmodels.api as sm

from risk import load_prices, markdown_table, STOCKS, WEIGHTS
from risk import daily_returns, portfolio_returns, DB_PATH, TRADING_DAYS

# Where write_report saves the Markdown report (overwritten on every run)
REPORT_PATH = "attribution_report.md"

# Newey-West (1994) rule of thumb floor(4 * (T/100) ** (2/9)) for about 2,680 daily observations
FF_LAGS = 8

# Each stock belongs to exactly one segment
SEGMENTS = {
    "Design": ["NVDA", "AMD", "AVGO", "QCOM"],
    "Manufacturing": ["TSM", "INTC", "MU"],
    "Equipment and EDA": ["ASML", "SNPS", "CDNS"],
}

# Benchmark: equal weight in each of the 10 stocks
BENCH_WEIGHTS = {stock: 0.10 for stock in STOCKS}

# Stop with an error: bad weights or a stock outside the segments would silently break the attribution
if abs(sum(WEIGHTS.values()) - 1) > 1e-9:
    raise ValueError("WEIGHTS must sum to 1")
if abs(sum(BENCH_WEIGHTS.values()) - 1) > 1e-9:
    raise ValueError("BENCH_WEIGHTS must sum to 1")
segment_tickers = [t for tickers in SEGMENTS.values() for t in tickers]
if sorted(segment_tickers) != sorted(STOCKS):
    raise ValueError("SEGMENTS must cover exactly the tickers in STOCKS, each once")


def brinson_effects(port_weights, bench_weights, port_returns, bench_returns):
    # 1. Benchmark total return: running total of bench weight x bench segment return
    bench_total = 0
    for seg in bench_weights:
        bench_total = bench_total + bench_weights[seg] * bench_returns[seg]

    # 2. One result per segment
    effects = {}
    for seg in port_weights:
        # weight gap, return gap, edge
        weight_gap = port_weights[seg] - bench_weights[seg]
        return_gap = bench_returns[seg] - bench_total
        edge = port_returns[seg] - bench_returns[seg]

        # store allocation, selection and interaction for this segment
        effects[seg] = {"allocation": weight_gap * return_gap, "selection": bench_weights[seg] * edge, "interaction": weight_gap * edge}
    return effects

def yearly_stock_returns(prices):
    """One row per calendar year: last price of the year / last price of the year before - 1."""
    # Weights are set each January and held to year end (holdings-based), so we need
    # whole-year returns, not compounded daily returns
    year_end = prices[STOCKS].groupby(prices.index.year).last()

    # The previous year's last price is the start price; the first year has no previous
    # year, so it starts from the first price in the data
    start = year_end.shift(1)
    start.iloc[0] = prices[STOCKS].iloc[0]

    return year_end / start - 1


def segment_inputs(stock_weights, stock_returns):
    """Roll stock weights and returns up to segments. Returns (segment weights, segment returns)."""
    seg_weights = {}
    seg_returns = {}
    for seg, tickers in SEGMENTS.items():
        seg_weights[seg] = sum(stock_weights[t] for t in tickers)
        # Weighted average of the stock returns, so the segment return is what the
        # segment's own holdings earned
        weighted_sum = sum(stock_weights[t] * stock_returns[t] for t in tickers)
        seg_returns[seg] = weighted_sum / seg_weights[seg]
    return seg_weights, seg_returns


def check_effects(effects, port_total, bench_total):
    """Stop with an error if allocation + selection + interaction does not equal the active return."""
    effects_sum = 0
    for seg in effects:
        effects_sum = effects_sum + effects[seg]["allocation"] + effects[seg]["selection"] + effects[seg]["interaction"]

    # The totals come straight from the stocks, so this is an independent check on the segment maths
    if abs(effects_sum - (port_total - bench_total)) > 1e-9:
        raise ValueError(f"Effects sum {effects_sum} does not match active return {port_total - bench_total}")
    return effects_sum


def pct(value):
    """Format a decimal as a percent string with 2 decimal places."""
    return f"{value * 100:.2f}%"


def write_report(results):
    """Write one Markdown table per year to REPORT_PATH, overwriting any old file."""
    lines = ["# Brinson-Fachler attribution: portfolio vs equal-weight benchmark", ""]
    headers = ["Segment", "Port weight", "Bench weight", "Port return", "Bench return",
               "Allocation", "Selection", "Interaction"]

    for r in results:
        rows = []
        totals = {"allocation": 0, "selection": 0, "interaction": 0}
        for seg in SEGMENTS:
            eff = r["effects"][seg]
            rows.append([seg, pct(r["port_weights"][seg]), pct(r["bench_weights"][seg]),
                         pct(r["port_returns"][seg]), pct(r["bench_returns"][seg]),
                         pct(eff["allocation"]), pct(eff["selection"]), pct(eff["interaction"])])
            for name in totals:
                totals[name] = totals[name] + eff[name]

        # Total row: weights add up, total returns come from the stocks, effects add up
        rows.append(["Total", pct(sum(r["port_weights"].values())), pct(sum(r["bench_weights"].values())),
                     pct(r["port_total"]), pct(r["bench_total"]),
                     pct(totals["allocation"]), pct(totals["selection"]), pct(totals["interaction"])])

        active = r["port_total"] - r["bench_total"]
        lines.append(f"## {r['year']}")
        lines.append("")
        lines.append(markdown_table(headers, rows))
        lines.append("")
        lines.append(f"Portfolio return {pct(r['port_total'])}, benchmark return {pct(r['bench_total'])}, "
                     f"active return {pct(active)}.")
        lines.append("")

    # The newest year in the data is not finished yet
    newest_year = results[-1]["year"]

    lines.append("## Method")
    lines.append("")
    lines.append("Holdings-based Brinson-Fachler attribution. Weights are reset each January and held to "
                 "year end, so each year is attributed on its own and years are not combined. "
                 f"{newest_year} is year to date.")

    # No date or time stamp, so the same data always gives an identical file
    with open(REPORT_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def load_ff_factors():
    """Read the three Fama French factors and rf from the factors table, indexed by date."""
    conn = sqlite3.connect(DB_PATH)
    try:
        factors = pd.read_sql_query("SELECT date, mkt_rf, smb, hml, rf FROM factors", conn)
    finally:
        conn.close()

    factors["date"] = pd.to_datetime(factors["date"])
    return factors.set_index("date")


def ff_regression(excess_returns, factors):
    """Regress daily excess returns on the Fama French 3 factors, with Newey-West standard errors."""
    # Inner join: a day without factors is left out, never filled with a guess
    data = factors.join(excess_returns.rename("excess"), how="inner")
    if len(data) < 500:
        raise ValueError(f"Only {len(data)} days with both returns and factors, need at least 500")

    # The constant is what lets the model estimate alpha
    x = sm.add_constant(data[["mkt_rf", "smb", "hml"]])
    # HAC errors because daily returns can have changing volatility and autocorrelation
    model = sm.OLS(data["excess"], x).fit(cov_type="HAC", cov_kwds={"maxlags": FF_LAGS})

    # float() so printing shows plain numbers instead of numpy types
    return {
        "alpha_daily": float(model.params["const"]),
        "alpha_annual": float(model.params["const"] * TRADING_DAYS),
        "mkt_rf": float(model.params["mkt_rf"]),
        "smb": float(model.params["smb"]),
        "hml": float(model.params["hml"]),
        "t_alpha": float(model.tvalues["const"]),
        "t_mkt_rf": float(model.tvalues["mkt_rf"]),
        "t_smb": float(model.tvalues["smb"]),
        "t_hml": float(model.tvalues["hml"]),
        "r_squared": float(model.rsquared),
        "days": len(data),
        "first_date": data.index.min().date(),
        "last_date": data.index.max().date(),
    }


def write_ff_section(ff_results):
    """Add the regression table to the end of the report that write_report just wrote."""
    headers = ["Name", "Alpha per day", "Alpha per year", "t(alpha)", "Market", "t(Market)",
               "SMB", "t(SMB)", "HML", "t(HML)", "R squared", "Days"]

    rows = []
    for name, r in ff_results.items():
        rows.append([name, f"{r['alpha_daily'] * 100:.3f}%", pct(r["alpha_annual"]), f"{r['t_alpha']:.2f}",
                     f"{r['mkt_rf']:.2f}", f"{r['t_mkt_rf']:.2f}", f"{r['smb']:.2f}", f"{r['t_smb']:.2f}",
                     f"{r['hml']:.2f}", f"{r['t_hml']:.2f}", f"{r['r_squared']:.2f}", str(r["days"])])

    # Both regressions use the same dates, so one date line covers both rows
    dates = ff_results["Portfolio"]
    lines = [
        "",
        "## Fama French 3-factor regression",
        "",
        markdown_table(headers, rows),
        "",
        f"Dates used: {dates['first_date']} to {dates['last_date']}.",
        "",
        "Method: daily excess returns, dates limited to where factors exist, OLS with Newey-West HAC "
        f"standard errors and {FF_LAGS} lags.",
    ]

    # Append mode is safe because write_report starts the file fresh on every run
    with open(REPORT_PATH, "a", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def main():
    prices = load_prices()
    yearly = yearly_stock_returns(prices)

    results = []
    for year, row in yearly.iterrows():
        stock_returns = row.to_dict()

        port_weights, port_returns = segment_inputs(WEIGHTS, stock_returns)
        bench_weights, bench_returns = segment_inputs(BENCH_WEIGHTS, stock_returns)
        effects = brinson_effects(port_weights, bench_weights, port_returns, bench_returns)

        # Totals straight from the 10 stocks, not from the segments
        port_total = sum(WEIGHTS[t] * stock_returns[t] for t in STOCKS)
        bench_total = sum(BENCH_WEIGHTS[t] * stock_returns[t] for t in STOCKS)
        effects_sum = check_effects(effects, port_total, bench_total)

        print(f"{year}: active return {pct(port_total - bench_total)}, sum of effects {pct(effects_sum)}")

        results.append({"year": year, "effects": effects,
                        "port_weights": port_weights, "bench_weights": bench_weights,
                        "port_returns": port_returns, "bench_returns": bench_returns,
                        "port_total": port_total, "bench_total": bench_total})

    write_report(results)

    returns = daily_returns(prices)
    factors = load_ff_factors()
    daily = {"Portfolio": portfolio_returns(returns), "SPY": returns["SPY"]}

    ff_results = {}
    for name, series in daily.items():
        # dropna removes dates that lack a return or an rf; nothing is filled
        excess = (series - factors["rf"]).dropna()
        ff_results[name] = ff_regression(excess, factors)

        print(f"Fama French 3-factor regression: {name}")
        for key, value in ff_results[name].items():
            print(f"  {key}: {value}")

    write_ff_section(ff_results)


if __name__ == "__main__":
    main()