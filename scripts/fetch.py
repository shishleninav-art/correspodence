"""Скачать официальные DOCX для задания «Соответствия»."""

from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.request import urlopen
from zipfile import ZipFile
from io import BytesIO

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
SOURCE = "https://oviofinal.pravolimp.ru/articles/6b15691715b24a6041345d9e"
DOCUMENTS = {
    "study": "6b15691715b24a6041345da0",
    "sample": "6b15691715b24a6041345da1",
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
        for name, file_id in DOCUMENTS.items():
            if href.startswith(f"/system/files/{file_id}/") and path.endswith(".docx"):
                self.links[name] = urljoin(SOURCE, href)


def main():
    stamp = date.today().isoformat()
    RAW.mkdir(parents=True, exist_ok=True)
    paths = {name: RAW / f"{name}_{stamp}.docx" for name in DOCUMENTS}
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
            with ZipFile(BytesIO(content)) as document:
                document.read("word/document.xml")
            try:
                with path.open("xb") as output:
                    output.write(content)
            except FileExistsError:
                pass
    for path in paths.values():
        print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
