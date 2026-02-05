import argparse
import os
from datetime import date

import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
import yfinance as yf
from dotenv import load_dotenv

ASSETS = [
    {"symbol": "AAPL", "name": "Apple Inc", "exchange": "NASDAQ", "sector": "Technology", "country": "US"},
    {"symbol": "MSFT", "name": "Microsoft Corp", "exchange": "NASDAQ", "sector": "Technology", "country": "US"},
    {"symbol": "JPM", "name": "JPMorgan Chase & Co", "exchange": "NYSE", "sector": "Financials", "country": "US"},
    {"symbol": "BP.L", "name": "BP plc", "exchange": "LSE", "sector": "Energy", "country": "UK"},
    {"symbol": "HSBA.L", "name": "HSBC Holdings", "exchange": "LSE", "sector": "Financials", "country": "UK"},
    {"symbol": "ULVR.L", "name": "Unilever", "exchange": "LSE", "sector": "Consumer Staples", "country": "UK"},
]


def get_conn():
    load_dotenv()
    return psycopg2.connect(
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
    )


def upsert_assets(conn, assets):
    rows = [
        (a["symbol"], a["name"], a["exchange"], a["sector"], a["country"])
        for a in assets
    ]
    sql = """
        INSERT INTO mr.assets (symbol, name, exchange, sector, country)
        VALUES %s
        ON CONFLICT (symbol) DO UPDATE SET
            name = EXCLUDED.name,
            exchange = EXCLUDED.exchange,
            sector = EXCLUDED.sector,
            country = EXCLUDED.country
    """
    with conn.cursor() as cur:
        execute_values(cur, sql, rows)


def fetch_symbol_data(symbol, start, end):
    df = yf.download(
        symbol,
        start=start,
        end=end,
        auto_adjust=False,
        progress=False,
    )
    if df.empty:
        return pd.DataFrame()

    df = df.rename(columns=str.lower)
    df["symbol"] = symbol
    df["trading_date"] = df.index.date
    df = df.reset_index(drop=True)

    return df[["symbol", "trading_date", "open", "high", "low", "close", "volume"]]


def upsert_ohlcv(conn, df):
    if df.empty:
        return 0

    rows = list(df.itertuples(index=False, name=None))
    sql = """
        INSERT INTO mr.ohlcv_daily (symbol, trading_date, open, high, low, close, volume)
        VALUES %s
        ON CONFLICT (symbol, trading_date) DO UPDATE SET
            open = EXCLUDED.open,
            high = EXCLUDED.high,
            low = EXCLUDED.low,
            close = EXCLUDED.close,
            volume = EXCLUDED.volume
    """
    with conn.cursor() as cur:
        execute_values(cur, sql, rows, page_size=1000)
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description="Fetch OHLCV data and load into PostgreSQL")
    parser.add_argument("--start", default="2018-01-01", help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end", default=None, help="End date (YYYY-MM-DD)")
    args = parser.parse_args()

    symbols = [a["symbol"] for a in ASSETS]

    conn = get_conn()
    total_rows = 0
    try:
        with conn:
            upsert_assets(conn, ASSETS)
            for symbol in symbols:
                df = fetch_symbol_data(symbol, args.start, args.end)
                inserted = upsert_ohlcv(conn, df)
                total_rows += inserted
                print(f"{symbol}: {inserted} rows")
        print(f"Total rows inserted/updated: {total_rows}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
