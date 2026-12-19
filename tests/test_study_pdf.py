import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import analyze
import fetch


class StudyPDF(unittest.TestCase):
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
