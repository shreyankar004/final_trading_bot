
from bot.client import BinanceFuturesClient, BinanceAPIError, BinanceNetworkError
from bot.logging_config import get_logger

logger = get_logger(__name__)


def place_order(client: BinanceFuturesClient, symbol: str, side: str, order_type: str, quantity: float, price: float = None, stop_price: float = None) -> dict:
    """
    Places a MARKET, LIMIT, or STOP (stop-limit) order and returns a
    normalized response dict: order_id, status, executed_qty, avg_price.
    Logging of the request/response/error happens here so every call path
    (CLI, tests, whatever) gets the same audit trail.
    """
    summary = {
        "symbol": symbol,
        "side": side,
        "type": order_type,
        "quantity": quantity,
        "price": price,
        "stop_price": stop_price,
    }
    logger.info("Placing order: %s", summary)

    try:
        if order_type == "STOP":
            raw = client.place_algo_order(
                symbol=symbol,
                side=side,
                order_type=order_type,
                quantity=quantity,
                price=price,
                trigger_price=stop_price,
            )
            response = {
                "order_id": raw.get("algoId"),
                "status": raw.get("algoStatus"),
                "executed_qty": raw.get("quantity"),
                "avg_price": None,  # conditional orders haven't executed yet, nothing to average
            }
        else:
            raw = client.place_order(
                symbol=symbol,
                side=side,
                order_type=order_type,
                quantity=quantity,
                price=price,
            )
            response = {
                "order_id": raw.get("orderId"),
                "status": raw.get("status"),
                "executed_qty": raw.get("executedQty"),
                "avg_price": raw.get("avgPrice"),
            }
    except BinanceAPIError as exc:
        logger.error("Order rejected by Binance: %s (code=%s)", exc, exc.code)
        raise
    except BinanceNetworkError as exc:
        logger.error("Order failed due to network issue: %s", exc)
        raise

    logger.info(
        "Order accepted: orderId=%s status=%s executedQty=%s avgPrice=%s",
        response["order_id"],
        response["status"],
        response["executed_qty"],
        response["avg_price"],
    )
    return response
