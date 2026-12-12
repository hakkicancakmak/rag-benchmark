"""Command-line interface for running and inspecting the 7-way RAG benchmark."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import BenchmarkConfig
from .local_runner import format_local_markdown_summary, run_local_benchmark, save_local_results
from .runner import ALL_METHOD_NAMES, format_markdown_summary, run_benchmark, save_results


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rag-bench",
        description="Reproducible 7-way RAG architecture benchmark on a bilingual TR+EN technical corpus.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Run the benchmark and save JSON + Markdown reports.")
    run_p.add_argument(
        "--methods",
        nargs="+",
        choices=ALL_METHOD_NAMES,
        default=None,
        help="Subset of methods to run (default: all 7).",
    )
    run_p.add_argument(
        "--offline",
        action="store_true",
        help="Run only local zero-API baseline (BM25).",
    )
    run_p.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Directory to write benchmark-results.json and SUMMARY.md.",
    )

    local_p = sub.add_parser(
        "local",
        help="Run local open-source embedding + cross-encoder benchmark (Qwen3-Embedding, BGE-M3, bge-reranker-v2-m3).",
    )
    local_p.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Directory to write local-benchmark-results.json and LOCAL_SUMMARY.md.",
    )

    rep_p = sub.add_parser("report", help="Print Markdown summary from an existing results JSON.")
    rep_p.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Path to benchmark-results.json.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config = BenchmarkConfig.from_env()

    if args.command == "run":
        payload = run_benchmark(
            config=config,
            selected_methods=args.methods,
            offline=args.offline,
            verbose=True,
        )
        out_dir = args.out_dir or config.results_dir
        json_path, md_path = save_results(payload, out_dir)
        print(f"\n[rag-bench] Saved JSON: {json_path}")
        print(f"[rag-bench] Saved Markdown: {md_path}\n")
        print(format_markdown_summary(payload))
        return 0

    if args.command == "local":
        payload = run_local_benchmark(config=config, verbose=True)
        out_dir = args.out_dir or config.results_dir
        json_path, md_path = save_local_results(payload, out_dir)
        print(f"\n[rag-bench:local] Saved JSON: {json_path}")
        print(f"[rag-bench:local] Saved Markdown: {md_path}\n")
        print(format_local_markdown_summary(payload))
        return 0

    if args.command == "report":
        in_path = args.input or (config.results_dir / "benchmark-results.json")
        if not in_path.exists():
            print(f"Results file not found: {in_path}", file=sys.stderr)
            return 1
        payload = json.loads(in_path.read_text(encoding="utf-8"))
        print(format_markdown_summary(payload))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
