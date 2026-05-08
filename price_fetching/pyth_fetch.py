"""
Pyth Network price feed utilities using the Hermes REST API.

Hermes base URL: https://hermes.pyth.network
API docs: https://docs.pyth.network/price-feeds/api-reference
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

import requests
from pydantic import BaseModel

HERMES_BASE_URL = "https://hermes.pyth.network"


# ---------------------------------------------------------------------------
# Enums & models
# ---------------------------------------------------------------------------

class AssetType(str, Enum):
    CRYPTO = "crypto"
    FX = "fx"
    EQUITY = "equity"
    METAL = "metal"
    RATES = "rates"
    CRYPTO_REDEMPTION_RATE = "crypto_redemption_rate"
    COMMODITIES = "commodities"
    CRYPTO_INDEX = "crypto_index"
    CRYPTO_NAV = "crypto_nav"
    ECO = "eco"
    KALSHI = "kalshi"


class PriceFeedMetadata(BaseModel):
    """Metadata returned by the /v2/price_feeds endpoint."""
    id: str
    attributes: dict


class PriceData(BaseModel):
    """Parsed price entry from Hermes."""
    price: str
    conf: str
    expo: int
    publish_time: int

    @property
    def price_float(self) -> float:
        """Return the human-readable price as a float."""
        return float(self.price) * (10 ** self.expo)

    @property
    def conf_float(self) -> float:
        """Return the confidence interval as a float."""
        return float(self.conf) * (10 ** self.expo)


class PriceUpdate(BaseModel):
    """A single parsed price update from Hermes."""
    id: str
    price: PriceData
    ema_price: PriceData
    metadata: dict


# ---------------------------------------------------------------------------
# API helpers
# ---------------------------------------------------------------------------

def _get(path: str, params: dict | None = None) -> dict:
    """Perform a GET request against Hermes and return the JSON body."""
    url = f"{HERMES_BASE_URL}{path}"
    response = requests.get(url, params=params, timeout=10)
    response.raise_for_status()
    return response.json()


# ---------------------------------------------------------------------------
# Public functions
# ---------------------------------------------------------------------------

def get_price_feeds(
    query: Optional[str] = None,
    asset_type: Optional[AssetType] = None,
) -> list[PriceFeedMetadata]:
    """
    Fetch the list of available Pyth price feeds.

    Args:
        query:      Optional search string to filter feeds by symbol/name
                    (e.g. "BTC", "ETH/USD").
        asset_type: Optional asset class filter (e.g. AssetType.CRYPTO).

    Returns:
        A list of PriceFeedMetadata objects.

    Example:
        >>> feeds = get_price_feeds(query="BTC", asset_type=AssetType.CRYPTO)
        >>> print(feeds[0].id, feeds[0].attributes)
    """
    params: dict = {}
    if query:
        params["query"] = query
    if asset_type:
        params["asset_type"] = asset_type.value

    data = _get("/v2/price_feeds", params=params)
    return [PriceFeedMetadata(**item) for item in data]


def get_current_price(feed_id: str) -> PriceUpdate:
    """
    Fetch the latest price for a single price feed.

    Args:
        feed_id: The hex price feed ID (with or without leading "0x").
                 Full list: https://docs.pyth.network/price-feeds/price-feeds

    Returns:
        A PriceUpdate containing the current price, EMA price, and metadata.

    Example:
        >>> # BTC/USD feed ID
        >>> btc_id = "0xe62df6c8b4a85fe1a67db44dc12de5db330f7ac66b72dc658afedf0f4a415b43"
        >>> update = get_current_price(btc_id)
        >>> print(f"BTC/USD: ${update.price.price_float:,.2f}")
    """
    updates = get_latest_price_updates([feed_id])
    if not updates:
        raise ValueError(f"No price data returned for feed ID: {feed_id}")
    return updates[0]


def get_latest_price_updates(feed_ids: list[str]) -> list[PriceUpdate]:
    """
    Fetch the latest price updates for one or more price feeds in a single
    request.

    Args:
        feed_ids: List of hex price feed IDs (with or without leading "0x").

    Returns:
        A list of PriceUpdate objects, one per requested feed ID.

    Example:
        >>> btc_id = "0xe62df6c8b4a85fe1a67db44dc12de5db330f7ac66b72dc658afedf0f4a415b43"
        >>> eth_id = "0xff61491a931112ddf1bd8147cd1b641375f79f5825126d665480874634fd0ace"
        >>> updates = get_latest_price_updates([btc_id, eth_id])
        >>> for u in updates:
        ...     print(u.id, u.price.price_float)
    """
    if not feed_ids:
        return []

    # Hermes expects repeated `ids[]` query params
    params = [("ids[]", fid) for fid in feed_ids]
    url = f"{HERMES_BASE_URL}/v2/updates/price/latest"
    response = requests.get(url, params=params, timeout=10)
    response.raise_for_status()

    data = response.json()
    parsed = data.get("parsed", [])
    return [PriceUpdate(**item) for item in parsed]
