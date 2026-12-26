# Machine learning report: next-month volatility

## What is being guessed

The portfolio's volatility next month, in % a year.

There are 126 monthly rows, from 2016-03 to 2026-08.

Each method learns only from months before the test year, over 5 test years of 12 months.

Settings were fixed before seeing the results.

## The methods

| Method | What it does |
|---|---|
| one_input | Regression on this_month only |
| no_brake | Regression on all 4 inputs |
| ridge | Ridge regression on all 4 inputs, alpha 1.0 |
| forest | Random forest on all 4 inputs, 500 trees, at least 5 months per group |
| rule_1 | Same as this month |
| rule_2 | Average of all months so far |

The 4 inputs are this_month, last_month, three_month_average, month_return.

## Average error, in points (lower is better)

| Test year starts | one_input | no_brake | ridge | forest | rule_1 | rule_2 |
|---|---|---|---|---|---|---|
| 2021-09 | 7.6 | 8.5 | 8.5 | 6.6 | 5.4 | 12.4 |
| 2022-09 | 8.9 | 8.2 | 8.0 | 9.1 | 10.0 | 8.2 |
| 2023-09 | 5.3 | 6.4 | 6.5 | 6.6 | 5.4 | 7.6 |
| 2024-09 | 10.6 | 9.5 | 9.5 | 9.8 | 13.5 | 9.8 |
| 2025-09 | 4.6 | 7.8 | 7.8 | 8.7 | 5.7 | 6.4 |
| **Average** | **7.4** | **8.1** | **8.0** | **8.1** | **8.0** | **8.9** |

Each row is labelled by the month the inputs come from, and the month being guessed is the next one: for 2021-09, the guessed months are 2021-10 to 2022-09.

Lowest average error: one_input.

## Compared with rule_1

| Method | Years better | Average gap (points) | Best year | Average gap without best year (points) |
|---|---|---|---|---|
| one_input | 4 of 5 | +0.63 | 2024-09 | +0.05 |
| no_brake | 2 of 5 | -0.06 | 2024-09 | -1.07 |
| ridge | 2 of 5 | -0.03 | 2024-09 | -1.05 |
| forest | 2 of 5 | -0.14 | 2024-09 | -1.11 |

A plus means the method's error was smaller than rule_1's; a minus means it was larger.

## Compared with rule_2

| Method | Years better | Average gap (points) | Best year | Average gap without best year (points) |
|---|---|---|---|---|
| one_input | 3 of 5 | +1.48 | 2021-09 | +0.65 |
| no_brake | 4 of 5 | +0.79 | 2021-09 | +0.02 |
| ridge | 4 of 5 | +0.83 | 2021-09 | +0.07 |
| forest | 3 of 5 | +0.72 | 2021-09 | -0.53 |

A plus means the method's error was smaller than rule_2's; a minus means it was larger.
