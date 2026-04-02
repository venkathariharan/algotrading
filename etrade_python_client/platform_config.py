"""Platform configuration and helpers for multi-broker trading."""
import configparser
import os
from typing import List, Optional


def get_platform_config() -> configparser.ConfigParser:
    """Load config.ini."""
    config = configparser.ConfigParser()
    path = os.path.join(os.path.dirname(__file__), "config.ini")
    config.read(path)
    return config


def get_enabled_platforms() -> List[str]:
    """Return list of enabled platform names from config."""
    config = get_platform_config()
    try:
        val = config.get("PLATFORMS", "DEFAULT_PLATFORMS", fallback="ibkr,etrade")
        return [p.strip().lower() for p in val.split(",") if p.strip()]
    except (KeyError, configparser.NoSectionError):
        return ["ibkr", "etrade"]


def is_platform_configured(platform: str) -> bool:
    """Check if a platform has required credentials in config."""
    config = get_platform_config()
    platform = platform.lower()
    if platform == "alpaca":
        try:
            key = config.get("ALPACA", "API_KEY", fallback="").strip()
            secret = config.get("ALPACA", "API_SECRET", fallback="").strip()
            return bool(key and secret)
        except configparser.NoSectionError:
            return False
    if platform == "tradier":
        try:
            token = config.get("TRADIER", "ACCESS_TOKEN", fallback="").strip()
            return bool(token)
        except configparser.NoSectionError:
            return False
    if platform == "ibkr":
        return True  # Uses ibkr_config.ini
    if platform == "etrade":
        return True  # Uses config.ini DEFAULT
    return False


def occ_option_symbol(symbol: str, expiry: str, right: str, strike: float) -> str:
    """Build OCC option symbol: ROOT(6) + YYMMDD + C/P + strike(8)."""
    root = symbol.strip().upper().ljust(6)[:6].replace(" ", "")
    yy = str(expiry)[2:4]
    mm = str(expiry)[4:6]
    dd = str(expiry)[6:8]
    strike_str = "%08d" % int(float(strike) * 1000)
    return f"{root}{yy}{mm}{dd}{right.upper()[0]}{strike_str}"
