import pandas as pd
import statsmodels.api as sm

from attribution import load_ff_factors
from risk import (
    STOCKS,
    TRADING_DAYS,
    WEIGHTS,
    daily_returns,
    load_prices,
    markdown_table,
    portfolio_returns,
)

# Where write_report saves the Markdown report (overwritten on every run)
REPORT_PATH = "fair_test_report.md"

# Same setting as the regression in attribution.py, so the results can be compared
HAC_LAGS = 8


def alpha(excess, benchmark):
    """Alpha a year, its 95% range and its t-stat, for one benchmark."""
    # Keep only the days where both sides have data; nothing is filled
    data = pd.concat([excess.rename("portfolio"), benchmark], axis=1).dropna()
    x = sm.add_constant(data.drop(columns="portfolio"))
    fit = sm.OLS(data["portfolio"], x).fit(cov_type="HAC", cov_kwds={"maxlags": HAC_LAGS})

    # The constant is the daily return that the benchmark cannot explain
    low, high = fit.conf_int().loc["const"]
    return {
        "alpha": fit.params["const"] * TRADING_DAYS,
        "low": low * TRADING_DAYS,
        "high": high * TRADING_DAYS,
        "t": fit.tvalues["const"],
    }


def alpha_tests(returns, portfolio, factors):
    """Test the portfolio against three benchmarks, each closer to what it holds."""
    rf = factors["rf"]
    excess = portfolio - rf

    ff3 = factors[["mkt_rf", "smb", "hml"]]
    # SOXX minus the market leaves only the part that belongs to the chip sector
    sector = (returns["SOXX"] - rf - factors["mkt_rf"]).rename("sector")
    # The same ten stocks with 10% each, so only the choice of weights is left to explain
    equal = (returns[STOCKS].mean(axis=1) - rf).rename("equal")

    return {
        "Fama-French 3 factors": alpha(excess, ff3),
        "3 factors plus semiconductor sector": alpha(excess, pd.concat([ff3, sector], axis=1)),
        "Equal weight, same ten stocks": alpha(excess, equal),
    }


def risk_shares(returns):
    """Each stock's share of the portfolio's variance. The shares add up to 1."""
    weights = pd.Series(WEIGHTS)[STOCKS]
    # How each stock moves with the whole portfolio
    with_portfolio = returns[STOCKS].cov() @ weights
    shares = weights * with_portfolio / (weights @ with_portfolio)

    if abs(shares.sum() - 1) > 1e-9:
        raise ValueError(f"Risk shares add up to {shares.sum()}, not 1")
    return shares.sort_values(ascending=False)


def deepest_falls(portfolio, start_date, count=5):
    """The deepest falls from a peak, with the peak, lowest and recovery dates."""
    # Start at 1 on the first price day, so a fall from day one is counted too
    start = pd.Series([1.0], index=[start_date])
    wealth = pd.concat([start, (1 + portfolio).cumprod()])
    drawdown = wealth / wealth.cummax() - 1

    falls = []
    peak = drawdown.index[0]
    for date, value in drawdown.items():
        if value == 0:
            # Back at a new high, so the fall that began at the old peak is over
            fall = drawdown.loc[peak:date]
            if fall.min() < 0:
                falls.append((fall.min(), peak, fall.idxmin(), date))
            peak = date

    # A fall that has not recovered yet still counts
    last = drawdown.loc[peak:]
    if last.min() < 0:
        falls.append((last.min(), peak, last.idxmin(), None))
    return sorted(falls, key=lambda fall: fall[0])[:count]


def write_report(growth, yearly, tests, shares, falls, last_date):
    """Write the results to REPORT_PATH, overwriting any old file."""
    test_rows = [
        [name, f"{r['alpha']:.1%}", f"{r['low']:.1%} to {r['high']:.1%}", f"{r['t']:.1f}"]
        for name, r in tests.items()
    ]
    share_rows = [[stock, f"{WEIGHTS[stock]:.0%}", f"{share:.1%}"] for stock, share in shares.items()]
    fall_rows = [
        [str(peak.date()), str(low.date()), str(end.date()) if end is not None else "Not yet", f"{depth:.1%}"]
        for depth, peak, low, end in falls
    ]

    lines = [
        "# Alpha against comparable benchmarks",
        "",
        f"Prices to {last_date}. $100 grew to ${growth * 100:,.0f}, which is {yearly:.1%} a year.",
        "",
        "## Alpha by benchmark",
        "",
        markdown_table(["Benchmark", "Annualised alpha", "95% confidence interval", "t"], test_rows),
        "",
        "The equal-weight benchmark holds the same ten stocks, so its alpha measures the choice of weights.",
        "",
        "## Risk contribution",
        "",
        markdown_table(["Holding", "Weight", "Share of variance"], share_rows),
        "",
        "## Largest drawdowns",
        "",
        markdown_table(["Peak", "Trough", "Recovery", "Drawdown"], fall_rows),
        "",
        "Assumes daily rebalancing and excludes trading costs. The stocks were selected in 2026, so the results carry selection bias.",
    ]

    # Fixed line endings and no run time stamp: the same data gives an identical file
    with open(REPORT_PATH, "w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join(lines) + "\n")
    return REPORT_PATH


def main():
    prices = load_prices()
    returns = daily_returns(prices)
    portfolio = portfolio_returns(returns)

    growth = (1 + portfolio).prod()
    years = (prices.index[-1] - prices.index[0]).days / 365.25
    yearly = growth ** (1 / years) - 1

    tests = alpha_tests(returns, portfolio, load_ff_factors())
    for name, result in tests.items():
        print(f"{name}: alpha {result['alpha']:.1%} a year, t {result['t']:.1f}")

    shares = risk_shares(returns)
    falls = deepest_falls(portfolio, prices.index[0])
    print("Biggest share of risk:", shares.index[0], f"{shares.iloc[0]:.1%}")
    print("Deepest fall:", f"{falls[0][0]:.1%}")

    path = write_report(growth, yearly, tests, shares, falls, prices.index[-1].date())
    print("Report written to:", path)


if __name__ == "__main__":
    main()
