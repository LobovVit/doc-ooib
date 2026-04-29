#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Dict, List

ROW_RE = re.compile(r'^\|(?P<body>.*)\|$')
DASH_RE = re.compile(r'^\-+$')

def split_pipe_row(line: str) -> List[str]:
    m = ROW_RE.match(line.rstrip())
    if not m:
        return []
    return [part.strip() for part in m.group("body").split('|')]

def is_separator_row(cols: List[str]) -> bool:
    return bool(cols) and all(DASH_RE.match(c or "") for c in cols)

def parse_txt_file(path: Path) -> List[Dict[str, str]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip().startswith("|"):
            continue
        cols = split_pipe_row(line)
        if cols == ["table_name", "column_name", "data_type", "is_nullable", "column_default"]:
            continue
        if is_separator_row(cols):
            continue
        if len(cols) != 5:
            continue
        rows.append({
            "table_name": cols[0],
            "column_name": cols[1],
            "data_type": cols[2],
            "is_nullable": cols[3],
            "column_default": cols[4],
        })
    return rows

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    input_dir = Path(args.input_dir)
    result = {}
    for txt_file in sorted(input_dir.glob("*.txt")):
        result[txt_file.stem] = parse_txt_file(txt_file)

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[INFO] Wrote {out}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())