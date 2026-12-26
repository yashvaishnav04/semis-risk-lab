from statsmodels.tsa.stattools import adfuller

from risk import daily_returns, load_prices, markdown_table, portfolio_returns

# Where write_report saves the Markdown report (overwritten on every run)
REPORT_PATH = "timeseries_report.md"

# A p-value below this is treated as strong enough evidence to reject a unit root
P_VALUE_CUTOFF = 0.05


def adf_test(series):
    """Augmented Dickey-Fuller test: return the test statistic and p-value."""
    # AIC picks how many lagged changes to include, so we do not choose that number by hand
    result = adfuller(series, autolag="AIC", result_object=True)
    # Plain floats are easier to print and format than NumPy types
    return {"statistic": float(result.statistic), "p_value": float(result.pvalue)}


def stationarity_results(prices, returns, portfolio):
    """Run the ADF test on price levels and on returns, to compare the two."""
    # Start at 1 and compound the daily returns, which gives a price-like level for the portfolio
    cumulative = (1 + portfolio).cumprod()

    # A dict keeps insertion order, so this is also the row order in the report
    return {
        "NVDA price": adf_test(prices["NVDA"]),
        "NVDA daily return": adf_test(returns["NVDA"]),
        "Portfolio cumulative value": adf_test(cumulative),
        "Portfolio daily return": adf_test(portfolio),
    }


def stationarity_section(results):
    """Build the Markdown lines for the stationarity part of the report."""
    rows = []
    for name, result in results.items():
        p_value = result["p_value"]
        # Very small p-values would round to 0.0000, which wrongly looks like exactly zero
        p_text = "<0.0001" if p_value < 0.0001 else f"{p_value:.4f}"
        # "Not ruled out" because failing to reject does not prove there is a unit root
        verdict = "Stationary" if p_value < P_VALUE_CUTOFF else "Unit root not ruled out"
        rows.append([name, f"{result['statistic']:.2f}", p_text, verdict])

    return [
        "## Stationarity (ADF test)",
        "",
        markdown_table(["Series", "Test statistic", "p-value", "Verdict"], rows),
        "",
        "The ADF test starts by assuming the series has a unit root, and a small p-value rejects that assumption.",
    ]


def rolling_beta(returns, benchmark, window):
    """Beta vs the benchmark, recalculated each day over the last `window` days."""
    covariance = returns.rolling(window).cov(benchmark)
    variance = benchmark.rolling(window).var()
    return covariance / variance


def write_report(sections):
    """Write the title and every section to REPORT_PATH, overwriting any old file."""
    lines = ["# Time series report: stationarity, rolling beta and GARCH"]
    for section in sections:
        # Blank line between blocks so Markdown does not run them together
        lines.append("")
        lines.extend(section)

    # Fixed line endings and no run time stamp: the same data gives an identical file
    with open(REPORT_PATH, "w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join(lines) + "\n")
    return REPORT_PATH

def main():
    prices = load_prices()
    returns = daily_returns(prices)
    portfolio = portfolio_returns(returns)

    results = stationarity_results(prices, returns, portfolio)
    for name, result in results.items():
        print(name, result)

    print("Report written to:", write_report([stationarity_section(results)]))


if __name__ == "__main__":
    main()
