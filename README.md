# Market Risk Engine

Cross-market volatility and risk analytics pipeline for FTSE 100 and S&P 500.

This project pulls daily OHLCV data with Python and loads it into PostgreSQL.

## Setup

1. Create and activate the virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Ensure PostgreSQL is running and the `market_risk` database exists.

## Load sample data

```bash
python src/fetch_load.py --start 2018-01-01
```

Edit the `ASSETS` list in `src/fetch_load.py` to add more tickers.
