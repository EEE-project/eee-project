"""A real-browser check of the «Diacritics buttons» switch of the two text widgets.

The mark buttons are off until the user switches them on. The switch reaches every form on the page, the browser keeps
the choice, and a mark that was armed goes away when the buttons are switched off.

Run:
    uv run pytest tests/integration/test_diacritics_switch_browser.py -m integration -v

Needs `playwright` and a Chromium: see `test_paradigm_form_browser.py`.
"""
import pytest

pytestmark = pytest.mark.integration

sync_api = pytest.importorskip("playwright.sync_api")

from .test_interactive_text_browser import _contrast, _page_background, _paint, _require_theme

NOTEBOOK = '''import marimo

app = marimo.App()


@app.cell
def _():
    import marimo as mo
    from eee_project.notebook_utils import diacritics_text, make_paradigm_form
    return diacritics_text, make_paradigm_form, mo


@app.cell
def _(diacritics_text, make_paradigm_form, mo):
    one = diacritics_text(mo, placeholder="one field", label="Answer:")
    form = make_paradigm_form(mo, ["Nom.", "Gen."], polytonic=False, lang="ru")
    mo.vstack([one, form])
    return


if __name__ == "__main__":
    app.run()
'''
ONE, FORM = ".eee-dia-bar", ".eee-para-bar"
ALPHA, ALPHA_ACUTE = "\N{GREEK SMALL LETTER ALPHA}", "\N{GREEK SMALL LETTER ALPHA WITH TONOS}"


@pytest.fixture(scope="module")
def notebook(tmp_path_factory):
    path = tmp_path_factory.mktemp("dia") / "dia_notebook.py"
    path.write_text(NOTEBOOK, encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def base_url(serve_demo, notebook):
    return serve_demo(notebook)


@pytest.fixture(scope="module")
def dark_url(serve_demo, notebook):
    return serve_demo(notebook, "dark")


@pytest.fixture
def page(browser, base_url):
    ctx = browser.new_context()  # a new context: nothing stored yet
    page = ctx.new_page()
    page.goto(base_url, wait_until="load")
    page.locator(f"{FORM} button.dia-tgl").wait_for(timeout=90000)
    yield page
    ctx.close()


def _marks(page, bar):
    return page.locator(f"{bar} .dia-marks button:visible")


def _switch(page, bar):
    return page.locator(f"{bar} button.dia-tgl")


def test_the_mark_buttons_are_off_until_switched_on(page):
    sync_api.expect(_switch(page, ONE)).to_have_text("Diacritics buttons")
    sync_api.expect(_switch(page, FORM)).to_have_text("Кнопки диакритики")
    for bar in (ONE, FORM):
        sync_api.expect(_switch(page, bar)).to_have_attribute("aria-pressed", "false")
        sync_api.expect(_marks(page, bar)).to_have_count(0)
    _switch(page, ONE).click()  # one switch turns the buttons on in every form
    sync_api.expect(_marks(page, ONE)).to_have_count(8)  # seven marks and the clear button
    sync_api.expect(_marks(page, FORM)).to_have_count(3)  # monotonic: acute, diaeresis, clear
    for bar in (ONE, FORM):
        sync_api.expect(_switch(page, bar)).to_have_attribute("aria-pressed", "true")


def test_the_browser_keeps_the_choice(page):
    _switch(page, FORM).click()
    sync_api.expect(_marks(page, FORM)).to_have_count(3)
    page.reload(wait_until="load")
    sync_api.expect(_marks(page, FORM)).to_have_count(3, timeout=90000)
    sync_api.expect(_marks(page, ONE)).to_have_count(8)


def test_in_a_dark_theme_the_buttons_and_labels_stay_readable(browser, dark_url):
    ctx = browser.new_context()
    try:
        page = ctx.new_page()
        page.goto(dark_url, wait_until="load")
        page.locator(f"{FORM} button.dia-tgl").wait_for(timeout=90000)
        _require_theme(page, dark=True)
        off = _paint(_switch(page, ONE))
        assert _contrast(off["color"], off["background"]) >= 4.5
        _switch(page, ONE).click()
        for button in (_switch(page, ONE), _marks(page, ONE).first):
            paint = _paint(button)
            assert _contrast(paint["color"], paint["background"]) >= 4.5
        background = _page_background(page)
        for label in (page.locator(f"{ONE} .dia-lbl"), page.locator(".eee-para-lbl").first):
            assert _contrast(_paint(label)["color"], background) >= 4.5
    finally:
        ctx.close()


def test_switching_off_drops_the_armed_mark(page):
    field = page.locator("input[placeholder='one field']")
    _switch(page, ONE).click()
    page.locator(f"{ONE} button", has_text="acute").click()
    field.click()
    page.keyboard.type(ALPHA)
    sync_api.expect(field).to_have_value(ALPHA_ACUTE)  # the armed mark works while the buttons are on
    _switch(page, ONE).click()
    sync_api.expect(_marks(page, ONE)).to_have_count(0)
    field.fill("")
    field.click()
    page.keyboard.type(ALPHA)
    sync_api.expect(field).to_have_value(ALPHA)
