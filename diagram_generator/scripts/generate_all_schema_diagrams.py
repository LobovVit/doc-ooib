#!/usr/bin/env python3
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_SCHEMAS = ["bra", "bsp", "rca", "ref", "arp", "urs"]


def run_cmd(cmd: list[str], cwd: Path) -> None:
    print("RUN:", " ".join(cmd))
    res = subprocess.run(cmd, cwd=str(cwd))
    if res.returncode != 0:
        raise RuntimeError(f"Command failed with exit code {res.returncode}: {' '.join(cmd)}")


def copy_outputs(src_dir: Path, dst_dir: Path, suffix: str, schemas: list[str]) -> None:
    dst_dir.mkdir(parents=True, exist_ok=True)
    for schema in schemas:
        for ext in ("png", "svg", "dot"):
            src = src_dir / f"{schema}.{ext}"
            if src.exists():
                shutil.copy2(src, dst_dir / f"{schema}__{suffix}.{ext}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Запуск двух генераторов схем и сбор результатов в один каталог"
    )
    parser.add_argument("--output-dir", required=True, help="Итоговый каталог с объединенными результатами")
    parser.add_argument("--schemas", nargs="*", default=DEFAULT_SCHEMAS, help="Список схем")
    args = parser.parse_args()

    root_dir = Path(__file__).resolve().parents[1]
    scripts_dir = root_dir / "scripts"

    gen_objects = scripts_dir / "generate_schema_diagrams_2.py"
    gen_types = scripts_dir / "generate_schema_diagrams.py"

    if not gen_objects.exists():
        raise FileNotFoundError(f"Not found: {gen_objects}")
    if not gen_types.exists():
        raise FileNotFoundError(f"Not found: {gen_types}")

    tmp_objects = root_dir / "_tmp_output_objects"
    tmp_types = root_dir / "_tmp_output_types"
    output_dir = Path(args.output_dir).resolve()

    if tmp_objects.exists():
        shutil.rmtree(tmp_objects)
    if tmp_types.exists():
        shutil.rmtree(tmp_types)
    output_dir.mkdir(parents=True, exist_ok=True)

    run_cmd(
        [
            sys.executable,
            str(gen_objects),
            "--output-dir",
            str(tmp_objects),
            "--schemas",
            *args.schemas,
        ],
        cwd=root_dir,
    )

    run_cmd(
        [
            sys.executable,
            str(gen_types),
            "--output-dir",
            str(tmp_types),
            "--schemas",
            *args.schemas,
        ],
        cwd=root_dir,
    )

    copy_outputs(tmp_objects, output_dir, "objects", args.schemas)
    copy_outputs(tmp_types, output_dir, "types", args.schemas)

    print(f"[INFO] Combined output written to: {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
