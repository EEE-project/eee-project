"""A real-browser check of «Errors» and of the exercise title: the stanza, presence and word quizzes, and a verb drill.

Run:
    uv run pytest tests/integration/test_errors_button_browser.py -m integration -v

Needs the same Playwright and Chromium as `test_paradigm_form_browser.py`; the verb drill needs `modern_greek_backend_eee`.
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
    gu = GreekUtils(mo_module=mo)
    DATA = ITEMS
    return DATA, gu, mo


@app.cell
def _(mo):
    cv, set_cv = mo.state(None)
    remaining, set_remaining = mo.state(None)
    score, set_score = mo.state({"correct": 0, "total": 0})
    history, set_history = mo.state([])
    future, set_future = mo.state([])
    restore, set_restore = mo.state(None)
    return cv, future, history, remaining, restore, score, set_cv, set_future, set_history, set_remaining, set_restore, set_score


@app.cell
def _(DATA, cv, gu, history, remaining, restore):
    choice, next_btn, prev_btn, *extra = WIDGETS
    return choice, extra, next_btn, prev_btn


@app.cell
def _(gu, history):
    retry_btn = gu.word_retry_button(history(), lang="en")
    return (retry_btn,)


@app.cell
def _(DATA, choice, cv, extra, future, gu, history, next_btn, prev_btn, remaining, restore, retry_btn, score, set_cv,
      set_future, set_history, set_remaining, set_restore, set_score):
    gu.FORM(
        cv, set_cv, remaining, set_remaining, score, set_score, restore, set_restore, history, set_history,
        future, set_future, choice, next_btn, prev_btn, *extra, ARGS, lang="en", title="## The quiz", retry_btn=retry_btn,
    )
    return


if __name__ == "__main__":
    app.run()
'''
DRILL = '''import marimo

app = marimo.App()


@app.cell
def _():
    import marimo as mo
    import eee_project as eee
    from eee_project.notebook_utils import GreekUtils
    from modern_greek_backend_eee import ModernGreekBackend
    backend = ModernGreekBackend()
    eee.register_backend("el", backend)
    gu = GreekUtils(backend, mo, None, eee_module=eee)
    WORDS = [{"Word": "γράφω", "Translation": "write"}, {"Word": "διαβάζω", "Translation": "read"}]
    return WORDS, gu, mo


@app.cell
def _(WORDS, gu):
    (words, set_words, hist, set_hist, msg, set_msg, cap, set_cap, entered, set_entered, sub_cnt, set_sub_cnt,
     prev_cnt, set_prev_cnt, nxt_cnt, set_nxt_cnt, enter_cnt, set_enter_cnt,
     restart_cnt, set_restart_cnt) = gu.make_paradigm_drill_state(list(WORDS))
    errors, set_errors, retry_cnt, set_retry_cnt = gu.make_error_tracking_state()
    return (cap, enter_cnt, entered, errors, hist, msg, nxt_cnt, prev_cnt, restart_cnt, retry_cnt, set_cap,
            set_enter_cnt, set_entered, set_errors, set_hist, set_msg, set_nxt_cnt, set_prev_cnt, set_restart_cnt,
            set_retry_cnt, set_sub_cnt, set_words, sub_cnt, words)


@app.cell
def _(entered, gu, hist, set_enter_cnt, set_nxt_cnt, set_prev_cnt, words):
    cv = words()[0] if words() else None
    meta = gu.verb_drill_meta(cv["Word"], "present") if cv else None
    form, prev_btn, nxt_btn, restart_btn = gu.paradigm_drill_widgets(
        labels=gu.verb_slot_labels(meta.active_slots if meta else None),
        values=entered().get(cv["Word"]) if cv else None,
        history_len=len(hist()), remaining_len=len(words()), lang="en")
    set_prev_cnt(0)
    set_nxt_cnt(0)
    set_enter_cnt(0)
    return cv, form, meta, nxt_btn, prev_btn, restart_btn


@app.cell
def _(cap, cv, form, gu, set_sub_cnt):
    check_btn = gu.dirty_check_button(form, cap, cv, "verb_word", word_key="Word", label="Check")
    set_sub_cnt(0)
    return (check_btn,)


@app.cell
def _(errors, gu):
    retry_btn = gu.retry_mistakes_button(errors(), lang="en")
    return (retry_btn,)


@app.cell
def _(WORDS, cap, check_btn, cv, enter_cnt, entered, errors, form, gu, hist, meta, msg, nxt_btn, nxt_cnt, prev_btn,
      prev_cnt, restart_btn, restart_cnt, retry_btn, retry_cnt, set_cap, set_enter_cnt, set_entered, set_errors,
      set_hist, set_msg, set_nxt_cnt, set_prev_cnt, set_restart_cnt, set_retry_cnt, set_sub_cnt, set_words, sub_cnt,
      words):
    out = gu.verb_paradigm_drill_form(
        words, set_words, hist, set_hist, msg, set_msg, cap, set_cap, entered, set_entered,
        sub_cnt, set_sub_cnt, prev_cnt, set_prev_cnt, nxt_cnt, set_nxt_cnt, enter_cnt, set_enter_cnt,
        restart_cnt, set_restart_cnt, cv, form, check_btn, prev_btn, nxt_btn, restart_btn,
        vocab=WORDS, verb_meta=meta, tense="present", word_key="Word", meaning_key="Translation",
        meaning_label="Translation", title="## The drill", done_message="Done", lang="en",
        get_errors=errors, set_errors=set_errors, get_retry_cnt=retry_cnt, set_retry_cnt=set_retry_cnt,
        retry_btn=retry_btn)
    out
    return


if __name__ == "__main__":
    app.run()
'''
_COMMON = "cv=cv(), remaining=remaining(), restore_entry=restore(), history_len=len(history()), lang=\"en\""
_MARKS = ("✓ Correct", "✗ Incorrect")
# id: (the form, its widgets, its items, the items as the form takes them, {what a question shows: (right, wrong)},
#      the marks of a right and of a wrong pick)
QUIZZES = {
    "stanza": (
        "stanza_match_form",
        f'gu.stanza_match_widgets(stanzas=DATA, direction="tr_to_grc", {_COMMON})',
        [{"ref": ref, "lines": [line], "translations": {"T": text}}
         for ref, line, text in (("a", "alpha line", "the first text"), ("b", "beta line", "the second text"))],
        'stanzas=DATA, direction="tr_to_grc"',
        {"the first text": ("alpha line", "beta line"), "the second text": ("beta line", "alpha line")},
        _MARKS,
    ),
    "presence": (
        "translation_presence_form",
        f"gu.translation_presence_widgets(items=DATA, {_COMMON})",
        [{"lemma": form, "form": form, "meaning": "m", "translator": "T", "passage": text, "source": "s", "reflected": answer}
         for form, text, answer in (("wordone", "the first passage", "yes"), ("wordtwo", "the second passage", "no"))],
        "items=DATA",
        {"the first passage": ("yes", "no"), "the second passage": ("no", "yes")},
        _MARKS,
    ),
    "words": (
        "word_quiz_form",
        f"gu.word_quiz_widgets(vocab=DATA, {_COMMON})",
        [{"meaning": "first meaning", "form": "alpha"}, {"meaning": "second meaning", "form": "beta"}],
        "vocab=DATA",
        {"first meaning": ("alpha", "beta"), "second meaning": ("beta", "alpha")},
        ("✓", "✗"),
    ),
}


@pytest.fixture(scope="module", params=list(QUIZZES))
def quiz(request, serve_demo, tmp_path_factory):
    form, widgets, items, args, questions, marks = QUIZZES[request.param]
    path = tmp_path_factory.mktemp("errors") / "errors_button_notebook.py"
    code = NOTEBOOK.replace("ITEMS", repr(items)).replace("WIDGETS", widgets).replace("FORM", form).replace("ARGS", args)
    path.write_text(code, encoding="utf-8")
    return serve_demo(path), questions, marks


class _Quiz:
    """One open quiz page."""

    def __init__(self, page, questions, marks):
        self.page, self.questions, self.marks = page, questions, marks
        self.title = page.get_by_role("heading", name=re.compile("The quiz"))
        self.errors = page.get_by_role("button", name=re.compile("Errors"))

    def see(self, text):
        sync_api.expect(self.page.get_by_text(text, exact=True)).to_be_visible(timeout=15000)

    def question(self):
        return next(text for text in self.questions if self.page.get_by_text(text).count())

    def pick(self, label, mark):
        self.page.get_by_role("radio", name=label, exact=True).click()
        sync_api.expect(self.page.get_by_text(re.compile(mark))).to_be_visible(timeout=15000)

    def answer(self, label, mark, then):
        self.pick(label, mark)
        self.page.get_by_role("button", name=re.compile("Next")).click()
        self.see(then)


@pytest.fixture
def quiz_page(open_page, quiz):
    url, questions, marks = quiz
    with open_page(url) as page:
        opened = _Quiz(page, questions, marks)
        sync_api.expect(opened.title).to_be_visible(timeout=90000)
        opened.see("1 / 2 — correct: 0")
        yield opened


def test_errors_repeats_what_was_not_passed_under_the_title(quiz_page):
    q = quiz_page
    right_mark, wrong_mark = q.marks
    first = q.question()
    right, wrong = q.questions[first]
    q.pick(wrong, wrong_mark)
    q.answer(right, right_mark, "2 / 2 — correct: 0")  # the right pick after a wrong one does not count
    q.answer(q.questions[q.question()][0], right_mark, "Correct: 1 / 2")
    sync_api.expect(q.title).to_be_visible()  # the done screen keeps it

    q.errors.click()
    q.see("1 / 1 — correct: 0")
    assert q.question() == first
    q.answer(right, right_mark, "Correct: 1 / 1")
    sync_api.expect(q.title).to_be_visible()  # also without the button
    sync_api.expect(q.errors).to_have_count(0)


@pytest.fixture(scope="module")
def drill_url(serve_demo, tmp_path_factory):
    pytest.importorskip("modern_greek_backend_eee")
    path = tmp_path_factory.mktemp("drill") / "errors_drill_notebook.py"
    path.write_text(DRILL, encoding="utf-8")
    return serve_demo(path)


@pytest.fixture
def drill_page(open_page, drill_url):
    with open_page(drill_url) as page:
        sync_api.expect(page.get_by_role("heading", name=re.compile("The drill"))).to_be_visible(timeout=90000)
        page.wait_for_selector("input.eee-para-inp", timeout=30000)
        yield page


def _wrong_check(page, text):
    page.locator("input.eee-para-inp").first.fill(text)
    page.wait_for_timeout(600)  # the widget sends its values 300 ms after the last key
    page.get_by_role("button", name="Check", exact=True).click()
    sync_api.expect(page.locator(".eee-para-note", has_text=f'"{text}"')).to_be_visible(timeout=15000)


def test_a_drill_counts_a_missed_word_once_and_keeps_its_title(drill_page):
    page = drill_page
    title = page.get_by_role("heading", name=re.compile("The drill"))
    nxt = page.get_by_role("button", name=re.compile("Next"))
    errors = page.get_by_role("button", name=re.compile("Errors"))
    see = lambda pattern: sync_api.expect(page.get_by_text(re.compile(pattern)).first).to_be_visible(timeout=15000)

    see("Translation: write")
    _wrong_check(page, "x1")
    _wrong_check(page, "x2")
    see("1 / 2 · ❌ 1")  # one word with a mistake, not two wrong tries
    nxt.click()
    see("Translation: read")
    page.wait_for_timeout(800)
    nxt.click()
    see("❌ 1 / 2")
    sync_api.expect(title).to_be_visible()

    errors.click()
    see("Translation: write")
    see("1 / 1")
    sync_api.expect(title).to_be_visible()
    page.wait_for_timeout(800)
    nxt.click()
    see("Done")
    sync_api.expect(title).to_be_visible()
    sync_api.expect(errors).to_have_count(0)
