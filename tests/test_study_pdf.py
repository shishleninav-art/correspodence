import hashlib
import sys
import unittest
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import analyze
import fetch


class StudyPDF(unittest.TestCase):
    def test_checksums_match_selected_sources(self):
        stamp = analyze.latest(fetch.RAW)
        with TemporaryDirectory() as tmp, patch.object(analyze, "PROCESSED", Path(tmp)):
            analyze.main()
            manifest = Path(tmp) / "sources.sha256"
            self.assertTrue(manifest.is_file())
            expected = []
            for name in (f"study_{stamp}.pdf", f"sample_{stamp}.docx"):
                digest = hashlib.sha256((fetch.RAW / name).read_bytes()).hexdigest()
                expected.append(f"{digest}  data/raw/{name}")
            self.assertEqual(manifest.read_text().splitlines(), expected)

    def test_interrupted_download(self):
        stamp = fetch.date.today().isoformat()
        sample = (fetch.RAW / f"sample_{analyze.latest(fetch.RAW)}.docx").read_bytes()
        html = b'<a href="/system/files/6b15691715b24a6041345da1/original/sample.docx">'
        original_open = Path.open

        @contextmanager
        def interrupted(path, mode, **kwargs):
            with original_open(path, mode, **kwargs) as output:
                write = output.write

                def partial_write(data):
                    write(data[:10])
                    raise OSError("disk full")

                with patch.object(output, "write", partial_write):
                    yield output

        with TemporaryDirectory() as tmp:
            raw = Path(tmp)
            for name in ("study_2000-01-01.pdf", "sample_2000-01-01.docx", f"study_{stamp}.pdf"):
                (raw / name).touch()
            target = raw / f"sample_{stamp}.docx"
            responses = [BytesIO(data) for data in (html, sample, html, sample)]
            with patch.multiple(fetch, ROOT=raw, RAW=raw), patch.object(fetch, "urlopen", side_effect=responses):
                with patch.object(Path, "open", interrupted), self.assertRaisesRegex(OSError, "disk full"):
                    fetch.main()
                self.assertFalse(target.exists())
                self.assertEqual(len(list(raw.iterdir())), 3)
                self.assertEqual(analyze.latest(raw), "2000-01-01")
                fetch.main()
                self.assertEqual(target.read_bytes(), sample)
                self.assertEqual(analyze.latest(raw), stamp)

    def test_save_does_not_overwrite(self):
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "study.pdf"
            target.write_bytes(b"original")
            fetch.save_new(target, b"replacement")
            self.assertEqual(target.read_bytes(), b"original")
            self.assertEqual(list(Path(tmp).iterdir()), [target])

    def test_links(self):
        parser = fetch.AttachmentLinks()
        parser.feed("""
            <a href="/system/files/6b15691715b24a6041345d9f/original/study.pdf?1">
            <a href="/system/files/6b15691715b24a6041345da0/original/study.docx">
            <a href="/system/files/6b15691715b24a6041345da1/original/sample.docx">
        """)
        self.assertEqual(parser.links, {
            "study": "https://oviofinal.pravolimp.ru/system/files/6b15691715b24a6041345d9f/original/study.pdf?1",
            "sample": "https://oviofinal.pravolimp.ru/system/files/6b15691715b24a6041345da1/original/sample.docx",
        })

    def test_latest(self):
        with TemporaryDirectory() as tmp:
            raw = Path(tmp)
            for name in ("study_2026-12-15.pdf", "sample_2026-12-15.docx",
                         "study_2026-12-16.pdf", "sample_2026-12-16.docx",
                         "study_2026-12-17.pdf", "study_2026-12-18.docx",
                         "sample_2026-12-18.docx"):
                (raw / name).touch()
            self.assertEqual(analyze.latest(raw), "2026-12-16")

    def test_sheet(self):
        captions = [
            "Константин Эдуардович Циолковский", "Александр Леонидович Чижевский",
            "Дмитрий Иванович Блохинцев", "Константин Георгиевич Паустовский",
            "Булат Шалвович Окуджава",
            "Памятник Ю. А. Гагарину", "Встреча Циолковского и Королёва",
            "Памятник 600-летию Калуги", "Монумент Победы", "Человек и труд",
            "Музей космонавтики", "Кинотеатр «Центральный»", "Калужский драмтеатр",
            "Филармония", "Обнинская АЭС",
            "Русская выхухоль", "Европейский зубр", "Лось", "Сосна", "Дуб",
            "Калуга", "Обнинск", "Козельск", "Таруса", "Боровск",
        ]
        stamp = analyze.latest(fetch.RAW)
        pairs, images = analyze.read_study(fetch.RAW / f"study_{stamp}.pdf")
        self.assertEqual(len(pairs), 25)
        self.assertEqual(len(images), 25)
        self.assertEqual(len(set(images.values())), 25)
        for i, caption in enumerate(captions):
            row, col = i // 5 + 1, i % 5 + 1
            name = f"images/{row}_{col}.png"
            self.assertEqual(pairs[i], (row, col, caption, name))
            self.assertTrue(images[name].startswith(b"\x89PNG\r\n\x1a\n"))

    def test_full_tsiolkovsky_portrait(self):
        path = fetch.RAW / f"study_{analyze.latest(fetch.RAW)}.pdf"
        _, images = analyze.read_study(path)
        portrait = pymupdf.Pixmap(images["images/1_1.png"])
        self.assertEqual((portrait.width, portrait.height), (282, 390))
        # Координаты портрета на исходном листе, независимо от разметки таблицы.
        with pymupdf.open(path) as document:
            clip = pymupdf.Rect(41.65, 36.5, 135.25, 166.1)
            reference = document[0].get_pixmap(clip=clip, dpi=216)
        # Верхняя линия сетки может попадать в первую строку исходника.
        self.assertTrue(portrait.samples[portrait.stride:] == reference.samples[reference.stride:])

    def test_overhanging_edges(self):
        stamp = analyze.latest(fetch.RAW)
        _, images = analyze.read_study(fetch.RAW / f"study_{stamp}.pdf")
        arms = pymupdf.Pixmap(images["images/5_3.png"])
        monument = pymupdf.Pixmap(images["images/2_4.png"])
        # На листе ширина рисунков 92,3 и 87,25 пункта; при 216 dpi — 3 px/пункт.
        self.assertAlmostEqual(arms.width, 277, delta=1)
        self.assertAlmostEqual(monument.width, 262, delta=1)
        # Вертикальная линия таблицы пересекает однотонный фон герба.
        for x in range(21, 26):
            self.assertEqual(arms.pixel(x, 50), arms.pixel(18, 50))
            self.assertEqual(arms.pixel(x, arms.height - 6), (255, 255, 255))
