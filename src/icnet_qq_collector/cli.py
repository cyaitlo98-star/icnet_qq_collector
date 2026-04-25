from __future__ import annotations

import argparse
import logging
import sys

from .config import load_runtime_config



def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ICNET company and QQ collector")
    parser.add_argument("command", choices=["inspect"], help="Command to execute")
    parser.add_argument(
        "--mode",
        default="visual",
        choices=["visual", "drission"],
        help="Execution mode. visual uses the current foreground Chrome window; drission attaches to an existing logged-in Chrome debug session.",
    )
    parser.add_argument("--part-no", required=True, help="Part number to search")
    parser.add_argument("--max-pages", type=int, default=0, help="Optional upper bound on pages to collect. Omit or use 0 to auto-detect the last page.")
    parser.add_argument("--max-rows", type=int, default=3, help="Maximum rows to probe on each page")
    parser.add_argument(
        "--chrome-debug-address",
        help="Attach DrissionPage to an existing Chrome debug address such as 127.0.0.1:9222",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level",
    )
    return parser



def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    config = load_runtime_config(
        chrome_debug_address=args.chrome_debug_address,
        max_pages=args.max_pages,
        max_rows=args.max_rows,
    )
    if args.mode == "visual":
        from .visual_pipeline import VisualCollectorPipeline

        pipeline = VisualCollectorPipeline(config)
    else:
        from .pipeline import CollectorPipeline

        pipeline = CollectorPipeline(config)
    result = pipeline.run(part_no=args.part_no, export=True)
    logging.info("Collected %s records", len(result.records))
    if result.csv_path:
        logging.info("CSV: %s", result.csv_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
