
VALID_SIDES = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP"}


class ValidationError(Exception):
    """Raised when CLI input fails validation before hitting the API."""


def validate_symbol(symbol: str) -> str:
    symbol = symbol.strip().upper()
    if not symbol.isalnum():
        raise ValidationError(f"Symbol '{symbol}' looks invalid, expected something like BTCUSDT")
    if len(symbol) < 5:
        raise ValidationError(f"Symbol '{symbol}' is too short to be a valid futures pair")
    return symbol


def validate_side(side: str) -> str:
    side = side.strip().upper()
    if side not in VALID_SIDES:
        raise ValidationError(f"Side must be one of {sorted(VALID_SIDES)}, got '{side}'")
    return side


def validate_order_type(order_type: str) -> str:
    order_type = order_type.strip().upper()
    if order_type not in VALID_ORDER_TYPES:
        raise ValidationError(f"Order type must be one of {sorted(VALID_ORDER_TYPES)}, got '{order_type}'")
    return order_type


def validate_quantity(quantity) -> float:
    try:
        quantity = float(quantity)
    except (TypeError, ValueError):
        raise ValidationError(f"Quantity must be a number, got '{quantity}'")

    if quantity <= 0:
        raise ValidationError("Quantity must be greater than 0")
    return quantity


def validate_price(price, order_type: str):
    if order_type == "MARKET":
        # price is ignored for market orders, no need to enforce it
        return None

    if price is None:
        raise ValidationError(f"Price is required for {order_type} orders")

    try:
        price = float(price)
    except (TypeError, ValueError):
        raise ValidationError(f"Price must be a number, got '{price}'")

    if price <= 0:
        raise ValidationError("Price must be greater than 0")
    return price


def validate_stop_price(stop_price, order_type: str):
    """Only STOP orders need a stopPrice, the trigger price for the order."""
    if order_type != "STOP":
        return None

    if stop_price is None:
        raise ValidationError("Stop price is required for STOP orders")

    try:
        stop_price = float(stop_price)
    except (TypeError, ValueError):
        raise ValidationError(f"Stop price must be a number, got '{stop_price}'")

    if stop_price <= 0:
        raise ValidationError("Stop price must be greater than 0")
    return stop_price


def validate_order_input(symbol: str, side: str, order_type: str, quantity, price=None, stop_price=None) -> dict:
    """Runs all field validations and returns a clean, normalized dict."""
    clean_symbol = validate_symbol(symbol)
    clean_side = validate_side(side)
    clean_type = validate_order_type(order_type)
    clean_qty = validate_quantity(quantity)
    clean_price = validate_price(price, clean_type)
    clean_stop_price = validate_stop_price(stop_price, clean_type)

    return {
        "symbol": clean_symbol,
        "side": clean_side,
        "order_type": clean_type,
        "quantity": clean_qty,
        "price": clean_price,
        "stop_price": clean_stop_price,
    }
