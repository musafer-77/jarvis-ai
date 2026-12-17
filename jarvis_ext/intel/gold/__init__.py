"""Gold intelligence context sections."""

from jarvis_ext.intel.gold.cb_reserves import (
    CbReservesProvider,
    ImfIrfclProvider,
    apply_staleness,
    error_cb_reserves,
    parse_irfcl_payload,
)
from jarvis_ext.intel.gold.cross_currency import (
    CrossCurrencyProvider,
    EcbFxProvider,
    EcbFxSnapshot,
    FxRatePoint,
    GoldCrossCurrencyProvider,
    apply_cross_currency_staleness,
    build_cross_currency_provider,
    convert_gold_price,
    error_cross_currency,
    pair_orientation,
    parse_ecb_csv,
)
from jarvis_ext.intel.gold.drivers import (
    DriversProvider,
    MarketDriversProvider,
    build_drivers_provider,
    error_drivers,
    pearson_correlation,
)
from jarvis_ext.intel.gold.format import render_gold_text
from jarvis_ext.intel.gold.service import (
    MISSING_CB_WARNING,
    MISSING_CROSS_WARNING,
    MISSING_DRIVERS_WARNING,
    GoldContextService,
)

__all__ = [
    "CbReservesProvider",
    "CrossCurrencyProvider",
    "DriversProvider",
    "EcbFxProvider",
    "EcbFxSnapshot",
    "FxRatePoint",
    "GoldContextService",
    "GoldCrossCurrencyProvider",
    "ImfIrfclProvider",
    "MISSING_CB_WARNING",
    "MISSING_CROSS_WARNING",
    "MISSING_DRIVERS_WARNING",
    "MarketDriversProvider",
    "apply_cross_currency_staleness",
    "apply_staleness",
    "build_cross_currency_provider",
    "build_drivers_provider",
    "convert_gold_price",
    "error_cb_reserves",
    "error_cross_currency",
    "error_drivers",
    "pair_orientation",
    "parse_ecb_csv",
    "parse_irfcl_payload",
    "pearson_correlation",
    "render_gold_text",
]
