"""Copy a validated model evaluation report into the tracked dashboard reports folder.

Only JSON metrics are copied. Datasets, source code, feature caches and model
weights stay out of the web deployment.
"""
import argparse
import json
from pathlib import Path

from benchmark_reporting import _evaluation, EVALUATION_REPORTS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", required=True, help="Path to a training run's model.json")
    parser.add_argument("--name", required=True, help="Published report filename, for example java-pilot.json")
    args = parser.parse_args()
    source = Path(args.artifact).resolve()
    target_name = Path(args.name).name
    if not target_name.endswith(".json") or target_name != args.name:
        raise SystemExit("--name must be a plain .json filename")
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Cannot read evaluation artifact: {exc}") from None
    if not isinstance(data, dict) or not any(_evaluation(split, data) for split in ("validation", "test")):
        raise SystemExit("Artifact has no valid labelled validation or test metrics")
    EVALUATION_REPORTS.mkdir(exist_ok=True)
    target = EVALUATION_REPORTS / target_name
    if target.exists():
        raise SystemExit(f"Refusing to overwrite {target}; choose a new report name")
    target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"Published metrics-only report: {target}")


if __name__ == "__main__":
    main()
