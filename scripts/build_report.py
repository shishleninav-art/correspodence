"""Собрать два отчёта урока из CSV и проектных настроек."""

import csv
from html import escape
import re

from analyze import PROCESSED, ROOT
from fetch import SOURCE

SKILL = ".opencode/skills/html-report"
AGENT = ".opencode/agents/plan-reviewer.md"
COMMAND = (
    "python3 scripts/fetch.py && python3 scripts/analyze.py && "
    "python3 scripts/build.py && python3 scripts/build_report.py"
)


def fill(template, **values):
    for key, value in values.items():
        template = template.replace("{{" + key + "}}", escape(str(value)))
    return template


def repeat(template, pattern, entries):
    block = re.search(pattern, template, re.DOTALL).group()
    return template.replace(block, "\n".join(fill(block, **entry) for entry in entries))


def render(template, filename, kpis, bars, rows, **fields):
    template = repeat(template, r"<article>.*?</article>", [
        dict(МЕТРИКА=label, KPI=value, ПОЯСНЕНИЕ=note) for label, value, note in kpis
    ])
    maximum = max((value for _, value in bars), default=0)
    template = repeat(template, r'<div class="bar">\s*<span>.*?</b>\s*</div>', [
        dict(ГРУППА=label, ШИРИНА=f"{100 * value / maximum if maximum else 0:.1f}",
             ЗНАЧЕНИЕ=value)
        for label, value in bars
    ])
    template = repeat(template, r"<tr><td>{{СТРОКА}}.*?</tr>", [
        dict(СТРОКА=label, ЧИСЛО=value) for label, value in rows
    ])
    html = fill(template, КОМАНДА=COMMAND, **fields)
    if "{{" in html or "}}" in html:
        raise ValueError(f"Не заполнен шаблон {filename}")
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    (reports / filename).write_text(html, encoding="utf-8")
    print(f"reports/{filename}")


