"""Проверка собранного тренажёра в Chrome без сети."""

from pathlib import Path

from playwright.sync_api import sync_playwright


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="chrome")
    page = browser.new_page(offline=True, viewport={"width": 360, "height": 740})
    page.clock.install()
    page.goto((Path(__file__).resolve().parents[1] / "programms/correspondence.html").as_uri())
    page.set_default_timeout(2500)
    assert page.locator('a[href="https://oviofinal.pravolimp.ru/articles/6b15691715b24a6041345d9e"]').is_visible()

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def reward(stars):
        badge = page.locator(".reward:visible")
        assert badge.count() == 1
        assert badge.locator(".stars").inner_text().count("★") == stars
        assert badge.locator("strong").inner_text()

    def sheet_answers():
        return page.locator(".study .cell").evaluate_all("""cells => cells.map(cell => {
            const image = cell.querySelector('img');
            return image ? Object.values(data.images).find(c => c.image === image.src).answer
                         : Object.values(data.special).find(c => c.prompt === cell.innerText).answer;
        })""")

    assert button("Запоминание карточек").is_visible(), "Нет режима карточек"
    button("Запоминание карточек").click()
    seen = set()
    for i in range(25):
        assert page.locator("img:visible").count() == 1
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        answer = page.evaluate("""() => Object.values(data.images)
            .find(c => c.image === document.querySelector('#photo').src).answer""")
        assert answer not in seen
        seen.add(answer)
        assert not page.locator("#caption").inner_text()
        assert button("Далее").is_visible()
        assert not page.locator(".reward:visible").count()
        if i == 2:
            skipped = answer
            button("Далее").click()
            assert page.locator("#caption").inner_text() == answer
            assert button("Знаю").is_visible()
            button("Далее").click()
            continue
        if i == 0:
            first = answer
        if i in (0, 1):
            button("Проверить себя").click()
            assert page.locator("#caption").inner_text() == answer
            assert button("Далее").is_visible()
        button("Не знаю" if i == 0 else "Знаю").click()
        assert page.locator("#caption").inner_text() == answer
        assert not button("Знаю").is_visible()
        button("Далее").click()
    assert page.locator("#summary p").inner_text() == "Знаю: 23 из 25. Не знаю: 1. Пропущено: 1."
    reward(2)
    button("Повторить незнакомые").click()
    repeated = set()
    for _ in range(2):
        button("Проверить себя").click()
        repeated.add(page.locator("#caption").inner_text())
        button("Далее").click()
    assert repeated == {first, skipped}
    reward(1)
    button("Повторить незнакомые").click()
    button("Не знаю").click()
    button("Далее").click()
    button("Знаю").click()
    button("Далее").click()
    reward(2)
    button("Повторить незнакомые").click()
    button("Знаю").click()
    button("Далее").click()
    reward(3)
    assert not button("Повторить незнакомые").is_visible()
    button("Пройти все карточки ещё раз").click()
    assert page.locator("#position").inner_text() == "Карточка 1 из 25"
    assert not page.locator("#caption").inner_text()
    button("В меню").click()

    page.set_viewport_size({"width": 1280, "height": 900})
    button("Как на олимпиаде").click()
    assert page.locator(".study img").count() == 25
    assert page.locator(".cell").count() == 30
    page.clock.fast_forward(61000)
    fields = page.locator("#board input")
    assert fields.count() == 30
    page.clock.fast_forward(481000)
    assert "0 из 60" in page.locator("#status").inner_text()
    reward(1)
    button("Посмотреть правильные ответы").click()
    assert page.locator(".solution").count() == 30
    button("Новая попытка").click()
    answers = sheet_answers()
    button("Далее").click()
    assert fields.count() == 30
    assert page.locator("#timer").inner_text() == "8:00"
    fields.evaluate_all("""(inputs, answers) => inputs.forEach((input, i) => {
        input.value = answers[i];
        input.dispatchEvent(new Event('input'));
    })""", answers)
    button("Далее").click()
    assert "60 из 60" in page.locator("#status").inner_text()
    reward(3)
    page.clock.fast_forward(550000)
    assert "60 из 60" in page.locator("#status").inner_text()
    button("Новая попытка").click()
    assert not page.locator(".reward:visible").count()
    half = sheet_answers()[:15]
    button("Далее").click()
    for i, answer in enumerate(half):
        fields.nth(i).fill(answer)
    button("Далее").click()
    assert "30 из 60" in page.locator("#status").inner_text()
    reward(2)
    button("Новая попытка").click()
    button("В меню").click()
    button("Запоминание карточек").click()
    page.clock.fast_forward(61000)
    assert fields.count() == 0
    assert button("Проверить себя").is_visible()

    # Управляем ответами браузерного API без микрофона и записи голоса.
    page.add_init_script("""window.SpeechRecognition = class {
        get processLocally() { return this.local; }
        set processLocally(value) { this.local = value; }
        static async available(opts) {
            window.requested = opts;
            return window.pack || 'unavailable';
        }
        static async install(opts) {
            window.installed = opts;
            window.pack = 'available';
            return true;
        }
        start() { window.session = this; }
        abort() { this.aborted = true; }
    }""")
    page.reload()
    button("Запоминание карточек").click()
    assert page.locator("#voice summary").is_visible(), "Нет голосового ответа"
    page.locator("#voice summary").click()
    page.wait_for_function("window.requested !== undefined")
    assert page.evaluate("requested.processLocally && requested.langs[0] === 'ru-RU'")
    assert not button("Диктовать").is_visible()
    assert page.evaluate("!window.session")
    reply = page.locator("#reply")
    reply.fill("неверная подпись")
    button("Проверить").click()
    assert "не совпадает" in page.locator("#feedback").inner_text()
    assert page.locator("#caption").inner_text()
    button("Знаю").click()
    button("Далее").click()
    assert not reply.input_value()
    page.evaluate("window.pack = 'downloadable'")
    page.locator("#voice summary").click()
    button("Скачать русский язык").click()
    button("Диктовать").click()
    assert page.evaluate("installed.processLocally && session.processLocally && session.lang === 'ru-RU'")
    page.evaluate("""session.onresult({results:[[{transcript:'черновик'}]]})""")
    assert reply.input_value() == "черновик"
    assert not page.locator("#caption").inner_text()
    actual = page.evaluate("Object.values(data.images).find(c => c.image === document.querySelector('#photo').src).answer")
    reply.fill("  " + actual.upper().replace("Ё", "Е").replace(" ", "   ") + "?!")
    button("Проверить").click()
    assert "Верно" in page.locator("#feedback").inner_text()
    assert page.locator("#caption").inner_text() == actual
    assert button("Не знаю").is_visible()
    button("Далее").click()
    page.locator("#voice summary").click()
    button("Диктовать").click()
    page.evaluate("session.onerror({error:'not-allowed'})")
    assert "Нет доступа" in page.locator("#speechStatus").inner_text()
    assert reply.is_editable()
    button("Диктовать").click()
    button("В меню").click()
    assert page.evaluate("session.aborted")
    page.evaluate("session.onresult({results:[[{transcript:'запоздалый ответ'}]]})")
    assert not reply.input_value()
    assert page.evaluate("words('  Ёж,   и дуб!') === words('еж и ДУБ') && words('дуб и еж') !== words('еж и дуб')")
    page.evaluate("delete window.SpeechRecognition.prototype.processLocally")
    button("Запоминание карточек").click()
    page.locator("#voice summary").click()
    page.get_by_text("Распознавание на устройстве недоступно", exact=False).wait_for()
    assert not button("Диктовать").is_visible()
    assert reply.is_editable()
    browser.close()
    print("Оба режима проверены офлайн")
