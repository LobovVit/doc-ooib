#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List

from docx import Document
from docx.shared import Inches
from docx.oxml import OxmlElement

TXT_HEADER = ["table_name", "column_name", "data_type", "is_nullable", "column_default"]
HEADER_ROW = ["Наименование объекта БД", "Тип объекта"]


def load_mapping(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def split_pipe_row(line: str) -> List[str]:
    line = line.rstrip()
    if not (line.startswith("|") and line.endswith("|")):
        return []
    return [p.strip() for p in line[1:-1].split("|")]


def parse_txt_file(path: Path) -> List[dict]:
    rows = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip().startswith("|"):
            continue
        cols = split_pipe_row(raw)
        if cols == TXT_HEADER:
            continue
        if cols and all(c and set(c) <= {"-"} for c in cols):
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


def load_tables_from_txt_dir(txt_dir: Path, mapping: dict) -> Dict[str, List[str]]:
    result = {}
    for schema in mapping:
        f = txt_dir / f"{schema}.txt"
        if f.exists():
            rows = parse_txt_file(f)
            result[schema] = sorted({r["table_name"] for r in rows})
    return result


def normalize(s: str) -> str:
    return " ".join((s or "").replace("\xa0", " ").split()).strip()


def replace_paragraph_text(paragraph, new_text: str) -> None:
    if not paragraph.runs:
        paragraph.text = new_text
        return
    paragraph.runs[0].text = new_text
    for run in paragraph.runs[1:]:
        run.text = ""


def clear_table_rows_keep_header(table) -> None:
    while len(table.rows) > 1:
        tbl = table._tbl
        tbl.remove(tbl.tr_lst[-1])


def fill_object_table(table, names: List[str]) -> None:
    clear_table_rows_keep_header(table)
    for name in names:
        row = table.add_row()
        row.cells[0].text = name
        row.cells[1].text = "Таблица"


def update_component_mentions(doc: Document) -> None:
    replacements = {
        "Атрибутивный состав таблиц компонента «Анализатор платежей» приведен в файле «rca.txt» в Приложении 1 к настоящему документу.":
        "Атрибутивный состав таблиц компонента «Анализатор платежей» приведен в файле «bsp.txt» в Приложении 1 к настоящему документу.",
        "Атрибутивный состав таблиц компонента «Распределение бюджетных средств» приведен в файле «bsp.txt» в Приложении 1 к настоящему документу.":
        "Атрибутивный состав таблиц компонента «Распределение бюджетных средств» приведен в файле «rca.txt» в Приложении 1 к настоящему документу.",
    }
    for p in doc.paragraphs:
        txt = normalize(p.text)
        if txt in replacements:
            replace_paragraph_text(p, replacements[txt])


def remove_paragraph(paragraph) -> None:
    p = paragraph._element
    p.getparent().remove(p)
    p._p = p._element = None


def insert_paragraph_before(paragraph):
    new_p = OxmlElement("w:p")
    paragraph._p.addprevious(new_p)
    from docx.text.paragraph import Paragraph
    return Paragraph(new_p, paragraph._parent)


def insert_diagram_before_target(doc: Document, title: str, image_path: Path, width_inches: float = 6.8) -> None:
    heading_idx = -1
    target_idx = -1
    paras = list(doc.paragraphs)
    for i, p in enumerate(paras):
        txt = normalize(p.text)
        if title in txt and "Схемы БД компонента" in txt:
            heading_idx = i
            break
    if heading_idx == -1:
        return
    for j in range(heading_idx + 1, len(paras)):
        txt = normalize(paras[j].text)
        if txt.startswith("В таблице ") and f"компонента «{title}»" in txt:
            target_idx = j
            break
    if target_idx == -1:
        return

    # Remove image-only paragraphs between heading and target
    for p in list(doc.paragraphs[heading_idx + 1:target_idx]):
        xml = p._element.xml
        if "<w:drawing" in xml and not normalize(p.text):
            remove_paragraph(p)

    target_para = list(doc.paragraphs)[target_idx]
    new_para = insert_paragraph_before(target_para)
    run = new_para.add_run()
    run.add_picture(str(image_path), width=Inches(width_inches))


def update_docx(template: Path, output: Path, txt_dir: Path, diagrams_dir: Path | None, mapping: dict) -> None:
    doc = Document(str(template))
    update_component_mentions(doc)

    tables_by_schema = load_tables_from_txt_dir(txt_dir, mapping)
    object_tables = []
    for table in doc.tables:
        if len(table.rows) >= 1 and len(table.rows[0].cells) >= 2:
            hdr = [normalize(table.rows[0].cells[0].text), normalize(table.rows[0].cells[1].text)]
            if hdr == HEADER_ROW:
                object_tables.append(table)

    ordered_schemas = ["bra", "bsp", "rca", "ref", "arp", "urs"]
    table_idx = 0

    for schema in ordered_schemas:
        if schema not in mapping:
            continue
        title = mapping[schema]["title"]
        attachment = mapping[schema]["attachment"]
        table_no = mapping[schema]["table_no"]

        for p in doc.paragraphs:
            txt = normalize(p.text)
            if txt.startswith(f"Атрибутивный состав таблиц компонента «{title}» приведен в файле"):
                replace_paragraph_text(
                    p,
                    f"Атрибутивный состав таблиц компонента «{title}» приведен в файле «{attachment}» в Приложении 1 к настоящему документу."
                )
            if txt.startswith("В таблице ") and f"компонента «{title}»" in txt:
                replace_paragraph_text(
                    p,
                    f"В таблице {table_no} приведен перечень объектов БД компонента «{title}»."
                )

        if table_idx < len(object_tables) and schema in tables_by_schema:
            fill_object_table(object_tables[table_idx], tables_by_schema[schema])
            table_idx += 1

        if diagrams_dir is not None:
            image_path = diagrams_dir / f"{schema}.png"
            if image_path.exists():
                insert_diagram_before_target(doc, title, image_path)

    doc.save(str(output))


def main() -> int:
    parser = argparse.ArgumentParser(description="Актуализация DOCX ЭБ_ПУД_ООИБ по txt и PNG-схемам")
    parser.add_argument("--template", required=True)
    parser.add_argument("--txt-dir", required=True)
    parser.add_argument("--diagrams-dir", required=False, default=None)
    parser.add_argument("--output", required=True)
    parser.add_argument("--mapping", default=str(Path(__file__).resolve().parents[1] / "config" / "mapping.json"))
    args = parser.parse_args()

    update_docx(
        template=Path(args.template),
        output=Path(args.output),
        txt_dir=Path(args.txt_dir),
        diagrams_dir=Path(args.diagrams_dir) if args.diagrams_dir else None,
        mapping=load_mapping(Path(args.mapping)),
    )
    print(f"[INFO] Wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())