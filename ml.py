import pandas as pd

# Reuse the functions from risk.py so both scripts calculate returns and volatility the same way
from risk import annualised_volatility, daily_returns, load_prices, portfolio_returns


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


def main():
    returns = daily_returns(load_prices())
    table = monthly_table(portfolio_returns(returns))

    print("Number of rows:", len(table))
    print("First 3 rows:")
    print(table.head(3).round(1).to_string())
    print("Last 3 rows:")
    print(table.tail(3).round(1).to_string())


if __name__ == "__main__":
    main()
