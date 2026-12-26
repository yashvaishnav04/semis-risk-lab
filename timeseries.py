import math

import matplotlib

# "Agg" only draws to files, so the chart is saved without opening a window
# It has to be chosen before pyplot is imported
matplotlib.use("Agg")

import matplotlib.pyplot as plt
from arch import arch_model
from statsmodels.tsa.stattools import adfuller

from risk import (
    TRADING_DAYS,
    annualised_volatility,
    beta,
    daily_returns,
    load_prices,
    markdown_table,
    portfolio_returns,
)

# Where write_report saves the Markdown report (overwritten on every run)
REPORT_PATH = "timeseries_report.md"

# 60 trading days is about three months: recent enough to show change, long enough to limit noise
ROLLING_WINDOW = 60

# Where save_beta_chart saves the picture (overwritten on every run)
CHART_PATH = "rolling_beta.png"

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


def rolling_beta_results(returns, portfolio):
    """Rolling and all-days beta vs SOXX for the portfolio and NVDA."""
    # beta() works on a whole table, so put the portfolio next to the tickers first
    full = beta(returns.join(portfolio), "SOXX")

    results = {}
    # Each entry: label for the report, its daily returns, its column name in the joined table
    for name, series, column in [
        ("Portfolio", portfolio, "PORTFOLIO"),
        ("NVDA", returns["NVDA"], "NVDA"),
    ]:
        # The first window - 1 days have too little history, so they are blank and get dropped
        rolling = rolling_beta(series, returns["SOXX"], ROLLING_WINDOW).dropna()
        results[name] = {"rolling": rolling, "full_sample": float(full[column])}
    return results


def save_beta_chart(results):
    """Draw both rolling betas on one chart and save it to CHART_PATH."""
    fig, ax = plt.subplots(figsize=(10, 5.5))

    for name, colour in [("Portfolio", "#257de0"), ("NVDA", "#f47230")]:
        rolling = results[name]["rolling"]
        ax.plot(rolling.index, rolling, label=f"{name} beta", color=colour, linewidth=1.5)

    # A flat reference line shows when the recent beta is above or below its long-run value
    full = results["Portfolio"]["full_sample"]
    ax.axhline(full, color="grey", linestyle="--", label=f"Portfolio beta over all days ({full:.2f})")

    # The title says it in plain words; pad leaves room for the subtitle under it
    ax.set_title("How much the portfolio and NVDA move when SOXX moves 1%", loc="left", fontsize=13, pad=24)
    # transAxes places the text relative to the plot area, so it does not move with the data
    ax.text(
        0,
        1.02,
        f"{ROLLING_WINDOW}-day rolling beta vs SOXX. A beta of 1.0 means a 1% move for each 1% move in SOXX.",
        transform=ax.transAxes,
        fontsize=10,
        color="grey",
    )

    portfolio = results["Portfolio"]["rolling"]
    nvda = results["NVDA"]["rolling"]

    # Which line ends higher changes with the data, so decide it here to stop the labels overlapping
    if portfolio.iloc[-1] >= nvda.iloc[-1]:
        portfolio_shift, portfolio_va, nvda_shift, nvda_va = 3, "bottom", -3, "top"
    else:
        portfolio_shift, portfolio_va, nvda_shift, nvda_va = -3, "top", 3, "bottom"

    # Latest values are labelled on the chart, so the reader need not estimate them from the axis
    for name, rolling, shift, va in [
        ("Portfolio", portfolio, portfolio_shift, portfolio_va),
        ("NVDA", nvda, nvda_shift, nvda_va),
    ]:
        ax.annotate(
            f"{name} beta, latest: {rolling.iloc[-1]:.2f}",
            xy=(rolling.index[-1], rolling.iloc[-1]),
            xytext=(8, shift),
            textcoords="offset points",
            va=va,
            fontsize=9,
        )

    # A thin line ties each extreme label to its point, since the label sits away from it
    leader = {"arrowstyle": "-", "color": "grey", "linewidth": 0.6}

    low_date = portfolio.idxmin()
    ax.annotate(
        f"Portfolio beta low: {portfolio.min():.2f} ({low_date:%b %Y})",
        xy=(low_date, portfolio.min()),
        xytext=(-150, -22),
        textcoords="offset points",
        ha="right",
        va="center",
        fontsize=9,
        arrowprops=leader,
    )

    high_date = nvda.idxmax()
    ax.annotate(
        f"NVDA beta high: {nvda.max():.2f} ({high_date:%b %Y})",
        xy=(high_date, nvda.max()),
        xytext=(60, 0),
        textcoords="offset points",
        va="center",
        fontsize=9,
        arrowprops=leader,
    )

    ax.set_ylabel("Beta: % move for each 1% move in SOXX")
    # Faint horizontal lines help read values without competing with the data
    ax.grid(axis="y", alpha=0.3)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=False)

    # "tight" grows the saved image to include labels that stick out past the plot area
    fig.savefig(CHART_PATH, dpi=150, bbox_inches="tight")
    # Close to free the memory, since matplotlib keeps figures open otherwise
    plt.close(fig)


