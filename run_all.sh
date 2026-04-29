#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

cd "$ROOT_DIR/docker_exporter"
./scripts/export_schema_columns_docker.sh

cd "$ROOT_DIR/diagram_generator"
python3 scripts/generate_schema_diagrams.py --output-dir output

cd "$ROOT_DIR/docx_generator"
python3 -m pip install python-docx
python3 scripts/update_eb_pud_ooib_docx.py \
  --template "$ROOT_DIR/ЭБ_ПУД_ООИБ.docx" \
  --txt-dir "$ROOT_DIR/docker_exporter/output" \
  --diagrams-dir "$ROOT_DIR/diagram_generator/output" \
  --output "$ROOT_DIR/ЭБ_ПУД_ООИБ_актуализированный.docx"

echo "[INFO] Done: $ROOT_DIR/ЭБ_ПУД_ООИБ_актуализированный.docx"