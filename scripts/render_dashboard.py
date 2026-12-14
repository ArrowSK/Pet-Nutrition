"""Offline dashboard generator. Input is a user-provided registry export."""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "pet_nutrition_dashboard", ROOT / "custom_components/pet_nutrition/dashboard.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", required=True, type=Path)
    parser.add_argument("--entry-id", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--title", default="Pet Nutrition")
    parser.add_argument("--control-preview", action="store_true", help="Include read-only controlled-feeding development views")
    args = parser.parse_args()
    source = json.loads(args.registry.read_text(encoding="utf-8"))
    rows = source if isinstance(source, list) else source["data"]["entities"]
    dashboard = module.build_dashboard(
        module.resolve_entities(rows, args.entry_id), title=args.title,
        include_control_preview=args.control_preview)
    # JSON is a YAML-compatible serialization; no third-party dependency.
    # Exclusive creation prevents accidental overwrite of an existing dashboard.
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(dashboard, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main()
