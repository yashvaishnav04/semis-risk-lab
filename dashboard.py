import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from attribution import BENCH_WEIGHTS, load_ff_factors, yearly_stock_returns
from fair_test import alpha_tests
from ml import compare_with_rule, monthly_table, yearly_scores
from risk import (
    BENCHMARKS,
    STOCKS,
    TRADING_DAYS,
    WEIGHTS,
    annualised_volatility,
    beta,
    correlation_matrix,
    daily_returns,
    expected_shortfall,
    historical_var,
    load_factors,
    load_prices,
    max_drawdown,
    portfolio_returns,
    sharpe_ratio,
)
from timeseries import ROLLING_WINDOW, rolling_beta

# The page with gaps marked {{like_this}}, and the folder GitHub Pages publishes
TEMPLATE_PATH = Path("dashboard_template.html")
SITE_PATH = Path("site")

LINES = ["PORTFOLIO"] + BENCHMARKS
NAMES = {
    "NVDA": "Nvidia", "AMD": "AMD", "AVGO": "Broadcom", "QCOM": "Qualcomm", "TSM": "TSMC",
    "INTC": "Intel", "MU": "Micron", "ASML": "ASML", "SNPS": "Synopsys", "CDNS": "Cadence",
}
# Label on the chart, name inside a sentence, and True for a model or False for a simple rule
METHODS = {
    "one_input": ("Linear, one input", "A single-input regression", True),
    "no_brake": ("Linear, four inputs", "A four-input regression", True),
    "ridge": ("Ridge, four inputs", "A ridge regression", True),
    "forest": ("Random forest, four inputs", "A random forest", True),
    "rule_1": ("Naive: current month", "The naive forecast", False),
    "rule_2": ("Historical mean", "The historical mean", False),
}


def weights_verdict(low, high):
    """Say what the weights did, from the 95% range of alpha against equal weights."""
    if low > 0:
        return "added significant value"
    if high < 0:
        return "reduced returns"
    return "added no significant value"


def join_words(words):
    """Turn two or more words into text: "A and B" or "A, B and C"."""
    return ", ".join(words[:-1]) + " and " + words[-1]


def long_date(date):
    return f"{date.day} {date:%B %Y}"


def write_sentences(facts):
    """Choose every sentence whose meaning depends on the results."""
    verdict = weights_verdict(facts["equal_low"], facts["equal_high"])
    link = "and" if verdict == "added significant value" else "but"
    out = {"headline": f"The portfolio returned {facts['yearly']:.1%} a year, {link} active weights {verdict}."}

    # The lead is the portfolio's value against equal weights, at the end of each year
    out["years"] = f"Active weights outperformed in {facts['wins']} of {len(facts['leads'])} years"
    if facts["leads"][-1] > 0:
        out["years"] += " and lead overall"
    elif max(facts["leads"]) > 0:
        out["years"] += ", then lost the lead"
    else:
        out["years"] += " and trail overall"

    detractors = [
        f"{NAMES[stock]} ({'underweight' if WEIGHTS[stock] < BENCH_WEIGHTS[stock] else 'overweight'})"
        for stock, effect in facts["effects"].sort_values().head(3).items()
        if effect < 0
    ]
    first, last = facts["effect_years"]
    if not detractors:
        out["detractors"] = f"No position detracted over {first} and {last}."
    elif len(detractors) == 1:
        out["detractors"] = f"The only detractor over {first} and {last} was {detractors[0]}."
    else:
        out["detractors"] = f"The largest detractors over {first} and {last} were {join_words(detractors)}."

    out["alpha"] = {
        "added significant value": "Alpha is positive and significant against a like-for-like benchmark",
        "reduced returns": "Alpha is negative and significant against a like-for-like benchmark",
        "added no significant value": "Alpha is not significant against a like-for-like benchmark",
    }[verdict]
    out["alpha_text"] = "The equal-weight benchmark holds the same ten stocks, so its alpha measures the choice of weights."
    if facts["ff_low"] > 0 and verdict == "added no significant value":
        out["alpha_text"] = (
            "The Fama-French alpha largely reflects stock selection made with hindsight. Against the same ten "
            "stocks at equal weight, alpha is not statistically different from zero."
        )

    calmer = facts["calmer_than"]
    out["volatility"] = "Portfolio volatility is lower than that of " + (
        "every holding" if calmer == len(STOCKS) else f"{calmer} of the {len(STOCKS)} holdings"
    )
    out["correlation"] = f"Average pairwise correlation is {facts['average_correlation']:.2f}"

    best = facts["best_method"]
    out["forecast"] = f"{METHODS[best][1]} had the lowest forecast error"
    if not METHODS[best][2]:
        out["forecast_text"] = "No model improved on the simple benchmarks over the full test period."
    else:
        gap, without = facts["average_gap"], facts["gap_without_best"]
        out["forecast_text"] = (
            f"It outperformed the naive forecast in {facts['years_better']} of {facts['test_years']} test years, by "
            f"{gap:.2f} percentage points on average. Excluding its best year, the figure is "
            f"{round(without, 2) + 0.0:.2f}"
        )
        # Not robust if one year supplies most of the advantage
        out["forecast_text"] += ", so the result is not robust." if without < gap / 2 else "."
    # A proper minus sign in front of negative numbers, not a hyphen
    return {name: re.sub(r"-(?=\d)", "\u2212", text) for name, text in out.items()}


