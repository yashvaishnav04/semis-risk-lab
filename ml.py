import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

# Reuse the functions from risk.py so both scripts calculate returns and volatility the same way
from risk import annualised_volatility, daily_returns, load_prices, markdown_table, portfolio_returns

# Where write_report saves the Markdown report (overwritten on every run)
REPORT_PATH = "ml_report.md"


def monthly_table(returns):
    """One row per month: recent volatility, the month's return and next month's volatility."""
    # A monthly period keeps the year, so January 2016 and January 2017 stay separate
    by_month = returns.groupby(returns.index.to_period("M"))

    table = pd.DataFrame(
        {
            "this_month": by_month.apply(annualised_volatility) * 100,
            # Returns compound (each day builds on the last), so we multiply instead of adding
            "month_return": by_month.apply(lambda days: (1 + days).prod() - 1) * 100,
        }
    )

    # Drop the unfinished month BEFORE shifting, so it never becomes another month's target
    table = table.iloc[:-1]

    # shift(1) looks one row back in time
    table["last_month"] = table["this_month"].shift(1)
    # A rolling window of 3 is this month plus the two before it, so no future data
    table["three_month_average"] = table["this_month"].rolling(3).mean()
    # shift(-1) looks one row ahead: this is what we will later try to forecast
    table["next_month"] = table["this_month"].shift(-1)

    columns = ["this_month", "last_month", "three_month_average", "month_return", "next_month"]
    # The first months lack history and the last one lacks a target
    return table[columns].dropna()


def average_error(actual, predicted):
    """How far the guesses are from what happened, on average, ignoring the sign."""
    gap = predicted - actual
    size = gap.abs()
    return size.mean()


def yearly_scores(table):
    """Average error of each guessing method in each of the last five test years."""
    all_inputs = ["this_month", "last_month", "three_month_average", "month_return"]

    # Computed on the full table so it remembers every earlier month, not only the test year.
    # expanding() only looks backwards, so no future data leaks in
    average_so_far = table["this_month"].expanding().mean()

    # Each split trains on the past and tests on the next 12 months, never the other way round
    splitter = TimeSeriesSplit(n_splits=5, test_size=12)
    rows = []

    for train_rows, test_rows in splitter.split(table):
        train = table.iloc[train_rows]
        test = table.iloc[test_rows]
        actual = test["next_month"]

        # fit only ever sees the training months, so the test year stays unseen
        one_input = LinearRegression()
        one_input.fit(train[["this_month"]], train["next_month"])

        no_brake = LinearRegression()
        no_brake.fit(train[all_inputs], train["next_month"])

        # Ridge penalises big weights, so inputs are scaled first to be penalised fairly.
        # Inside the pipeline, the scaler also learns from the training months only
        ridge = make_pipeline(StandardScaler(), Ridge(alpha=1.0))
        ridge.fit(train[all_inputs], train["next_month"])

        # No scaling needed: trees only ask whether a value is above or below a cut-off
        forest = RandomForestRegressor(
            n_estimators=500,
            # Every final group holds at least 5 months, so a tree cannot memorise single months
            min_samples_leaf=5,
            # Every run gives the same result
            random_state=42,
        )
        forest.fit(train[all_inputs], train["next_month"])

        rows.append(
            {
                "test_starts": test.index[0],
                "one_input": average_error(actual, one_input.predict(test[["this_month"]])),
                "no_brake": average_error(actual, no_brake.predict(test[all_inputs])),
                "ridge": average_error(actual, ridge.predict(test[all_inputs])),
                "forest": average_error(actual, forest.predict(test[all_inputs])),
                # The two rules need no fitting: they are the bar the models have to beat
                "rule_1": average_error(actual, test["this_month"]),
                "rule_2": average_error(actual, average_so_far.iloc[test_rows]),
            }
        )

    return pd.DataFrame(rows).set_index("test_starts")


def compare_with_rule(scores, rule):
    """How each model did against one simple rule, one row per model."""
    rows = []
    for method in ["one_input", "no_brake", "ridge", "forest"]:
        # Rule minus method, so a plus means the method had the smaller error
        gap = scores[rule] - scores[method]
        # idxmax gives the test year of the largest gap, not the gap itself
        best_year = gap.idxmax()

        rows.append(
            {
                "method": method,
                # True counts as 1, so the sum is the number of years with a gap above 0
                "years_better": (gap > 0).sum(),
                "average_gap": gap.mean(),
                "best_year": best_year,
                # Shows how much of the average depends on a single year
                "average_without_best": gap.drop(best_year).mean(),
            }
        )

    return pd.DataFrame(rows).set_index("method")


