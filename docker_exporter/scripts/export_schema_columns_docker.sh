#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SQL_FILE="$ROOT_DIR/sql/export_schema_columns.sql"
OUT_DIR="${OUT_DIR:-$ROOT_DIR/output}"
POSTGRES_IMAGE="${POSTGRES_IMAGE:-postgres:15}"

mkdir -p "$OUT_DIR"

if ! command -v docker >/dev/null 2>&1; then
  echo "[ERROR] docker not found in PATH" >&2
  exit 1
fi

: "${PGHOST:?PGHOST is required}"
: "${PGPORT:=5432}"
: "${PGDATABASE:?PGDATABASE is required}"
: "${PGUSER:?PGUSER is required}"
: "${PGPASSWORD:?PGPASSWORD is required}"

if [ "$#" -gt 0 ]; then
  SCHEMAS=("$@")
else
  SCHEMAS=(bra bsp rca ref arp urs)
fi

echo "[INFO] Output directory: $OUT_DIR"
echo "[INFO] Schemas: ${SCHEMAS[*]}"

for schema in "${SCHEMAS[@]}"; do
  echo "[INFO] Exporting schema: $schema"
  docker run --rm \
    -e PGPASSWORD="$PGPASSWORD" \
    -v "$SQL_FILE:/work/export_schema_columns.sql:ro" \
    "$POSTGRES_IMAGE" \
    psql -q \
      -h "$PGHOST" \
      -p "$PGPORT" \
      -U "$PGUSER" \
      -d "$PGDATABASE" \
      -v ON_ERROR_STOP=1 \
      -v "schema_name=$schema" \
      -f /work/export_schema_columns.sql \
    > "$OUT_DIR/${schema}.txt"
done

echo "[INFO] Done"