def collect(prices):
    """Everything the page needs: the chart data, and the facts behind the sentences."""
    returns = daily_returns(prices)
    portfolio = portfolio_returns(returns)
    everything = returns.join(portfolio)
    start, end = prices.index[0], prices.index[-1]

    # Start every line at 1 on the first price day
    growth = pd.concat([pd.DataFrame(1.0, [start], everything.columns), (1 + everything).cumprod()])
    drawdown = growth / growth.cummax() - 1
    years = (end - start).days / 365.25
    yearly = growth.iloc[-1] ** (1 / years) - 1

    # Every second day keeps the page small. The last day and each lowest point always stay
    keep = set(range(0, len(growth), 2)) | {len(growth) - 1}
    keep |= {int(np.argmin(drawdown[name].values)) for name in LINES}
    days = growth.index[sorted(keep)]

    def points(series, digits):
        return [None if pd.isna(v) else round(float(v), digits) for v in series.reindex(days)]

    volatility = everything[LINES].rolling(ROLLING_WINDOW).std() * TRADING_DAYS**0.5 * 100
    betas = [rolling_beta(s, returns["SOXX"], ROLLING_WINDOW) for s in (portfolio, returns["NVDA"])]

    rf = load_factors()
    excess = returns[STOCKS].sub(rf.reindex(returns.index).ffill(), axis=0)
    summary = pd.DataFrame(
        {
            "volatility": annualised_volatility(everything) * 100,
            "beta": beta(everything),
            "sharpe": sharpe_ratio(everything, rf),
            "drawdown": [max_drawdown(everything[c]) * 100 for c in everything],
            "var": historical_var(everything) * 100,
            "es": expected_shortfall(everything) * 100,
            "value": growth.iloc[-1] * 100,
        }
    ).loc[STOCKS + LINES]
    correlation = correlation_matrix(returns)

    # Yearly results, with the weights reset each January
    stock_years = yearly_stock_returns(prices)[STOCKS]
    mine = stock_years @ pd.Series(WEIGHTS)[STOCKS]
    equal = stock_years @ pd.Series(BENCH_WEIGHTS)[STOCKS]
    recent = stock_years.tail(2)
    gaps = pd.Series(WEIGHTS)[STOCKS] - pd.Series(BENCH_WEIGHTS)[STOCKS]
    effects = (recent.sub(recent.mean(axis=1), axis=0) * gaps).sum()

    tests = alpha_tests(returns, portfolio, load_ff_factors())
    ff3, sector, same = tests.values()

    scores = yearly_scores(monthly_table(portfolio))
    errors = scores.mean().sort_values()
    contest = compare_with_rule(scores, "rule_1")
    best = errors.index[0]

    data = {
        "d": [str(day.date()) for day in days],
        "g": [points(growth[n] * 100, 1) for n in LINES],
        "dd": [points(drawdown[n] * 100, 1) for n in LINES],
        "v": [points(volatility[n], 1) for n in LINES],
        "b": [points(b, 2) for b in betas],
        "S": STOCKS,
        "w": [round(WEIGHTS[s] * 100, 2) for s in STOCKS],
        "mu": (excess.mean() * TRADING_DAYS).tolist(),
        "C": (returns[STOCKS].cov() * TRADING_DAYS).round(7).values.tolist(),
        "CE": (excess.cov() * TRADING_DAYS).round(7).values.tolist(),
        "be": summary.loc[STOCKS, "beta"].round(6).tolist(),
        "Y": stock_years.round(6).values.tolist(),
        "y0": int(stock_years.index[0]),
        "corr": correlation.round(2).values.tolist(),
        "T": [[name] + [round(float(v), 7) for v in row] for name, row in summary.iterrows()],
        "ret": [round(float(yearly[n]) * 100, 1) for n in ("PORTFOLIO", "SOXX")],
        "al": [
            [label, *[round(float(t[k]) * 100, 2) for k in ("alpha", "low", "high")]]
            for label, t in zip(("Fama-French three-factor", "Three-factor plus sector", "Equal-weight benchmark"), (ff3, sector, same))
        ],
        "ml": [[METHODS[m][0], round(float(e), 1), int(METHODS[m][2])] for m, e in errors.items()],
    }
    facts = {
        "yearly": float(yearly["PORTFOLIO"]),
        "equal_low": same["low"],
        "equal_high": same["high"],
        "ff_low": ff3["low"],
        "wins": int((mine > equal).sum()),
        "leads": ((1 + mine).cumprod() / (1 + equal).cumprod() - 1).tolist(),
        "effects": effects,
        "effect_years": tuple(int(y) for y in recent.index),
        "calmer_than": int((summary.loc[STOCKS, "volatility"] > summary.loc["PORTFOLIO", "volatility"]).sum()),
        "average_correlation": float(correlation.values[np.triu_indices(len(STOCKS), 1)].mean()),
        "best_method": best,
        "test_years": len(scores),
    }
    if METHODS[best][2]:
        facts["years_better"] = int(contest.loc[best, "years_better"])
        facts["average_gap"] = float(contest.loc[best, "average_gap"])
        facts["gap_without_best"] = float(contest.loc[best, "average_without_best"])

    # A small file for the weekly check: the last seven days, and how far below the peak
    week_ago = growth[:end - pd.Timedelta(days=7)].iloc[-1]
    week = {
        "data_date": str(end.date()),
        "week_from": str(week_ago.name.date()),
        "week_moves_pct": (((growth.iloc[-1] / week_ago) - 1) * 100).round(2).to_dict(),
        "drawdown_now_pct": round(float(drawdown["PORTFOLIO"].iloc[-1]) * 100, 2),
        "drawdown_week_ago_pct": round(float(drawdown["PORTFOLIO"][week_ago.name]) * 100, 2),
    }
    factor_end = load_ff_factors().index.max()
    dates = {"start": f"{start:%B %Y}", "end": f"{end:%B %Y}", "data_date": long_date(end), "factor_end": f"{factor_end:%B %Y}"}
    return data, facts, week, dates


def fill(template, values):
    """Put each value in its gap. Stops with an error if a gap is left over."""
    for name, value in values.items():
        gap = "{{" + name + "}}"
        if gap not in template:
            raise ValueError(f"The template has no gap for {name}")
        template = template.replace(gap, value)
    if "{{" in template:
        raise ValueError("The template still has an empty gap: " + template[template.index("{{"):][:40])
    return template


def main():
    data, facts, week, dates = collect(load_prices())
    sentences = write_sentences(facts)

    # allow_nan=False stops with an error if a missing number would reach the page
    page = fill(
        TEMPLATE_PATH.read_text(encoding="utf-8"),
        {**sentences, **dates, "data": json.dumps(data, separators=(",", ":"), allow_nan=False)},
    )
    SITE_PATH.mkdir(exist_ok=True)
    (SITE_PATH / "index.html").write_text(page, encoding="utf-8")
    week["sentences"] = sentences
    (SITE_PATH / "summary.json").write_text(json.dumps(week, indent=2, allow_nan=False), encoding="utf-8")

    for name, sentence in sentences.items():
        print(f"{name}: {sentence}")
    print("Dashboard written to:", SITE_PATH / "index.html", "with data to", week["data_date"])


if __name__ == "__main__":
    main()
