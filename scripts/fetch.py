"""Скачать учебный PDF и образец DOCX для задания «Соответствия»."""

import os
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urljoin, urlsplit
from urllib.request import urlopen
from zipfile import ZipFile
from io import BytesIO

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
SOURCE = "https://oviofinal.pravolimp.ru/articles/6b15691715b24a6041345d9e"
DOCUMENTS = {
    "study": ("6b15691715b24a6041345d9f", ".pdf"),
    "sample": ("6b15691715b24a6041345da1", ".docx"),
}


class AttachmentLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = {}

    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get("href") or ""
        if tag != "a":
            return
        path = urlsplit(href).path
        for name, (file_id, suffix) in DOCUMENTS.items():
            if href.startswith(f"/system/files/{file_id}/") and path.endswith(suffix):
                self.links[name] = urljoin(SOURCE, href)


def save_new(path: Path, content: bytes) -> None:
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "download"
        staged.write_bytes(content)
        # Публикуем закрытый файл атомарно, сохраняя результат параллельной загрузки.
        try:
            os.link(staged, path)
        except FileExistsError:
            pass


def main():
    stamp = date.today().isoformat()
    RAW.mkdir(parents=True, exist_ok=True)
    paths = {name: RAW / f"{name}_{stamp}{suffix}"
             for name, (_, suffix) in DOCUMENTS.items()}
    missing = {name: path for name, path in paths.items() if not path.exists()}
    if missing:
        parser = AttachmentLinks()
        with urlopen(SOURCE, timeout=30) as response:
            parser.feed(response.read().decode("utf-8"))
        for name, path in missing.items():
            if name not in parser.links:
                raise ValueError(f"На странице не найдено вложение {name}")
            with urlopen(parser.links[name], timeout=30) as response:
                content = response.read()
            if path.suffix == ".pdf":
                with pymupdf.open(stream=content) as document:
                    if not document.is_pdf or not document.page_count:
                        raise ValueError("Ожидался учебный PDF")
            else:
                with ZipFile(BytesIO(content)) as document:
                    document.read("word/document.xml")
            save_new(path, content)
    for path in paths.values():
        print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
