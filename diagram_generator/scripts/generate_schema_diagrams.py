#!/usr/bin/env python3
from __future__ import annotations

import argparse
import html
import os
import re
import subprocess
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Tuple, Set

DEFAULT_SCHEMAS = ["bra", "bsp", "rca", "ref", "arp", "urs"]
POSTGRES_IMAGE = os.getenv("POSTGRES_IMAGE", "postgres:15")
GRAPHVIZ_IMAGE = os.getenv("GRAPHVIZ_IMAGE", "minidocks/graphviz:2")


def resolve_sql_file(root_dir: Path, filename: str) -> Path:
    candidates = [
        root_dir / "sql" / filename,
        Path(__file__).resolve().parents[1] / "sql" / filename,
        Path.cwd() / "sql" / filename,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    raise FileNotFoundError(
        f"SQL file not found: {filename}. Checked: " + ", ".join(str(c) for c in candidates)
    )


def require_env(name: str, default: str | None = None) -> str:
    value = os.getenv(name, default)
    if value is None or value == "":
        raise RuntimeError(f"Environment variable {name} is required")
    return value


def run_psql(sql_file: Path, schema: str) -> str:
    if not sql_file.is_file():
        raise FileNotFoundError(f"SQL file is not a regular file: {sql_file}")

    pghost = require_env("PGHOST")
    pgport = require_env("PGPORT", "5432")
    pgdb = require_env("PGDATABASE")
    pguser = require_env("PGUSER")
    pgpassword = require_env("PGPASSWORD")

    cmd = [
        "docker", "run", "--rm",
        "-e", f"PGPASSWORD={pgpassword}",
        "-v", f"{sql_file}:/work/query.sql:ro",
        POSTGRES_IMAGE,
        "psql", "-q",
        "-h", pghost,
        "-p", pgport,
        "-U", pguser,
        "-d", pgdb,
        "-v", "ON_ERROR_STOP=1",
        "-v", f"schema_name={schema}",
        "-f", "/work/query.sql",
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"psql failed for schema={schema}: {res.stderr}")
    return res.stdout


def parse_columns_tsv(text: str) -> Dict[str, List[dict]]:
    grouped: Dict[str, List[dict]] = defaultdict(list)
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != 6:
            continue
        grouped[parts[0]].append(
            {
                "column_name": parts[1],
                "data_type": parts[2],
                "is_nullable": parts[3],
                "column_default": parts[4],
                "is_pk": parts[5] == "YES",
            }
        )
    return dict(grouped)


def parse_fks_tsv(text: str) -> List[Tuple[str, str, str, str]]:
    rows: List[Tuple[str, str, str, str]] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != 4:
            continue
        rows.append((parts[0], parts[1], parts[2], parts[3]))
    return rows


def is_technical_table(name: str) -> bool:
    lname = name.lower()
    return (
        lname.startswith("history_")
        or lname.startswith("rms_")
        or lname in {"databasechangelog", "databasechangeloglock", "view_definitions", "example"}
    )


def infer_family_root(table_name: str) -> str:
    m = re.match(r"^(doc_[a-z]+_\d+)", table_name)
    if m:
        return m.group(1)

    m = re.match(r"^(dict_[a-z0-9]+_\d+)", table_name)
    if m:
        return m.group(1)

    return table_name


def table_kind(table_name: str) -> str:
    lname = table_name.lower()
    if is_technical_table(lname):
        return "technical"
    root = infer_family_root(lname)
    if lname == root:
        return "root"
    return "child"


def build_family_groups(
    tables: Dict[str, List[dict]],
    fks: List[Tuple[str, str, str, str]],
) -> Tuple[List[List[str]], List[str], Dict[str, str]]:
    all_tables = sorted(tables.keys())
    technical = [t for t in all_tables if is_technical_table(t)]
    business_tables = [t for t in all_tables if t not in technical]

    groups: Dict[str, List[str]] = defaultdict(list)
    table_to_family: Dict[str, str] = {}

    for t in business_tables:
        root = infer_family_root(t)
        groups[root].append(t)
        table_to_family[t] = root

    fk_by_src = defaultdict(set)
    fk_by_dst = defaultdict(set)
    for src_table, _src_col, dst_table, _dst_col in fks:
        fk_by_src[src_table].add(dst_table)
        fk_by_dst[dst_table].add(src_table)

    normalized_groups: List[List[str]] = []
    used = set()

    for root in sorted(groups.keys()):
        if root in used:
            continue

        members = set(groups[root])

        for child in fk_by_dst.get(root, set()):
            if child in business_tables:
                members.add(child)

        for dst in fk_by_src.get(root, set()):
            if dst in business_tables and infer_family_root(dst) == root:
                members.add(dst)

        ordered_members = sorted(members, key=lambda x: (table_kind(x) != "root", x))

        for m in ordered_members:
            used.add(m)
            table_to_family[m] = root

        normalized_groups.append(ordered_members)

    leftovers = [t for t in business_tables if t not in used]
    for t in leftovers:
        normalized_groups.append([t])
        table_to_family[t] = t

    def family_sort_key(group: List[str]):
        root = group[0]
        if root.startswith("doc_"):
            bucket = 0
        elif root.startswith("dict_"):
            bucket = 1
        else:
            bucket = 2
        return (bucket, len(group) < 2, root)

    normalized_groups.sort(key=family_sort_key)
    return normalized_groups, sorted(technical), table_to_family


def chunked(items: List, size: int) -> List[List]:
    return [items[i:i + size] for i in range(0, len(items), size)]


def table_label(table_name: str, columns: List[dict], max_fields: int) -> str:
    header_color = "#d9ead3" if table_kind(table_name) == "root" else "#fce5cd"
    rows: List[str] = []
    rows.append(f'<TR><TD BGCOLOR="{header_color}" ALIGN="CENTER"><B>{html.escape(table_name)}</B></TD></TR>')
    shown = columns[:max_fields]
    for c in shown:
        prefix = "PK " if c["is_pk"] else ""
        rows.append(f'<TR><TD ALIGN="LEFT">{html.escape(prefix + c["column_name"])}</TD></TR>')
    if len(columns) > max_fields:
        rows.append('<TR><TD ALIGN="CENTER"><I>...</I></TD></TR>')
    return "<<TABLE BORDER='1' CELLBORDER='0' CELLSPACING='0' CELLPADDING='2' WIDTH='165'>" + "".join(rows) + "</TABLE>>"


def technical_table_label(table_name: str, columns: List[dict]) -> str:
    rows: List[str] = []
    rows.append(f'<TR><TD BGCOLOR="#d9e2f3" ALIGN="CENTER"><B>{html.escape(table_name)}</B></TD></TR>')
    shown = columns[:3]
    for c in shown:
        prefix = "PK " if c["is_pk"] else ""
        rows.append(f'<TR><TD ALIGN="LEFT">{html.escape(prefix + c["column_name"])}</TD></TR>')
    if len(columns) > 3:
        rows.append('<TR><TD ALIGN="CENTER"><I>...</I></TD></TR>')
    return "<<TABLE BORDER='1' CELLBORDER='0' CELLSPACING='0' CELLPADDING='2' WIDTH='150'>" + "".join(rows) + "</TABLE>>"


def emit_business_zone(lines: List[str], schema: str, family_groups: List[List[str]], tables: Dict[str, List[dict]]) -> None:
    lines.append('  subgraph cluster_business {')
    lines.append('    label="Бизнес-объекты";')
    lines.append('    color="#6aa84f";')
    lines.append('    style="rounded";')
    lines.append('    penwidth=1.2;')
    lines.append('    margin=10;')

    for family in family_groups:
        for t in family:
            lines.append(f'    "{t}" [label={table_label(t, tables[t], 10)}];')
        rows = chunked(family, 2)
        for row in rows:
            if len(row) > 1:
                lines.append("    { rank=same; " + " ".join(f'"{t}";' for t in row) + " }")
        for i in range(len(rows) - 1):
            lines.append(f'    "{rows[i][0]}" -> "{rows[i+1][0]}" [style=invis, weight=15, minlen=1, constraint=true];')

    families_per_row = 3 if schema == "ref" else 4
    family_rows = chunked(family_groups, families_per_row)

    for row in family_rows:
        anchors = [family[0] for family in row if family]
        if len(anchors) > 1:
            lines.append("    { rank=same; " + " ".join(f'"{a}";' for a in anchors) + " }")

    for i in range(len(family_rows) - 1):
        upper = family_rows[i][0][0]
        lower = family_rows[i + 1][0][0]
        lines.append(f'    "{upper}" -> "{lower}" [style=invis, weight=30, minlen=1, constraint=true];')

    lines.append('  }')


def emit_technical_zone(lines: List[str], technical_tables: List[str], tables: Dict[str, List[dict]]) -> None:
    if not technical_tables:
        return
    lines.append('  subgraph cluster_technical {')
    lines.append('    label="Технические таблицы";')
    lines.append('    color="#3c78d8";')
    lines.append('    style="rounded";')
    lines.append('    penwidth=1.2;')
    lines.append('    margin=10;')
    for t in technical_tables:
        lines.append(f'    "{t}" [label={technical_table_label(t, tables[t])}];')
    rows = chunked(technical_tables, 6)
    for row in rows:
        if len(row) > 1:
            lines.append("    { rank=same; " + " ".join(f'"{t}";' for t in row) + " }")
    for i in range(len(rows) - 1):
        lines.append(f'    "{rows[i][0]}" -> "{rows[i+1][0]}" [style=invis, weight=10, minlen=1, constraint=true];')
    lines.append('  }')


def build_filtered_edges(
    fks: List[Tuple[str, str, str, str]],
    tables: Dict[str, List[dict]],
    table_to_family: Dict[str, str],
) -> List[Tuple[str, str]]:
    seen: Set[Tuple[str, str]] = set()
    result: List[Tuple[str, str]] = []

    for src_table, _src_col, dst_table, _dst_col in fks:
        if src_table not in tables or dst_table not in tables:
            continue

        src_family = table_to_family.get(src_table, src_table)
        dst_family = table_to_family.get(dst_table, dst_table)

        if src_family == dst_family:
            edge = (src_table, dst_table)
        else:
            src_anchor = src_family
            dst_anchor = dst_family
            if src_anchor not in tables or dst_anchor not in tables:
                continue
            edge = (src_anchor, dst_anchor)

        if edge[0] == edge[1]:
            continue

        if edge not in seen:
            seen.add(edge)
            result.append(edge)

    return result


def build_dot_architecture(schema: str, tables: Dict[str, List[dict]], fks: List[Tuple[str, str, str, str]]) -> str:
    family_groups, technical_tables, table_to_family = build_family_groups(tables, fks)
    edges = build_filtered_edges(fks, tables, table_to_family)

    lines: List[str] = []
    lines.append("digraph G {")
    lines.append('  graph [')
    lines.append('    rankdir=TB,')
    lines.append('    splines=line,')
    lines.append('    overlap=false,')
    lines.append('    newrank=true,')
    lines.append('    nodesep=0.08,')
    lines.append('    ranksep=0.16,')
    lines.append('    pad=0.02,')
    lines.append('    margin=0.01,')
    lines.append('    bgcolor="#ffffff",')
    lines.append('    ratio=compress,')
    lines.append('    size="16,10!",')
    lines.append('    labelloc=t,')
    lines.append(f'    label="{schema} — архитектурная схема БД по типам",')
    lines.append('    fontsize=18,')
    lines.append('    fontname="Arial"')
    lines.append('  ];')
    lines.append('  node [shape=plain, fontname="Arial", fontsize=9];')
    lines.append('  edge [color="#9fc5e8", arrowsize=0.45, penwidth=0.7];')

    emit_business_zone(lines, schema, family_groups, tables)
    emit_technical_zone(lines, technical_tables, tables)

    if family_groups and technical_tables:
        lines.append(f'  "{family_groups[0][0]}" -> "{technical_tables[0]}" [style=invis, weight=40, minlen=2, constraint=true];')

    for src_table, dst_table in edges:
        lines.append(f'  "{src_table}" -> "{dst_table}" [constraint=false, color="#9fc5e8"];')

    lines.append("}")
    return "\n".join(lines)


def render_dot(dot_path: Path, output_dir: Path, stem: str) -> None:
    png_file = output_dir / f"{stem}.png"
    png_cmd = [
        "docker", "run", "--rm",
        "-v", f"{dot_path.parent}:/work",
        GRAPHVIZ_IMAGE,
        "dot", "-Gdpi=260", "-Tpng", f"/work/{dot_path.name}", "-o", f"/work/{png_file.name}",
    ]
    print("RUN:", " ".join(png_cmd))
    res = subprocess.run(png_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"graphviz failed for {stem}.png: {res.stderr}")

    svg_file = output_dir / f"{stem}.svg"
    svg_cmd = [
        "docker", "run", "--rm",
        "-v", f"{dot_path.parent}:/work",
        GRAPHVIZ_IMAGE,
        "dot", "-Tsvg", f"/work/{dot_path.name}", "-o", f"/work/{svg_file.name}",
    ]
    print("RUN:", " ".join(svg_cmd))
    res = subprocess.run(svg_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"graphviz failed for {stem}.svg: {res.stderr}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate family-grouped DB diagrams via Docker")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--schemas", nargs="*", default=DEFAULT_SCHEMAS)
    parser.add_argument("--root-dir", default=str(Path(__file__).resolve().parents[1]))
    args = parser.parse_args()

    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    root_dir = Path(args.root_dir).resolve()

    cols_sql = resolve_sql_file(root_dir, "export_columns.tsv.sql")
    fks_sql = resolve_sql_file(root_dir, "export_fks.tsv.sql")

    for schema in args.schemas:
        print(f"[INFO] Building diagram for schema={schema}")
        cols_tsv = run_psql(cols_sql, schema)
        fks_tsv = run_psql(fks_sql, schema)

        tables = parse_columns_tsv(cols_tsv)
        fks = parse_fks_tsv(fks_tsv)

        dot = build_dot_architecture(schema, tables, fks)
        dot_path = output_dir / f"{schema}.dot"
        dot_path.write_text(dot, encoding="utf-8")

        render_dot(dot_path, output_dir, schema)

    print(f"[INFO] Wrote diagrams to {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
