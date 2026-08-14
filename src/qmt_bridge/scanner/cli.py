"""Command-line entry point for the standalone Ubuntu market scanner."""

from __future__ import annotations

import argparse
import json
import logging
from dataclasses import replace

from qmt_bridge.public_market import TencentMarketClient

from .config import load_scanner_config
from .engine import MarketScanner
from .storage import ScannerStore


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="qmt-scanner",
        description="Read-only Ubuntu market scanner (never places orders)",
    )
    parser.add_argument(
        "--config",
        default="config/market_scanner.json",
        help="Scanner JSON path (default: config/market_scanner.json)",
    )
    parser.add_argument("--once", action="store_true", help="Run once and exit")
    parser.add_argument("--interval", type=int, help="Override scan interval in seconds")
    parser.add_argument("--database", help="Override SQLite path")
    parser.add_argument("--timeout", type=float, default=10.0, help="Market API timeout")
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
    )
    config = load_scanner_config(args.config)
    if args.interval is not None:
        config = replace(config, interval_seconds=args.interval)
    if args.database:
        config = replace(config, database=args.database)

    client = TencentMarketClient(timeout=args.timeout)
    scanner = MarketScanner(client, config, ScannerStore(config.database))
    if args.once:
        run = scanner.scan_once()
        print(json.dumps(run.as_dict(), ensure_ascii=False, indent=2))
        return
    try:
        scanner.run_forever()
    except KeyboardInterrupt:
        logging.getLogger("qmt_bridge.scanner").info("scanner stopped")


if __name__ == "__main__":
    main()
