#!/usr/bin/env python3
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List

from parse_schema_txt import parse_txt_file

SCHEMA_ORDER = ["bra", "bsp", "rca", "ref", "arp", "urs"]

def load_data(input_dir: Path) -> Dict[str, List[dict]]:
    data = {}
    for txt_file in sorted(input_dir.glob("*.txt")):
        data[txt_file.stem] = parse_txt_file(txt_file)
    return data

def group_by_table(rows: List[dict]) -> Dict[str, List[dict]]:
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["table_name"]].append(row)
    return dict(sorted(grouped.items()))

def md_table(headers: List[str], rows: List[List[str]]) -> str:
    out = []
    out.append("|" + "|".join(headers) + "|")
    out.append("|" + "|".join(["---"] * len(headers)) + "|")
    for row in rows:
        out.append("|" + "|".join(str(x) for x in row) + "|")
    return "\n".join(out)

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    data = load_data(Path(args.input_dir))
    lines = []
    lines.append("# Полный отчет по структуре БД для актуализации ЭБ_ПУД_ООИБ")
    lines.append("")
    lines.append("## 1. Состав выгрузки")
    lines.append("")
    summary_rows = []
    for schema in SCHEMA_ORDER:
        rows = data.get(schema, [])
        tables = sorted({r["table_name"] for r in rows})
        summary_rows.append([schema, len(tables), len(rows)])
    lines.append(md_table(["Схема", "Количество таблиц", "Количество колонок"], summary_rows))
    lines.append("")

    for idx, schema in enumerate(SCHEMA_ORDER, start=1):
        rows = data.get(schema, [])
        grouped = group_by_table(rows)
        lines.append(f"## 2.{idx}. Схема `{schema}`")
        lines.append("")
        lines.append("### Перечень таблиц")
        lines.append("")
        table_rows = [[table_name, len(cols)] for table_name, cols in grouped.items()]
        lines.append(md_table(["Таблица", "Колонок"], table_rows))
        lines.append("")
        lines.append("### Статистика по типам данных")
        lines.append("")
        dtype_counter = Counter(r["data_type"] for r in rows)
        dtype_rows = [[k, v] for k, v in sorted(dtype_counter.items(), key=lambda x: (-x[1], x[0]))]
        lines.append(md_table(["Тип данных", "Количество"], dtype_rows))
        lines.append("")
    Path(args.output).write_text("\n".join(lines), encoding="utf-8")
    print(f"[INFO] Wrote {args.output}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())