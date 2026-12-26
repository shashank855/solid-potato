"""Command line entry points for Kite market-data ingestion.

    python -m quant_platform.components.market_data.cli login-url
    python -m quant_platform.components.market_data.cli login --request-token TOKEN
    python -m quant_platform.components.market_data.cli ingest-kite --universe FILE \\
        --start 2024-01-01 --end 2026-12-24
"""

import argparse
import json
import os
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from quant_platform.components.market_data import kite
from quant_platform.components.market_data.calendar import TradingCalendar
from quant_platform.components.market_data.service import RightsError, ingest_batch
from quant_platform.components.market_data.storage import BarStore
from quant_platform.shared.config import get_settings

ENV_FILE = Path(".env")


def _calendar() -> TradingCalendar | None:
    path = get_settings().holidays_file
    return TradingCalendar.from_file(path) if path else None


def _report(manifest: dict) -> int:
    print(json.dumps({k: v for k, v in manifest.items() if k != "issues"}, indent=2))
    for issue in manifest["issues"]:
        print(f"[{issue['severity']}] {issue['code']} {issue['session_date']} {issue['message']}")
    return 1 if manifest["status"] == "rejected" else 0


def _set_env_value(path: Path, key: str, value: str) -> None:
    """Upsert ``key=value`` in a dotenv file, keeping it private to the owner."""

    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines = [ln for ln in lines if not ln.startswith(f"{key}=")] + [f"{key}={value}"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def login_url_command(_: argparse.Namespace) -> int:
    key = get_settings().kite_api_key
    if key is None:
        print("KITE_API_KEY must be set")
        return 2
    print(kite.login_url(key.get_secret_value()))
    print("Log in, then copy request_token=... from the URL Kite redirects you to.")
    return 0


def login_command(args: argparse.Namespace) -> int:
    settings = get_settings()
    if settings.kite_api_key is None or settings.kite_api_secret is None:
        print("KITE_API_KEY and KITE_API_SECRET must be set")
        return 2
    token = kite.exchange_request_token(
        settings.kite_api_key.get_secret_value(),
        settings.kite_api_secret.get_secret_value(),
        args.request_token,
    )
    _set_env_value(ENV_FILE, "KITE_ACCESS_TOKEN", token)
    print(f"Access token written to {ENV_FILE} (valid until Kite's daily expiry).")
    return 0


def ingest_kite(args: argparse.Namespace) -> int:
    settings = get_settings()
    if settings.kite_api_key is None or settings.kite_access_token is None:
        print("KITE_API_KEY and KITE_ACCESS_TOKEN must be set (token expires daily; run login)")
        return 2
    symbols = [s.strip() for s in Path(args.universe).read_text().splitlines() if s.strip()]
    client = kite.KiteReadOnlyClient(
        settings.kite_api_key.get_secret_value(), settings.kite_access_token.get_secret_value()
    )
    batch = kite.fetch_daily_batch(
        client,
        symbols,
        date.fromisoformat(args.start),
        date.fromisoformat(args.end),
        now=lambda: datetime.now(UTC),
    )
    manifest = ingest_batch(
        BarStore(settings.data_dir),
        batch,
        kite.parse_kite_json(batch.content, fetched_at=batch.fetched_at),
        rights=kite.OWNER_RIGHTS,
        adjustment_policy="vendor_adjusted_retroactive",
        calendar=_calendar(),
    )
    return _report(manifest)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="market_data")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("login-url", help="print the Kite login URL").set_defaults(
        func=login_url_command
    )
    login = sub.add_parser("login", help="exchange a request token for today's access token")
    login.add_argument("--request-token", required=True)
    login.set_defaults(func=login_command)

    ingest = sub.add_parser("ingest-kite", help="fetch daily candles from Kite Connect")
    ingest.add_argument("--universe", required=True, help="file with one NSE symbol per line")
    ingest.add_argument("--start", required=True)
    ingest.add_argument("--end", required=True)
    ingest.set_defaults(func=ingest_kite)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except RightsError as exc:
        print(f"refused: {exc}")
        return 3


if __name__ == "__main__":
    sys.exit(main())
