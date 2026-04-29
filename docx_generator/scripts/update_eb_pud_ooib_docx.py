#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List, Optional

from docx import Document
from docx.shared import Inches
from docx.oxml import OxmlElement
from docx.text.paragraph import Paragraph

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
        rows.append(
            {
                "table_name": cols[0],
                "column_name": cols[1],
                "data_type": cols[2],
                "is_nullable": cols[3],
                "column_default": cols[4],
            }
        )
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
    el = paragraph._element
    parent = el.getparent()
    if parent is not None:
        parent.remove(el)


def insert_paragraph_before(paragraph) -> Paragraph:
    new_p = OxmlElement("w:p")
    paragraph._p.addprevious(new_p)
    return Paragraph(new_p, paragraph._parent)


def is_drawing_paragraph(paragraph) -> bool:
    xml = paragraph._element.xml
    return "<w:drawing" in xml


def find_section_heading(doc: Document, title: str) -> Optional[Paragraph]:
    for p in doc.paragraphs:
        txt = normalize(p.text)
        if "Схемы БД компонента" in txt and f"«{title}»" in txt:
            return p
    return None


def find_table_intro_paragraph(doc: Document, title: str) -> Optional[Paragraph]:
    for p in doc.paragraphs:
        txt = normalize(p.text)
        if txt.startswith("В таблице ") and f"компонента «{title}»" in txt:
            return p
    return None


def find_attachment_paragraph(doc: Document, title: str) -> Optional[Paragraph]:
    for p in doc.paragraphs:
        txt = normalize(p.text)
        if txt.startswith(f"Атрибутивный состав таблиц компонента «{title}» приведен в файле"):
            return p
    return None


def find_object_tables(doc: Document) -> List:
    result = []
    for table in doc.tables:
        if len(table.rows) >= 1 and len(table.rows[0].cells) >= 2:
            hdr = [normalize(table.rows[0].cells[0].text), normalize(table.rows[0].cells[1].text)]
            if hdr == HEADER_ROW:
                result.append(table)
    return result


def remove_existing_inserted_block_between(start_paragraph: Paragraph, end_paragraph: Paragraph) -> None:
    """
    Удаляет все пустые / картинковые / служебные абзацы между heading и intro,
    которые могли быть вставлены прошлым запуском.
    """
    parent = start_paragraph._parent
    paragraphs = list(parent.paragraphs)

    try:
        start_idx = paragraphs.index(start_paragraph)
        end_idx = paragraphs.index(end_paragraph)
    except ValueError:
        return

    if end_idx <= start_idx + 1:
        return

    for p in paragraphs[start_idx + 1:end_idx]:
        txt = normalize(p.text)
        if is_drawing_paragraph(p) or txt.startswith("Схема БД компонента"):
            remove_paragraph(p)


def insert_picture_with_caption_before(target_paragraph: Paragraph, image_path: Path, caption: str, width_inches: float = 6.7) -> None:
    pic_para = insert_paragraph_before(target_paragraph)
    run = pic_para.add_run()
    run.add_picture(str(image_path), width=Inches(width_inches))

    cap_para = insert_paragraph_before(target_paragraph)
    cap_para.add_run(caption)


def update_docx(
        template: Path,
        output: Path,
        txt_dir: Path,
        diagrams_dir: Optional[Path],
        mapping: dict,
) -> None:
    doc = Document(str(template))
    update_component_mentions(doc)

    tables_by_schema = load_tables_from_txt_dir(txt_dir, mapping)

    ordered_schemas = ["bra", "bsp", "rca", "ref", "arp", "urs"]

    # 1. Обновляем текстовые абзацы
    for schema in ordered_schemas:
        if schema not in mapping:
            continue

        title = mapping[schema]["title"]
        attachment = mapping[schema]["attachment"]
        table_no = mapping[schema]["table_no"]

        att_para = find_attachment_paragraph(doc, title)
        if att_para is not None:
            replace_paragraph_text(
                att_para,
                f"Атрибутивный состав таблиц компонента «{title}» приведен в файле «{attachment}» в Приложении 1 к настоящему документу.",
            )

        intro_para = find_table_intro_paragraph(doc, title)
        if intro_para is not None:
            replace_paragraph_text(
                intro_para,
                f"В таблице {table_no} приведен перечень объектов БД компонента «{title}».",
            )

    # 2. Обновляем таблицы перечней объектов в фиксированном порядке
    object_tables = find_object_tables(doc)
    table_idx = 0
    for schema in ordered_schemas:
        if schema not in mapping:
            continue
        if schema in tables_by_schema and table_idx < len(object_tables):
            fill_object_table(object_tables[table_idx], tables_by_schema[schema])
            table_idx += 1

    # 3. Вставляем обе картинки в каждый раздел
    if diagrams_dir is not None and diagrams_dir.exists():
        for schema in ordered_schemas:
            if schema not in mapping:
                continue

            title = mapping[schema]["title"]
            heading_para = find_section_heading(doc, title)
            intro_para = find_table_intro_paragraph(doc, title)

            if heading_para is None or intro_para is None:
                continue

            # Убираем старые картинки/подписи между heading и intro для этого раздела
            remove_existing_inserted_block_between(heading_para, intro_para)

            objects_candidates = [
                diagrams_dir / f"{schema}__objects.png",
                diagrams_dir / f"{schema}.png",
                ]
            types_candidates = [
                diagrams_dir / f"{schema}__types.png",
                ]

            obj_image = next((p for p in objects_candidates if p.exists()), None)
            typ_image = next((p for p in types_candidates if p.exists()), None)

            # Важно: вставляем в обратном порядке, потому что всегда insert_before(target)
            # Сначала types, потом objects, чтобы в документе objects был выше.
            if typ_image is not None:
                insert_picture_with_caption_before(
                    intro_para,
                    typ_image,
                    f"Схема БД компонента «{title}» в разрезе типов.",
                )

            if obj_image is not None:
                insert_picture_with_caption_before(
                    intro_para,
                    obj_image,
                    f"Схема БД компонента «{title}» в разрезе объектов.",
                )

    doc.save(str(output))


def main() -> int:
    parser = argparse.ArgumentParser(description="Актуализация DOCX ЭБ_ПУД_ООИБ по txt и PNG-схемам")
    parser.add_argument("--template", required=True)
    parser.add_argument("--txt-dir", required=True)
    parser.add_argument("--diagrams-dir", required=False, default=None)
    parser.add_argument("--output", required=True)
    parser.add_argument(
        "--mapping",
        default=str(Path(__file__).resolve().parents[1] / "config" / "mapping.json"),
    )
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