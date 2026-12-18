"""Извлечь учебные материалы и проверить числовые критерии плана."""

import csv
import posixpath
import random
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

from fetch import RAW, ROOT

PROCESSED = ROOT / "data/processed"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
BASE_GRID = """
35 11 53 44 --
23 34 42 -- 52
14 22 -- 54 31
51 -- 12 21 45
43 55 33 15 24
-- 41 25 32 13
"""
SPECIAL = [
    (1, 5, "год", "1956", "1956"),
    (2, 4, "слово", "К… (рыба, 4 буквы)", "карп"),
    (3, 3, "имя", "Мария", "Мария"),
    (4, 2, "дата", "2 декабря", "2 декабря"),
    (6, 1, "ребус", "7Я", "7Я"),
]


def read_table(document):
    root = ET.fromstring(document.read("word/document.xml"))
    relationships = ET.fromstring(document.read("word/_rels/document.xml.rels"))
    media = {
        entry.attrib["Id"]: posixpath.normpath("word/" + entry.attrib["Target"])
        for entry in relationships
        if entry.attrib["Target"].startswith("media/")
    }
    table = root.find(".//{*}tbl")
    if table is None:
        raise ValueError("В DOCX не найдена таблица")
    rows = []
    for row in table.findall("{*}tr"):
        cells = []
        for cell in row.findall("{*}tc"):
            text = "".join(node.text or "" for node in cell.findall(".//{*}t")).strip()
            ids = [
                node.get(REL + attribute)
                for tag, attribute in (("blip", "embed"), ("imagedata", "id"))
                for node in cell.findall(f".//{{*}}{tag}")
            ]
            targets = {media[image_id] for image_id in ids}
            if len(targets) > 1:
                raise ValueError("В одной ячейке найдено несколько разных изображений")
            cells.append((text, next(iter(targets), None)))
        if len(cells) != 5:
            raise ValueError("Ожидалось пять столбцов в таблице DOCX")
        rows.append(cells)
    return rows


def write_csv(name, headers, rows):
    with (PROCESSED / name).open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(headers)
        writer.writerows(rows)


def check_layouts(pairs):
    coordinates = {(row, column) for row, column, *_ in pairs}
    positions = {(row, col) for row, col, *_ in SPECIAL}
    template = [line.split() for line in BASE_GRID.strip().splitlines()]
    rng = random.Random(0)
    results = []
    for attempt in range(1, 101):
        row_labels = rng.sample(range(1, 6), 5)
        column_labels = rng.sample(range(1, 6), 5)
        grid = [
            [None if cell == "--" else (row_labels[int(cell[0]) - 1],
                                        column_labels[int(cell[1]) - 1]) for cell in line]
            for line in template
        ]
        images = [cell for line in grid for cell in line if cell is not None]
        special = {
            (row, col)
            for row, line in enumerate(grid, 1)
            for col, cell in enumerate(line, 1)
            if cell is None
        }
        duplicates = 0
        for line in [*grid, *zip(*grid)]:
            labels = [cell[0] for cell in line if cell is not None]
            duplicates += len(labels) - len(set(labels))
        adjacent = 0
        for lines in (grid, zip(*grid)):
            for line in lines:
                adjacent += sum(
                    left is not None and right is not None and left[1] == right[1]
                    for left, right in zip(line, line[1:])
                )
        if set(images) != coordinates or len(images) != 25 or special != positions:
            raise ValueError(f"Неверный состав листа {attempt}")
        results.append((attempt, 30, len(set(images)), len(special), duplicates, adjacent))
    return results


def main():
    complete = sorted(
        path.stem.removeprefix("study_")
        for path in RAW.glob("study_????-??-??.docx")
        if (RAW / f"sample_{path.stem.removeprefix('study_')}.docx").is_file()
    )
    if not complete:
        raise SystemExit("Нет полной пары DOCX. Сначала запустите scripts/fetch.py.")
    stamp = complete[-1]
    pairs = []
    images = {}
    with ZipFile(RAW / f"study_{stamp}.docx") as document:
        rows = read_table(document)
        if len(rows) != 11:
            raise ValueError("Ожидались 5 пар строк и строка особых типов")
        targets = set()
        for row in range(5):
            for col, ((_, target), (caption, _)) in enumerate(
                zip(rows[2 * row], rows[2 * row + 1]), 1
            ):
                if not caption or not target or target in targets:
                    raise ValueError(f"Нет уникальной пары в позиции {row + 1}, {col}")
                targets.add(target)
                filename = f"images/{row + 1}_{col}{Path(target).suffix.lower()}"
                pairs.append((row + 1, col, caption, filename))
                images[filename] = document.read(target)

    with ZipFile(RAW / f"sample_{stamp}.docx") as document:
        sample = read_table(document)
    special_positions = {(row, col) for row, col, *_ in SPECIAL}
    textual_positions = {
        (row, col)
        for row, line in enumerate(sample, 1)
        for col, (text, target) in enumerate(line, 1)
        if text and target is None
    }
    image_count = sum(target is not None for line in sample for _, target in line)
    if (len(sample) != 6 or image_count != 26
            or textual_positions != special_positions - {(6, 1)}
            or not sample[5][0][1]):
        raise ValueError("Структура образца не совпадает с планом")
    layouts = check_layouts(pairs)
    violations = sum(row[-2] + row[-1] for row in layouts)
    metrics = [
        ("export_date", stamp),
        ("study_pairs", len(pairs)),
        ("sample_rows", len(sample)),
        ("sample_columns", len(sample[0])),
        ("ordinary_images_per_sheet", len(pairs)),
        ("special_cells_per_sheet", len(SPECIAL)),
        ("checked_layouts", len(layouts)),
        ("layout_violations", violations),
        ("max_training_score", 2 * (len(pairs) + len(SPECIAL))),
    ]
    (PROCESSED / "images").mkdir(parents=True, exist_ok=True)
    for filename, content in images.items():
        (PROCESSED / filename).write_bytes(content)
    write_csv("images.csv", ("row", "column", "caption", "file"), pairs)
    write_csv("special_cells.csv", ("row", "column", "type", "prompt", "exact_answer"), SPECIAL)
    write_csv("layouts.csv", ("attempt", "cells", "unique_images", "special_cells",
                              "repeated_source_rows", "adjacent_source_columns"), layouts)
    write_csv("summary.csv", ("metric", "value"), metrics)
    print(f"Выгрузка: {stamp}")
    for metric, value in metrics:
        print(f"{metric}: {value}")
    if violations:
        raise SystemExit("Найдены нарушения правил раскладки.")


if __name__ == "__main__":
    main()
