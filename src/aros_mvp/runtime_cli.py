"""Run a safe AROS v0.12 observe-only runtime cycle."""
import argparse, json
from pathlib import Path
from .runtime import AROSRuntime, RuntimeStore
from .core import NodeSignal

def main():
    parser=argparse.ArgumentParser(description="AROS v0.12 runtime foundation demo")
    parser.add_argument("--database",default="artifacts/aros-runtime.db")
    parser.add_argument("--output",default="artifacts/aros-runtime-cycle.json")
    args=parser.parse_args()
    nodes=[NodeSignal("db-a","database",.62,130,.012,35),
           NodeSignal("worker-a","worker",.48,110,.008,24),
           NodeSignal("api-a","api",.18,75,.002,8)]
    runtime=AROSRuntime(RuntimeStore(args.database))
    result=runtime.run_cycle(nodes,[("db-a","worker-a"),("worker-a","api-a")])
    path=Path(args.output); path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"cycle_id":result["cycle_id"],"status":result["status"],
                      "decision":result["decision"]["status"],
                      "verification":result["verification"]["status"],
                      "production_actuation":result["production_actuation"],
                      "output":str(path)}))
if __name__=="__main__": main()