def rolling_beta_section(results):
    """Build the Markdown lines for the rolling beta part of the report."""
    summary_rows = []
    for name, result in results.items():
        rolling = result["rolling"]
        summary_rows.append(
            [
                name,
                f"{result['full_sample']:.2f}",
                f"{rolling.mean():.2f}",
                f"{rolling.min():.2f}",
                # idxmin and idxmax give the date of the value, not the value itself
                str(rolling.idxmin().date()),
                f"{rolling.max():.2f}",
                str(rolling.idxmax().date()),
                f"{rolling.iloc[-1]:.2f}",
            ]
        )

    # Averaging by calendar year shows the slow drift that the daily line hides in its noise
    yearly = {}
    for name, result in results.items():
        rolling = result["rolling"]
        yearly[name] = rolling.groupby(rolling.index.year).mean()

    yearly_rows = [
        [str(year), f"{yearly['Portfolio'][year]:.2f}", f"{yearly['NVDA'][year]:.2f}"]
        for year in yearly["Portfolio"].index
    ]

    title = f"{ROLLING_WINDOW}-day rolling beta vs SOXX"
    return [
        f"## {title}",
        "",
        f"![{title}]({CHART_PATH})",
        "",
        markdown_table(
            ["Name", "All days", "Average of rolling", "Lowest", "Lowest date", "Highest", "Highest date", "Latest"],
            summary_rows,
        ),
        "",
        markdown_table(["Year", "Portfolio", "NVDA"], yearly_rows),
        "",
        f"Each rolling beta uses only the last {ROLLING_WINDOW} trading days, about three months, "
        f"so the first {ROLLING_WINDOW - 1} days have none.",
    ]


def garch_results(portfolio):
    """Fit GARCH(1,1) to the portfolio's daily returns and summarise the fit."""
    # The solver struggles with tiny numbers, so fit in percent (1% is 1.0, not 0.01)
    scaled = portfolio * 100

    # A constant mean keeps the focus on how the variance changes over time
    model = arch_model(scaled, mean="Constant", vol="GARCH", p=1, q=1, dist="normal")
    # "off" hides the solver's step-by-step printout
    fitted = model.fit(disp="off")

    # Any flag other than 0 means the solver gave up, so its numbers cannot be trusted
    if fitted.convergence_flag != 0:
        raise ValueError(f"GARCH did not converge (flag {fitted.convergence_flag})")

    mu = float(fitted.params["mu"])
    omega = float(fitted.params["omega"])
    # [1] means the value from one day earlier
    alpha = float(fitted.params["alpha[1]"])
    beta_garch = float(fitted.params["beta[1]"])  # not "beta", which is the imported function

    # Persistence is how much of today's extra variance carries into tomorrow
    persistence = alpha + beta_garch
    # At 1 or more a shock never fades, so there is no half-life or long-run level
    if persistence >= 1:
        raise ValueError(f"GARCH persistence is {persistence:.4f}; it must be below 1")

    # Days until persistence ** days = 0.5, meaning half of a shock has faded
    half_life = math.log(0.5) / math.log(persistence)
    # omega / (1 - persistence) is the daily variance the model settles back to
    long_run_volatility = math.sqrt(omega / (1 - persistence)) * math.sqrt(TRADING_DAYS)
    # Times 100 so it is in percent, like the long-run figure it is compared with
    realised_volatility = float(annualised_volatility(portfolio)) * 100

    return {
        "mu": mu,
        "omega": omega,
        "alpha": alpha,
        "beta": beta_garch,
        "persistence": persistence,
        "half_life": half_life,
        "long_run_volatility": long_run_volatility,
        "realised_volatility": realised_volatility,
    }


def garch_section(results):
    """Build the Markdown lines for the GARCH part of the report."""
    rows = [
        ["mu", "Average daily return, in %", f"{results['mu']:.4f}"],
        ["omega", "Constant part of daily variance, in % squared", f"{results['omega']:.4f}"],
        ["alpha", "Reaction to yesterday's surprise move", f"{results['alpha']:.4f}"],
        ["beta", "Carry-over of yesterday's variance", f"{results['beta']:.4f}"],
        ["persistence", "alpha + beta: how slowly shocks fade", f"{results['persistence']:.4f}"],
        ["half-life", "Time for half of a shock to fade", f"{results['half_life']:.1f} trading days"],
        [
            "long-run volatility",
            "Level the forecast settles back to",
            f"{results['long_run_volatility']:.1f}% a year",
        ],
        [
            "realised volatility",
            "Measured over the whole sample",
            f"{results['realised_volatility']:.1f}% a year",
        ],
    ]

    return [
        "## GARCH(1,1) on portfolio daily returns",
        "",
        markdown_table(["Name", "Meaning", "Value"], rows),
        "",
        "GARCH forecasts the size of moves, not their direction.",
        "",
        "The alpha and beta here are GARCH settings, not the Fama French alpha or the beta vs SOXX.",
    ]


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

    betas = rolling_beta_results(returns, portfolio)
    # The chart must exist before someone opens the report that embeds it
    save_beta_chart(betas)
    for name, result in betas.items():
        rolling = result["rolling"]
        print(
            f"{name} beta: all days {result['full_sample']:.2f}, "
            f"average rolling {rolling.mean():.2f}, lowest {rolling.min():.2f}, "
            f"highest {rolling.max():.2f}, latest {rolling.iloc[-1]:.2f}"
        )

    garch = garch_results(portfolio)
    for name, value in garch.items():
        print(name, value)

    sections = [stationarity_section(results), rolling_beta_section(betas), garch_section(garch)]
    print("Report written to:", write_report(sections))


if __name__ == "__main__":
    main()
