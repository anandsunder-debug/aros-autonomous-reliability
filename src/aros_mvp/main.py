"""Command line: aros plugins | check | run."""
from __future__ import annotations
import argparse, json, sys, time
from .extension_manager import ExtensionLoadError, available_plugins
from .pipeline import load_pipeline

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aros", description="Observe-only reliability pipeline")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("plugins", help="list installed plugins without loading them")
    for name, text in (("check", "validate a config file and load its plugins"), ("run", "run observe-only cycles")):
        command = commands.add_parser(name, help=text); command.add_argument("--config", required=True)
    command.add_argument("--cycles", type=int, default=1, help="0 runs until stopped")
    command.add_argument("--interval", type=float, default=60.0, help="seconds between cycles")
    args = parser.parse_args(argv)
    if args.command == "plugins":
        for item in available_plugins(): print(f"{item['name']}\t{item['package']}")
        return 0
    try: pipeline = load_pipeline(args.config)
    except (OSError, ValueError, ExtensionLoadError) as exc:
        print(f"error: {exc}", file=sys.stderr); return 2
    if args.command == "check":
        print(json.dumps({"status": "OK", "plugins": pipeline.describe()})); return 0
    if args.cycles < 0 or args.interval < 0: parser.error("--cycles and --interval cannot be negative")
    done, failures = 0, 0
    try:
        while args.cycles == 0 or done < args.cycles:
            if done: time.sleep(args.interval)
            done += 1
            try:
                r = pipeline.run_once()
                print(json.dumps({"cycle_id": r["cycle_id"], "status": r["status"], "ranking": r["ranking"],
                                  "proposed_actions": r["decision"]["proposed_actions"], "normalization": r["normalization"]}), flush=True)
            except Exception as exc:  # recorded as evidence; later cycles may succeed
                failures += 1; print(json.dumps({"status": "FAILED", "error": type(exc).__name__}), flush=True)
                print(f"cycle failed: {exc}", file=sys.stderr, flush=True)  # for the operator; not stored as evidence
    except KeyboardInterrupt: pass
    return 1 if failures else 0

if __name__ == "__main__": sys.exit(main())