def write_report(table, scores):
    """Write the contest results to REPORT_PATH, overwriting any old file."""
    # The same inputs as all_inputs in yearly_scores
    inputs = ["this_month", "last_month", "three_month_average", "month_return"]

    # Counted from the data: every row from the first test month onwards is a test row
    test_years = len(scores)
    test_rows = len(table) - table.index.get_loc(scores.index[0])
    months_per_year = test_rows // test_years

    # The settings in these descriptions must match the ones in yearly_scores
    method_rows = [
        ["one_input", "Regression on this_month only"],
        ["no_brake", f"Regression on all {len(inputs)} inputs"],
        ["ridge", f"Ridge regression on all {len(inputs)} inputs, alpha 1.0"],
        ["forest", f"Random forest on all {len(inputs)} inputs, 500 trees, at least 5 months per group"],
        ["rule_1", "Same as this month"],
        ["rule_2", "Average of all months so far"],
    ]
    # Taken from the table above, so the error columns follow the same order
    methods = [row[0] for row in method_rows]

    error_rows = []
    for test_starts, row in scores.iterrows():
        error_rows.append([str(test_starts)] + [f"{row[method]:.1f}" for method in methods])

    # Average the unrounded errors and round only for printing
    averages = scores[methods].mean()
    error_rows.append(["**Average**"] + [f"**{averages[method]:.1f}**" for method in methods])
    lowest = averages.idxmin()

    lines = [
        "# Machine learning report: next-month volatility",
        "",
        "## What is being guessed",
        "",
        "The portfolio's volatility next month, in % a year.",
        "",
        f"There are {len(table)} monthly rows, from {table.index[0]} to {table.index[-1]}.",
        "",
        f"Each method learns only from months before the test year, "
        f"over {test_years} test years of {months_per_year} months.",
        "",
        "Settings were fixed before seeing the results.",
        "",
        "## The methods",
        "",
        markdown_table(["Method", "What it does"], method_rows),
        "",
        f"The {len(inputs)} inputs are {', '.join(inputs)}.",
        "",
        "## Average error, in points (lower is better)",
        "",
        markdown_table(["Test year starts"] + methods, error_rows),
        "",
        # Adding to a monthly period moves it forward that many months
        f"Each row is labelled by the month the inputs come from, and the month being guessed is the next one: "
        f"for {scores.index[0]}, the guessed months are {scores.index[0] + 1} to {scores.index[0] + 12}.",
        "",
        f"Lowest average error: {lowest}.",
    ]

    for rule in ["rule_1", "rule_2"]:
        comparison_rows = []
        for method, result in compare_with_rule(scores, rule).iterrows():
            comparison_rows.append(
                [
                    method,
                    f"{result['years_better']} of {test_years}",
                    # The + in the format shows the sign on positive gaps too
                    f"{result['average_gap']:+.2f}",
                    str(result["best_year"]),
                    f"{result['average_without_best']:+.2f}",
                ]
            )

        headers = [
            "Method",
            "Years better",
            "Average gap (points)",
            "Best year",
            "Average gap without best year (points)",
        ]
        lines += [
            "",
            f"## Compared with {rule}",
            "",
            markdown_table(headers, comparison_rows),
            "",
            f"A plus means the method's error was smaller than {rule}'s; a minus means it was larger.",
        ]

    # Fixed line endings and no run time stamp: the same data gives an identical file
    with open(REPORT_PATH, "w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join(lines) + "\n")
    return REPORT_PATH


def main():
    returns = daily_returns(load_prices())
    table = monthly_table(portfolio_returns(returns))

    print("Number of rows:", len(table))
    print("First 3 rows:")
    print(table.head(3).round(1).to_string())
    print("Last 3 rows:")
    print(table.tail(3).round(1).to_string())

    scores = yearly_scores(table)
    print("\nAverage error in points for each test year (lower is better):")
    print(scores.round(1).to_string())
    print("\nAverage of each column, average error in points (lower is better):")
    # Average first and round last, so rounding does not distort the result
    print(scores.mean().round(1).to_string())

    print("\nReport written to:", write_report(table, scores))


if __name__ == "__main__":
    main()