def main():
    template = (ROOT / SKILL / "template.html").read_text(encoding="utf-8")
    with (PROCESSED / "summary.csv").open(encoding="utf-8", newline="") as source:
        summary = {row["metric"]: row["value"] for row in csv.DictReader(source)}
    stamp = summary.pop("export_date")
    metrics = {key: int(value) for key, value in summary.items()}
    with (PROCESSED / "layouts.csv").open(encoding="utf-8", newline="") as source:
        layouts = list(csv.DictReader(source))
    checked = len(layouts)
    invalid = sum(
        int(row["repeated_source_rows"]) + int(row["adjacent_source_columns"]) > 0
        for row in layouts
    )
    if checked != metrics["checked_layouts"] or sum(
        int(row["repeated_source_rows"]) + int(row["adjacent_source_columns"])
        for row in layouts
    ) != metrics["layout_violations"]:
        raise ValueError("Итоги layouts.csv и summary.csv не совпадают")
    pairs = metrics["study_pairs"]
    special = metrics["special_cells_per_sheet"]
    dimensions = f'{metrics["sample_rows"]} × {metrics["sample_columns"]}'
    render(
        template, "report.html",
        [("Учебные пары", pairs, "Картинка и подпись из PDF"),
         ("Размер листа", dimensions, "Строки × столбцы"),
         ("Проверенные раскладки", checked, f"С нарушениями: {invalid}"),
         ("Максимум баллов", metrics["max_training_score"], "В режиме «Как на олимпиаде»")],
        [("Обычные ячейки", pairs), ("Особые ячейки", special)],
        [("Листов без нарушений", checked - invalid), ("Листов с нарушениями", invalid),
         ("Всего нарушений", metrics["layout_violations"]),
         ("Максимальный балл", metrics["max_training_score"])],
        ТЕМА="Проверка набора «Соответствия»",
        ВЫВОД=f"В режиме «Запоминание карточек» доступны {pairs} пар из учебного PDF. "
              f"В режиме «Как на олимпиаде» на листе {dimensions} ячеек, из них {special} особых. "
              f"Оба правила размещения соблюдены в {checked - invalid} из {checked} проверенных раскладок.",
        ВЫГРУЗКА=f"Выгрузка {stamp}", ДАТА=stamp,
        ГРАФИК="Состав тренировочного листа", ТАБЛИЦА="Итоговые проверки",
        ПРИЗНАК="Проверка", ПОКАЗАТЕЛЬ="Количество",
        РЕКОМЕНДАЦИЯ="Введите имя или псевдоним и начните с карточек. Напечатайте или продиктуйте "
                      "ответ и нажмите «Проверить» или «Далее». Правильный ответ засчитывается "
                      "в «Знаю», ошибка — в «Не знаю». Без ввода оцените себя сами. "
                      "В истории выделены лучшие попытки полного круга и олимпиады. Повторы показаны отдельно.",
        ИСТОЧНИК=SOURCE,
        МЕТОДИКА="Взяты учебный PDF и образец DOCX за последнюю общую дату. "
                  "Картинки отрисованы без сетки и текста с разрешением 216 dpi. "
                  "Положение центра картинки определяет её ячейку, поэтому края за границами "
                  "столбца сохраняются. Подписи взяты из строки под картинками. "
                  "Перестановки базовой сетки проверены на "
                  "повтор исходной строки и соседство изображений из исходного столбца. "
                  "Максимум баллов — число ячеек × 2. За завершение даётся одна звезда, "
                  "от половины результата — две, за максимум — три. В карточках учитывается "
                  "доля отметок «Знаю» за круг, на олимпиаде — доля набранных баллов.",
        ОГРАНИЧЕНИЯ="Образец — с предыдущего финала. Примеры особых ячеек учебные. "
                    "Для диктовки нужен браузер с локальным распознаванием русского языка. "
                    "История по имени остаётся в браузере. Проверка раскладок не измеряет эффект тренировок. "
                    "PDF, DOCX и отдельные PNG хранятся локально. В репозитории опубликован "
                    "programms/correspondence.html со встроенными изображениями. "
                    "Условия дальнейшего распространения материалов пока не подтверждены.",
    )

    for config in (AGENT, f"{SKILL}/SKILL.md", "AGENTS.md", "opencode.json"):
        if not (ROOT / config).is_file():
            raise ValueError(f"Не найден файл настроек: {config}")
    render(
        template, "harness.html",
        [("Инструкции проекта", 1, "AGENTS.md"), ("Субагенты", 1, "plan-reviewer"),
         ("Проектные скиллы", 1, "html-report"), ("Проектные MCP", 0, "Нет настроек")],
        [("Субагенты", 1), ("Проектные скиллы", 1), ("Проектные MCP", 0)],
        [
            ("AGENTS.md · инструкции", "Задаёт источники данных и правила сборки обоих режимов. "
             "Запрещает вручную править исходные данные и коммитить токены."),
            (f"plan-reviewer · субагент · {AGENT}", "Проверяет план и официальный источник. "
             "Правки разрешены только в PLAN_REVIEW.md. curl разрешён, "
             "остальные команды оболочки требуют подтверждения."),
            (f"html-report · скилл · {SKILL}/", "Описывает сборку и проверку автономного "
             "HTML по шаблону. Отдельных разрешений не задаёт."),
            ("opencode.json · права OpenCode", "Запрещает прямые правки data/raw/* инструментами "
             "редактирования и запрашивает подтверждение git push. Скрипт загрузки может записывать файлы через оболочку."),
            ("Superpowers · глобальный скилл brainstorming",
             "Зафиксировал выбор учебного PDF и требования к кадрированию: "
             "docs/superpowers/specs/2026-12-19-study-pdf-design.md."),
            ("Superpowers · глобальный скилл writing-plans",
             "Разбил переход на PDF на шаги с проверками: docs/superpowers/plans/2026-12-19-study-pdf.md. "
             "План правок по отзыву находится в разделе 5 PLAN.md."),
            ("План и проверки", "В первом коммите с данными план и ревью записаны вместе. "
             "Теперь перед сбором данных PLAN.md и вердикт в PLAN_REVIEW.md сохраняются отдельными "
             "коммитами. Результаты запусков собраны в TESTING.md."),
        ],
        ТЕМА="Как устроена работа с агентом",
        ВЫВОД="В проекте один субагент для проверки плана и один скилл для подготовки отчётов. "
              "Скрипт scripts/build_report.py собирает оба отчёта из таблиц и настроек проекта.",
        ВЫГРУЗКА="Настройки проекта", ДАТА=stamp,
        ГРАФИК="Компоненты проекта", ТАБЛИЦА="Настройки, назначение и права",
        ПРИЗНАК="Компонент и путь", ПОКАЗАТЕЛЬ="Назначение и права",
        РЕКОМЕНДАЦИЯ="При изменении состава проектных настроек обновите описание "
                      "в scripts/build_report.py и пересоберите отчёт.",
        ИСТОЧНИК="AGENTS.md, opencode.json, .opencode/agents/, .opencode/skills/, docs/superpowers/",
        МЕТОДИКА="В числах учтены только компоненты репозитория. В таблице отдельно описаны "
                  "глобальные скиллы, результаты которых сохранены в проекте. Тест tests/trainer_browser.py "
                  "проверяет автозачёт, повтор карточек, историю по имени, лучшие попытки, таймеры и награды "
                  "в Chrome через Playwright. Для диктовки тест имитирует ответы браузера "
                  "без записи голоса. Для сборки Playwright не нужен. "
                  "Модель OpenCode в проекте не закреплена.",
        ОГРАНИЧЕНИЯ="В репозитории нет проектных MCP или пользовательских "
                    "команд. Для сборки по README нужны Python 3.11 и PyMuPDF 1.26.5. "
                    "Глобальные настройки рабочей сессии не экспортируются.",
    )


if __name__ == "__main__":
    main()
