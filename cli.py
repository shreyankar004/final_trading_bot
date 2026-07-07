
import argparse
import os
import sys

from dotenv import load_dotenv

from bot.client import BinanceFuturesClient, BinanceAPIError, BinanceNetworkError
from bot.orders import place_order
from bot.validators import validate_order_input, ValidationError
from bot.logging_config import get_logger

logger = get_logger(__name__)

DEFAULT_BASE_URL = "https://testnet.binancefuture.com"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Place MARKET, LIMIT, or STOP orders on Binance Futures Testnet (USDT-M)."
    )
    parser.add_argument("--interactive", "-i", action="store_true", help="Run the guided, menu-driven wizard instead of using flags")
    parser.add_argument("--symbol", required=False, help="Trading pair, e.g. BTCUSDT")
    parser.add_argument("--side", required=False, choices=["BUY", "SELL", "buy", "sell"], help="Order side")
    parser.add_argument(
        "--type", required=False, dest="order_type",
        choices=["MARKET", "LIMIT", "STOP", "market", "limit", "stop"],
        help="Order type",
    )
    parser.add_argument("--quantity", required=False, help="Order quantity")
    parser.add_argument("--price", required=False, default=None, help="Limit price (required for LIMIT and STOP orders)")
    parser.add_argument("--stop-price", required=False, default=None, dest="stop_price", help="Trigger price (required for STOP orders)")
    return parser


def print_summary(order: dict):
    print("\nOrder request:")
    print(f"  Symbol:   {order['symbol']}")
    print(f"  Side:     {order['side']}")
    print(f"  Type:     {order['order_type']}")
    print(f"  Quantity: {order['quantity']}")
    if order["order_type"] in ("LIMIT", "STOP"):
        print(f"  Price:    {order['price']}")
    if order["order_type"] == "STOP":
        print(f"  Stop price: {order['stop_price']}")


def print_response(response: dict):
    print("\nOrder response:")
    print(f"  orderId:     {response.get('order_id')}")
    print(f"  status:      {response.get('status')}")
    print(f"  executedQty: {response.get('executed_qty')}")
    print(f"  avgPrice:    {response.get('avg_price')}")


def submit_order(client: BinanceFuturesClient, order: dict) -> bool:
    """Shared by both flag mode and interactive mode. Returns True on success."""
    print_summary(order)

    try:
        response = place_order(
            client,
            symbol=order["symbol"],
            side=order["side"],
            order_type=order["order_type"],
            quantity=order["quantity"],
            price=order["price"],
            stop_price=order["stop_price"],
        )
    except BinanceAPIError as exc:
        print(f"\nOrder FAILED: Binance rejected the request ({exc})")
        return False
    except BinanceNetworkError as exc:
        print(f"\nOrder FAILED: network error ({exc})")
        return False
    except Exception as exc:  # last-resort catch, so the CLI never crashes with a raw traceback
        logger.exception("Unexpected error while placing order")
        print(f"\nOrder FAILED: unexpected error ({exc})")
        return False

    print_response(response)
    print("\nOrder placed successfully.")
    return True


# ---------------------------------------------------------------------------
# Interactive wizard
# ---------------------------------------------------------------------------

def prompt_choice(label: str, options: list) -> str:
    """Numbered menu, re-prompts until the user picks a valid number."""
    while True:
        print(f"\n{label}")
        for i, opt in enumerate(options, start=1):
            print(f"  {i}) {opt}")
        raw = input(f"Enter 1-{len(options)}: ").strip()
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1]
        print(f"  -> '{raw}' isn't a valid choice, pick a number from the list above.")


def prompt_field(label: str, validator_fn, *validator_args):
    """
    Asks for a value and re-prompts on failure, showing the validator's
    own error message rather than a generic one, so it's obvious what
    needs fixing.
    """
    while True:
        raw = input(f"{label}: ").strip()
        try:
            return validator_fn(raw, *validator_args)
        except ValidationError as exc:
            print(f"  -> {exc}")


def run_interactive() -> dict:
    from bot.validators import (
        validate_symbol,
        validate_quantity,
        validate_price,
        validate_stop_price,
    )

    print("=== Binance Futures Testnet Trading Bot ===")
    print("Follow the prompts below. You can press Ctrl+C at any point to cancel.\n")

    symbol = prompt_field("Symbol (e.g. BTCUSDT)", validate_symbol)
    side = prompt_choice("Side:", ["BUY", "SELL"])
    order_type = prompt_choice("Order type:", ["MARKET", "LIMIT", "STOP"])
    quantity = prompt_field("Quantity", validate_quantity)

    price = None
    stop_price = None
    if order_type in ("LIMIT", "STOP"):
        price = prompt_field("Price", validate_price, order_type)
    if order_type == "STOP":
        stop_price = prompt_field("Stop price (trigger price)", validate_stop_price, order_type)

    order = {
        "symbol": symbol,
        "side": side,
        "order_type": order_type,
        "quantity": quantity,
        "price": price,
        "stop_price": stop_price,
    }

    print_summary(order)
    confirm = input("\nSend this order? [y/N]: ").strip().lower()
    if confirm != "y":
        print("Cancelled, nothing was sent.")
        sys.exit(0)

    return order


def main():
    load_dotenv()

    api_key = os.getenv("BINANCE_API_KEY")
    api_secret = os.getenv("BINANCE_API_SECRET")
    base_url = os.getenv("BINANCE_BASE_URL", DEFAULT_BASE_URL)

    if not api_key or not api_secret:
        print("Missing BINANCE_API_KEY / BINANCE_API_SECRET. Check your .env file.")
        sys.exit(1)

    args = build_parser().parse_args()
    client = BinanceFuturesClient(api_key=api_key, api_secret=api_secret, base_url=base_url)

    if args.interactive:
        try:
            order = run_interactive()
        except KeyboardInterrupt:
            print("\nCancelled, nothing was sent.")
            sys.exit(0)
        success = submit_order(client, order)
        sys.exit(0 if success else 1)

    # Flag mode: symbol/side/type/quantity are required here (not at the
    # parser level) so --interactive can still be used without them.
    missing = [
        flag for flag, val in [
            ("--symbol", args.symbol), ("--side", args.side),
            ("--type", args.order_type), ("--quantity", args.quantity),
        ] if not val
    ]
    if missing:
        print(f"Missing required argument(s): {', '.join(missing)}")
        print("Either provide all order flags, or run with --interactive for a guided prompt.")
        sys.exit(1)

    try:
        order = validate_order_input(
            symbol=args.symbol,
            side=args.side,
            order_type=args.order_type,
            quantity=args.quantity,
            price=args.price,
            stop_price=args.stop_price,
        )
    except ValidationError as exc:
        print(f"Invalid input: {exc}")
        sys.exit(1)

    success = submit_order(client, order)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
