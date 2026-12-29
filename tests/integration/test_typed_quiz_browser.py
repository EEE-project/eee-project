"""A real-browser check of the typing quiz: each Enter and each «Check» tries the text once.

The widgets keep their counts of Enter presses and clicks while the cells run again; a test without a browser only imitates
them. This runs a small notebook with `word_drill_form`, once with the plain «Check» button and once with
`word_drill_check_button`, which is built again at each keystroke (the lessons use it).

Run:
    uv run pytest tests/integration/test_typed_quiz_browser.py -m integration -v

Needs the same Playwright and Chromium as `test_paradigm_form_browser.py`.
"""
import re

import pytest

pytestmark = pytest.mark.integration

sync_api = pytest.importorskip("playwright.sync_api")

NOTEBOOK = '''import marimo

app = marimo.App()


@app.cell
def _():
    import marimo as mo
    from eee_project.notebook_utils import GreekUtils
    WORDS = [{"meaning": m, "form": f} for m, f in PAIRS]
    gu = GreekUtils(mo_module=mo)
    return WORDS, gu, mo


@app.cell
def _(mo):
    cv, set_cv = mo.state(None)
    remaining, set_remaining = mo.state(None)
    score, set_score = mo.state({"correct": 0, "total": 0})
    history, set_history = mo.state([])
    future, set_future = mo.state([])
    restore, set_restore = mo.state(None)
    checked, set_checked = mo.state(None)
    return (checked, cv, future, history, remaining, restore, score, set_checked, set_cv, set_future, set_history,
            set_remaining, set_restore, set_score)


@app.cell
def _(cv, gu, history, remaining, restore):
    write_input, dia, plain_check, prev_btn, next_btn = gu.word_drill_widgets(
        cv=cv(), remaining=remaining(), restore_entry=restore(), history_len=len(history()),
        placeholder="type the word", lang="en")
    return dia, next_btn, plain_check, prev_btn, write_input


@app.cell
def _(checked, dia, gu, plain_check):
    check_btn = CHECK
    return (check_btn,)


@app.cell
def _(gu, history):
    retry_btn = gu.word_retry_button(history(), lang="en")
    return (retry_btn,)


@app.cell
def _(WORDS, check_btn, checked, cv, dia, future, gu, history, next_btn, prev_btn, remaining, restore, retry_btn, score,
      set_checked, set_cv, set_future, set_history, set_remaining, set_restore, set_score, write_input):
    gu.word_drill_form(
        cv, set_cv, remaining, set_remaining, score, set_score, restore, set_restore, history, set_history,
        future, set_future, write_input, dia, check_btn, prev_btn, next_btn,
        vocab=WORDS, form_key="form", lang="en", title="## The quiz", retry_btn=retry_btn, EXTRA
    )
    return


if __name__ == "__main__":
    app.run()
'''
CHECKS = {  # id: (the «Check» button, the extra arguments of the form)
    "plain": ("plain_check", ""),
    "coloured": ('gu.word_drill_check_button(dia, checked(), label="Check")', "get_checked=checked, set_checked=set_checked"),
}
FORMS = {"first word": "alpha", "second word": "beta", "third word": "gamma"}
PROMPT = re.compile("^(" + "|".join(FORMS) + ")$")
MARK = re.compile("^[✓✗] ")


@pytest.fixture(scope="module", params=list(CHECKS))
def base_url(request, serve_demo, tmp_path_factory):
    check, extra = CHECKS[request.param]
    path = tmp_path_factory.mktemp("typed") / "typed_quiz_notebook.py"
    code = NOTEBOOK.replace("PAIRS", repr(list(FORMS.items()))).replace("CHECK", check).replace("EXTRA", extra)
    path.write_text(code, encoding="utf-8")
    return serve_demo(path)


def _expect_progress(page, word):
    """The quiz is at this word of the round, and no word counts as right yet."""
    sync_api.expect(page.get_by_text(f"{word} / {len(FORMS)} — correct: 0", exact=True)).to_be_visible(timeout=15000)


def _prompt(page):
    return page.get_by_text(PROMPT).first.inner_text().strip()


def _expect_mark(page, mark, meaning):
    text = f"{mark} {meaning} → {FORMS[meaning]}"
    sync_api.expect(page.get_by_text(text, exact=True)).to_be_visible(timeout=15000)


def _expect_no_mark_after_a_wait(page):
    page.wait_for_timeout(3000)  # time for an old Enter or click to count again, which it must not
    sync_api.expect(page.get_by_text(MARK)).to_have_count(0)


def test_each_enter_and_each_check_tries_the_text_once(open_page, base_url):
    with open_page(base_url) as page:
        field = page.locator("input[placeholder='type the word']")
        field.wait_for(timeout=90000)
        page.wait_for_timeout(1500)
        check = page.get_by_role("button", name="Check", exact=True)

        def type_text(text):
            field.fill(text)
            page.wait_for_timeout(1500)  # the text reaches Python, and the coloured button is built again

        # the first word, with Enter
        _expect_progress(page, 1)
        first = _prompt(page)
        type_text("zzz")
        field.press("Enter")
        _expect_mark(page, "✗", first)
        type_text(FORMS[first])
        _expect_no_mark_after_a_wait(page)
        _expect_progress(page, 1)
        field.press("Enter")
        _expect_progress(page, 2)  # not counted as right: the word was missed

        # the second word, with «Check»
        second = _prompt(page)
        type_text("zzz")
        check.click()
        _expect_mark(page, "✗", second)
        type_text(FORMS[second])
        _expect_no_mark_after_a_wait(page)
        _expect_progress(page, 2)
        check.click()
        _expect_progress(page, 3)

        # back to it: the right text shows as right, and the mark goes away with another text
        page.get_by_role("button", name=re.compile("Prev")).click()
        _expect_progress(page, 2)
        _expect_mark(page, "✓", second)
        type_text("zzz")
        field.press("Enter")
        _expect_mark(page, "✗", second)
        type_text("zzzz")
        _expect_no_mark_after_a_wait(page)
        page.get_by_role("button", name=re.compile("Next")).click()
        _expect_progress(page, 3)

        # the third word, right at once
        type_text(FORMS[_prompt(page)])
        field.press("Enter")
        sync_api.expect(page.get_by_text("Correct: 1 / 3")).to_be_visible(timeout=15000)
        sync_api.expect(page.get_by_role("button", name=re.compile("Errors"))).to_be_visible()
        sync_api.expect(page.get_by_role("heading", name=re.compile("The quiz"))).to_be_visible()  # the done screen keeps it
