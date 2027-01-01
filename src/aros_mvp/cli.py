import argparse, json
from pathlib import Path
from .engine import run_episode

def main():
    parser = argparse.ArgumentParser(description="Run the AROS simulation-first MVP episode")
    parser.add_argument("--output", default="artifacts/aros-episode.json")
    args = parser.parse_args()
    result = run_episode()
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("AROS episode complete")
    print(json.dumps(result["audit"], indent=2))
    print(f"Evidence report: {path}")
    if not result["audit"]["integrity_pass"]:
        raise SystemExit(2)

if __name__ == "__main__":
    main()
