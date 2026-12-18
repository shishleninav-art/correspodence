"""Собрать автономный HTML из подготовленных данных."""

import base64
import csv
import json
import mimetypes
from pathlib import Path

from analyze import BASE_GRID, PROCESSED, ROOT


def main():
    images = {}
    with (PROCESSED / "images.csv").open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            path = PROCESSED / row["file"]
            mime = mimetypes.guess_type(path)[0]
            content = base64.b64encode(path.read_bytes()).decode("ascii")
            initials = ""
            if row["row"] == "1":
                first, middle, surname = row["caption"].split()
                initials = f"{first[0]}.{middle[0]}.{surname}"
            images[row["row"] + row["column"]] = {
                "answer": row["caption"],
                "image": f"data:{mime};base64,{content}",
                "initials": initials,
            }
    with (PROCESSED / "special_cells.csv").open(encoding="utf-8", newline="") as source:
        special = {
            row["row"] + row["column"]: {
                "prompt": row["prompt"],
                "answer": row["exact_answer"],
                "type": row["type"],
            }
            for row in csv.DictReader(source)
        }
    data = {
        "images": images,
        "special": special,
        "grid": [line.split() for line in BASE_GRID.strip().splitlines()],
    }
    template = Path(__file__).with_name("trainer.html").read_text(encoding="utf-8")
    destination = ROOT / "programms/correspondence.html"
    destination.parent.mkdir(exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    destination.write_text(template.replace("__TRAINER_DATA__", payload), encoding="utf-8")
    print(destination.relative_to(ROOT))


if __name__ == "__main__":
    main()
