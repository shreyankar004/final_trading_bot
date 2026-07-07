# Binance Futures Testnet Trading Bot

A small CLI tool for placing MARKET and LIMIT orders on Binance Futures Testnet (USDT-M).

## Project structure

```
trading_bot/
  bot/
    __init__.py
    client.py         # signed REST calls to Binance Futures Testnet
    orders.py         # order placement logic, sits between client and CLI
    validators.py      # input validation before anything hits the API
    logging_config.py  # rotating file + console logger
  cli.py               # argparse-based CLI entry point
  logs/
    trading_bot.log    # generated on first run
  requirements.txt
  .env.example
  README.md
```

## Setup

1. Register on the Binance Futures Testnet: https://testnet.binancefuture.com
   and generate an API key + secret from the testnet dashboard.

2. Create a virtual environment and install dependencies:

   ```
   python3 -m venv venv
   source venv/bin/activate   # venv\Scripts\activate on Windows
   pip install -r requirements.txt
   ```

3. Copy `.env.example` to `.env` and fill in your credentials:

   ```
   cp .env.example .env
   ```

   ```
   BINANCE_API_KEY=your_testnet_api_key_here
   BINANCE_API_SECRET=your_testnet_api_secret_here
   BINANCE_BASE_URL=https://testnet.binancefuture.com
   ```

   `.env` is git-ignored, credentials never get committed.

## Running it

There are two ways to use this:

### 1. Flag mode (scriptable)

Market order:

```
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01
```

Limit order:

```
python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.01 --price 60000
```

Stop-Limit order (bonus order type):

```
python cli.py --symbol BTCUSDT --side SELL --type STOP --quantity 0.01 --price 59000 --stop-price 59500
```

A STOP order here means Binance's stop-limit type: once the market price
touches `--stop-price`, Binance places a LIMIT order at `--price` on your
behalf. Both `--price` and `--stop-price` are required for `STOP`.

Arguments:

| Flag           | Required            | Notes                              |
|----------------|---------------------|-------------------------------------|
| `--symbol`     | yes                 | e.g. `BTCUSDT`                      |
| `--side`       | yes                 | `BUY` or `SELL`                     |
| `--type`       | yes                 | `MARKET`, `LIMIT`, or `STOP`        |
| `--quantity`   | yes                 | must be > 0                         |
| `--price`      | LIMIT and STOP only | must be > 0                         |
| `--stop-price` | STOP only           | trigger price, must be > 0          |

### 2. Interactive mode (guided, bonus feature)

```
python cli.py --interactive
```

or the short form:

```
python cli.py -i
```

This walks you through each field one at a time with a numbered menu for
side/order type, re-prompts (with the actual validation error shown) if you
enter something invalid instead of just exiting, and shows a final order
summary with a yes/no confirmation before anything is sent to Binance.
Nothing gets submitted until you type `y` at the confirmation prompt.

Both modes share the same validation, order placement, and logging code —
they're just two different front ends onto the same `submit_order()` /
`place_order()` path, so there's no duplicated logic to keep in sync.

The CLI validates all input locally before making any API call. On success it
prints the order request summary, then the response (`orderId`, `status`,
`executedQty`, `avgPrice`). On failure (bad input, API rejection, or a
network problem) it prints a clear failure message and exits with a non-zero
status code. Every request, response, and error is also written to
`logs/trading_bot.log`.

## Assumptions

- Only MARKET and LIMIT orders are in scope, per the core requirements.
  LIMIT orders default to `GTC` (good-till-cancelled) since the task didn't
  specify a time-in-force.
- Quantity/price precision (tick size, lot size) is left to Binance to
  enforce — the testnet API will reject a bad precision with a clear error
  message, and that error is surfaced to the user and logged rather than
  silently retried or auto-rounded.
- Symbols are validated for basic shape (alphanumeric, reasonable length)
  locally; the authoritative check is still Binance's own `LOT_SIZE` /
  `PRICE_FILTER` validation, since exchange filters can change.
- Credentials are read from `.env` only — there's no interactive prompt for
  API keys, since this is meant to be run repeatedly/scripted.

## Logging

Logs go to `logs/trading_bot.log` (rotated at 1MB, 3 backups kept) and also
print to the console at INFO level. Each order attempt logs:

- the outgoing request (endpoint + params, with the signature separate from
  the request body so it's not duplicated in the log)
- the raw response or the API error returned by Binance
- a final line confirming acceptance (`orderId`, `status`, `executedQty`,
  `avgPrice`) or the reason for failure

## Bonus features implemented

**1. Third order type: Stop-Limit (`STOP`).** Added as a first-class option
alongside `MARKET` and `LIMIT`, not bolted on separately — it goes through
the same validation (`bot/validators.py`) and the same logging path
(`bot/orders.py`) as the other two. It requires both `--price` (the limit
price once triggered) and `--stop-price` (the trigger price), and the CLI
will reject the input locally if either is missing before an API call is
even attempted.

**Note on the endpoint used for STOP orders:** Binance changed their API on
2025-12-09 — conditional order types (`STOP`, `STOP_MARKET`,
`TAKE_PROFIT`, etc.) were moved off `POST /fapi/v1/order` onto a new
endpoint, `POST /fapi/v1/algoOrder` (the "Algo Order API"). Sending a STOP
order to the old endpoint now fails with error `-4120`
("Order type not supported for this endpoint..."). This bot calls the new
endpoint for STOP orders (`BinanceFuturesClient.place_algo_order` in
`bot/client.py`) and normalizes the response (`algoId`/`algoStatus`
instead of `orderId`/`status`) so the CLI prints consistently regardless
of order type. `bot/orders.py` handles routing STOP to the algo endpoint
transparently — the CLI doesn't need to know the difference.

**2. Enhanced interactive CLI UX.** `python cli.py --interactive` (or `-i`)
launches a guided wizard: numbered menus for side/order type, one field
prompted at a time, inline validation error messages with re-prompting
instead of exiting on bad input, and a final summary + `y/N` confirmation
before anything is actually sent. Flag mode (`--symbol`/`--side`/etc.) still
works exactly as before for scripting/automation — both modes share the
same underlying `submit_order()` call, so behavior and logging are
identical either way.

## Known limitations

- OCO/TWAP/Grid order types are not implemented (Stop-Limit was chosen as
  the required order-type bonus).
