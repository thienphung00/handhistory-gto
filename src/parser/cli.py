from __future__ import annotations

import argparse
import os
import sys

from .gg import parse_file_to_compact_json, parse_file_to_json, write_json_file


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Parse GG hand history files into JSON.")
    ap.add_argument("input", help="Path to a GG hand history .txt file")
    ap.add_argument(
        "-o",
        "--output",
        help="Output JSON path (default: <input>.json)",
        default=None,
    )
    ap.add_argument(
        "--compact",
        action="store_true",
        help="Emit compact schema (id, hh, s, pos, hero_seat, villain_seat, pf, pf-aggressor, fl)",
    )
    args = ap.parse_args(argv)

    input_path = args.input
    output_path = args.output or f"{input_path}.json"

    obj = parse_file_to_compact_json(input_path) if args.compact else parse_file_to_json(input_path)
    os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
    write_json_file(obj, output_path)

    kept = obj["stats"]["hands_kept"]
    total = obj["stats"]["hands_total"]
    sys.stdout.write(f"Wrote {kept} hands (of {total}) to {output_path}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

