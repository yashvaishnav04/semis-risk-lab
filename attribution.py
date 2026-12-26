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

if __name__ == "__main__":
    port_weights = {"A": 0.60, "B": 0.40}
    bench_weights = {"A": 0.50, "B": 0.50}
    port_returns = {"A": 0.08, "B": 0.03}
    bench_returns = {"A": 0.07, "B": 0.03}
    print(brinson_effects(port_weights, bench_weights, port_returns, bench_returns))