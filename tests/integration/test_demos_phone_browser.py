"""A real-browser check that no demo page scrolls sideways on a phone.

marimo draws a row of dropdowns as one flex row: `mo.hstack` without `wrap=True` keeps three or four of them on one line, and an inline
radio group is one grid row that cannot wrap; the page then scrolls sideways on a phone. The `interactive_text` widget does the same with its
default one-row lines. This test runs every demo of `examples/` with `marimo run`, opens it in Chromium at 320 px (the narrowest phones; a common
Android has 360 px and an iPhone 390 px) and checks that `div#App`, the box marimo scrolls in, is not wider than the screen.
A demo with a language menu is checked again in Russian, which has the widest labels.

Run:
    uv run pytest tests/integration/test_demos_phone_browser.py -m integration -v

Needs `playwright` and a Chromium: point `EEE_CHROMIUM` at the binary, or have `chromium` on the PATH, or one under `/opt/pw-browsers`.
Without them the tests are skipped.
"""
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

sync_api = pytest.importorskip("playwright.sync_api")

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
DEMOS = [
    "modern_greek_drill_notebook.py", "greek_notebook.py", "ancient_greek_notebook.py", "modern_greek_notebook.py",
    "unimorph_notebook.py", "greek_exercise_notebook.py", "interactive_text_notebook.py",
]  # the 7 live demos of `make -C examples export-all`
PHONE = 320
DREW = "() => document.body.innerText.length > 220 && !document.querySelector('.running-app-icon')"  # text on the page, no cell running


def _check_width(page, name):
    page.wait_for_timeout(4000)  # the cells below the first screen finish a little later
    page.wait_for_function(DREW, timeout=60000)
    over = page.evaluate("() => { const app = document.getElementById('App'); return app.scrollWidth - app.clientWidth; }")
    assert over <= 1, f"{name} scrolls sideways by {over} px at {PHONE} px"


@pytest.mark.parametrize("demo", DEMOS)
def test_the_demo_page_does_not_scroll_sideways_on_a_phone(browser, serve_demo, demo):
    url = serve_demo(EXAMPLES / demo)
    ctx = browser.new_context(viewport={"width": PHONE, "height": 844})
    page = ctx.new_page()
    try:
        page.goto(url, wait_until="load")
        page.wait_for_function(DREW, timeout=120000)
        _check_width(page, demo)
        menu = page.locator("select").filter(has_text="Русский")
        if menu.count():
            menu.first.select_option(label="Русский")
            page.wait_for_timeout(1000)  # the cells start to run again
            _check_width(page, f"{demo} in Russian")
    finally:
        ctx.close()
