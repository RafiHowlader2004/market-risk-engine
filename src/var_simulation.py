import argparse
import json
import os
from datetime import date

import numpy as np
import pandas as pd
import psycopg2
from dotenv import load_dotenv


def get_conn():
    load_dotenv()
    return psycopg2.connect(
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
    )


def load_symbols(conn):
    df = pd.read_sql("SELECT symbol FROM mr.assets ORDER BY symbol", conn)
    return df["symbol"].tolist()


def load_prices(conn, symbols):
    sql = """
        SELECT trading_date, symbol, close
        FROM mr.ohlcv_daily
        WHERE symbol = ANY(%s)
        ORDER BY trading_date
    """
    return pd.read_sql(sql, conn, params=(symbols,))


def compute_log_returns(price_df):
    prices = (
        price_df.pivot(index="trading_date", columns="symbol", values="close")
        .sort_index()
    )
    log_returns = np.log(prices / prices.shift(1))
    return log_returns.dropna(how="any")


def parse_weights(weights_str, symbols):
    if not weights_str:
        return np.ones(len(symbols)) / len(symbols)

    weights = np.array([float(x) for x in weights_str.split(",")])
    if len(weights) != len(symbols):
        raise ValueError("Number of weights must match number of symbols")

    total = weights.sum()
    if total == 0:
        raise ValueError("Weights must not sum to zero")

    return weights / total


def monte_carlo_var(log_returns, weights, simulations, confidence, horizon_days, seed=None):
    if seed is not None:
        np.random.seed(seed)

    mu = log_returns.mean().values
    cov = log_returns.cov().values

    mu_h = mu * horizon_days
    cov_h = cov * horizon_days

    sims = np.random.multivariate_normal(mu_h, cov_h, size=simulations)
    simple_returns = np.exp(sims) - 1.0
    portfolio_returns = simple_returns.dot(weights)

    var_return = np.quantile(portfolio_returns, 1 - confidence)
    return var_return


def main():
    parser = argparse.ArgumentParser(description="Monte Carlo VaR simulation")
    parser.add_argument("--confidence", type=float, default=0.95, help="Confidence level")
    parser.add_argument("--horizon", type=int, default=1, help="Horizon in trading days")
    parser.add_argument("--simulations", type=int, default=10000, help="Number of simulations")
    parser.add_argument("--portfolio", type=float, default=100000, help="Portfolio value")
    parser.add_argument("--weights", type=str, default="", help="Comma-separated weights")
    parser.add_argument("--seed", type=int, default=None, help="Random seed for reproducibility")
    args = parser.parse_args()

    conn = get_conn()
    try:
        symbols = load_symbols(conn)
        if not symbols:
            raise RuntimeError("No symbols found in mr.assets")

        price_df = load_prices(conn, symbols)
        if price_df.empty:
            raise RuntimeError("No price data found in mr.ohlcv_daily")

        log_returns = compute_log_returns(price_df)
        if log_returns.empty:
            raise RuntimeError("Not enough data to compute returns")

        weights = parse_weights(args.weights, symbols)
        var_return = monte_carlo_var(
            log_returns,
            weights,
            args.simulations,
            args.confidence,
            args.horizon,
            args.seed,
        )

        asof_date = log_returns.index.max()
        if hasattr(asof_date, "date"):
            asof_date = asof_date.date()
        var_value = float(-var_return * args.portfolio)
        confidence = float(args.confidence)
        portfolio_value = float(args.portfolio)

        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO mr.var_results (
                        asof_date,
                        horizon_days,
                        confidence,
                        portfolio_value,
                        var_value,
                        method,
                        simulation_count,
                        symbols,
                        weights
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb)
                    """,
                    (
                        asof_date,
                        args.horizon,
                        confidence,
                        portfolio_value,
                        var_value,
                        "monte_carlo",
                        args.simulations,
                        json.dumps(symbols),
                        json.dumps(weights.tolist()),
                    ),
                )

        print("VaR simulation complete")
        print(f"As-of date: {asof_date}")
        print(f"Confidence: {args.confidence:.2%}")
        print(f"Horizon: {args.horizon} day(s)")
        print(f"Portfolio value: ${args.portfolio:,.2f}")
        print(f"VaR (loss): ${var_value:,.2f}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
