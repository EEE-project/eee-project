"""A real-browser check of the `interactive_text` widget, `render_gloss_sheet` and the translator choice of the two translation exercises.

pytest cannot run the JavaScript inside the widget's `_esm` string, and the CSS that places the translation
card and the word sheet only means something in a browser. This test runs the demo notebook
(`examples/interactive_text_notebook.py`) with `marimo run`, opens it in Chromium at a phone width and at a
wide width, taps the words, switches the stanza, the translation and the interface language the way a lesson
does, and does it once more in marimo's dark theme (the highlights are pale and the inherited text is light there).
The exercises of its last section need a browser too: a new choice of translators redraws them through the kernel.

Run:
    uv run pytest tests/integration/test_interactive_text_browser.py -m integration -v

Needs `playwright` (`pip install playwright`; its browsers need not be installed) and a Chromium: point
`EEE_CHROMIUM` at the binary, or have `chromium` on the PATH, or one under `/opt/pw-browsers`. Without
them the tests are skipped.
"""
import contextlib
import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

sync_api = pytest.importorskip("playwright.sync_api")

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "interactive_text_notebook.py"
PHONE, WIDE = 390, 1000
# in the demo: the widget with the translation card, and its translation dropdown (the only one with a blank entry)
STANZA = ".eee-stanza-wrap"
TRANSLATION = "select"


@pytest.fixture(scope="module")
def base_url(serve_demo):
    return serve_demo(EXAMPLE)


@pytest.fixture(scope="module")
def dark_url(serve_demo):
    return serve_demo(EXAMPLE, "dark")


@contextlib.contextmanager
def _page(browser, base_url, width):
    ctx = browser.new_context(viewport={"width": width, "height": 844})
    page = ctx.new_page()
    try:
        page.goto(base_url, wait_until="load")
        page.wait_for_selector(f"{STANZA} .gk-word", timeout=60000)
        page.wait_for_timeout(500)
        yield page
    finally:
        ctx.close()


def _box(page, selector):
    return page.locator(selector).first.bounding_box()


def _settle(page):
    page.wait_for_timeout(1500)  # a tap goes to the kernel and back


def _sheet(page):
    return page.evaluate(
        """() => {
            const el = document.querySelector('.eee-sheet');
            const cs = getComputedStyle(el);
            return {cls: el.className, position: cs.position, display: cs.display, text: el.innerText};
        }"""
    )


def _luminance(rgb):
    def channel(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a, b):
    """WCAG contrast ratio of two [r, g, b] colours."""
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# every colour is read as [r, g, b] whatever notation the browser reports it in (rgb(), color(srgb ...))
_RGB_JS = """
    const g = document.createElement('canvas').getContext('2d');
    const rgb = css => { g.fillStyle = '#000'; g.fillStyle = css; g.fillRect(0, 0, 1, 1); return [...g.getImageData(0, 0, 1, 1).data].slice(0, 3); };
"""


def _paint(locator):
    """Text, background, outline and underline colour of one element, as computed by the browser."""
    return locator.evaluate(
        "el => {" + _RGB_JS + """
            const cs = getComputedStyle(el);
            return {color: rgb(cs.color), background: rgb(cs.backgroundColor), outline: rgb(cs.outlineColor),
                    underline: rgb(cs.borderBottomColor)};
        }"""
    )


def _page_background(page):
    return page.evaluate("() => {" + _RGB_JS + " return rgb(getComputedStyle(document.body).backgroundColor); }")


def _require_theme(page, dark):
    """The theme comes from a config file of the test's own; a `~/.marimo.toml` of the developer would win over it."""
    if (_luminance(_page_background(page)) < 0.1) != dark:
        pytest.skip("marimo did not take the theme from the test's config")


LABELS = Path(__file__).resolve().parents[2] / "src" / "eee_project" / "data" / "labels"


def _label(key, lang):
    """A row of ui-<lang>.tsv, so that the test does not repeat the wording of the labels."""
    for line in (LABELS / f"ui-{lang}.tsv").read_text(encoding="utf-8").splitlines():
        name, _, text = line.partition("\t")
        if name == key:
            return text
    raise KeyError(key)


def _dropdown_with(page, option_text):
    """The first dropdown that offers `option_text` (the demo has a second language dropdown further down the page)."""
    return page.locator("select", has=page.locator("option", has_text=option_text)).first


def test_wrap_mode_wraps_each_line_with_a_hanging_indent_and_fits_a_phone(browser, base_url):
    with _page(browser, base_url, PHONE) as page:
        lines = page.locator(f"{STANZA} .eee-line")
        assert lines.count() == 2
        assert lines.first.evaluate("el => parseFloat(getComputedStyle(el).textIndent)") < 0
        assert _box(page, f"{STANZA} .eee-stanza")["width"] <= PHONE


def test_the_widget_keeps_its_rules_when_the_page_replaces_the_adopted_style_sheets(browser, base_url):
    with _page(browser, base_url, WIDE) as page:
        line = page.locator(f"{STANZA} .eee-line").first
        line.evaluate("el => { el.getRootNode().adoptedStyleSheets = []; }")  # what marimo's copyStyles() does to a shadow root
        assert line.evaluate("el => parseFloat(getComputedStyle(el).textIndent)") < 0


def test_the_card_stands_under_the_poem_on_a_phone_and_beside_it_on_a_wide_page(browser, base_url):
    with _page(browser, base_url, PHONE) as page:
        greek, card = _box(page, f"{STANZA} .eee-itext"), _box(page, f"{STANZA} .eee-tr")
        assert card["y"] >= greek["y"] + greek["height"] - 1
    with _page(browser, base_url, WIDE) as page:
        greek, card = _box(page, f"{STANZA} .eee-itext"), _box(page, f"{STANZA} .eee-tr")
        assert card["x"] >= greek["x"] + greek["width"] - 1
        assert abs(card["y"] - greek["y"]) < 5


def test_the_card_shows_no_star_and_a_noted_word_looks_like_a_link(browser, base_url):
    with _page(browser, base_url, WIDE) as page:
        assert page.locator(f"{STANZA} .eee-star").count() == 0
        assert "*" not in page.locator(f"{STANZA} .eee-tr").inner_text()
        note = page.locator(f"{STANZA} .gk-note").first
        assert note.evaluate("el => getComputedStyle(el).cursor") == "pointer"
        assert note.evaluate("el => getComputedStyle(el).borderBottomStyle") == "dotted"
        assert _paint(note)["color"] == [43, 108, 196]  # the colour of a link, not the colour of the text around it


def test_a_tap_on_a_noted_word_shows_its_note_and_a_tap_on_a_greek_word_replaces_it(browser, base_url):
    with _page(browser, base_url, WIDE) as page:
        notes = page.locator(f"{STANZA} .gk-note")
        assert notes.count() == 3  # man, turns, wandered
        notes.first.click()
        _settle(page)
        assert page.locator(f"{STANZA} .gk-note.active").count() == 1
        assert page.locator(f"{STANZA} .gk-word.active").count() == 0
        sheet = _sheet(page)
        assert "Margin note" in sheet["text"] and "the poem's first noun" in sheet["text"]
        assert "table" not in sheet["text"].lower()

        page.locator(f"{STANZA} .gk-word", has_text="ἔπερσεν").first.click()
        _settle(page)
        assert page.locator(f"{STANZA} .gk-note.active").count() == 0
        assert page.locator(f"{STANZA} .gk-word.active").count() == 1
        assert "Margin note" not in _sheet(page)["text"]
        assert page.locator(".eee-sheet table").count() == 1


def test_a_note_opens_from_the_keyboard(browser, base_url):
    with _page(browser, base_url, WIDE) as page:
        page.locator(f"{STANZA} .gk-note").nth(2).focus()
        page.keyboard.press("Enter")
        _settle(page)
        assert "was driven off course" in _sheet(page)["text"]


def test_the_sheet_is_fixed_to_the_screen_on_a_phone_and_in_the_page_on_a_wide_page(browser, base_url):
    for width, position in ((PHONE, "fixed"), (WIDE, "static")):
        with _page(browser, base_url, width) as page:
            page.locator(f"{STANZA} .gk-word", has_text="ἔπερσεν").first.click()
            _settle(page)
            sheet = _sheet(page)
            assert sheet["position"] == position and " on" in f" {sheet['cls']}"


def test_a_closed_sheet_opens_again_for_the_next_word(browser, base_url):
    with _page(browser, base_url, PHONE) as page:
        notes = page.locator(f"{STANZA} .gk-note")
        notes.first.click()
        _settle(page)
        page.locator(".eee-sheet-close").click()
        assert _sheet(page)["display"] == "none"
        notes.nth(1).click()
        _settle(page)
        sheet = _sheet(page)
        assert sheet["display"] != "none" and "τρόποι" in sheet["text"]


def test_on_a_phone_the_badge_of_marimo_is_hidden_while_the_sheet_is_open(browser, base_url):
    # marimo draws its "made with marimo" badge on a static or WASM page only, above every cell output: the test puts
    # an element with the attributes of that badge where marimo puts it (`marimo run` draws none)
    with _page(browser, base_url, PHONE) as page:
        page.evaluate(
            """() => {
                const badge = document.createElement('div');
                badge.className = 'fixed bottom-0 right-0 z-50 print:hidden';
                badge.dataset.testid = 'watermark';
                badge.textContent = 'made with marimo';
                document.querySelector('#App').parentElement.appendChild(badge);
            }"""
        )
        badge = page.locator("[data-testid=watermark]")
        assert badge.is_visible()
        page.locator(f"{STANZA} .gk-note").first.click()
        _settle(page)
        assert _sheet(page)["position"] == "fixed" and not badge.is_visible()  # it covered the last line and the close button
        page.locator(".eee-sheet-close").click()
        assert badge.is_visible()


def test_a_pick_in_the_period_dropdown_keeps_the_sheet(browser, base_url):
    with _page(browser, base_url, WIDE) as page:
        page.locator(f"{STANZA} .gk-word", has_text="ἔπερσεν").first.click()
        _settle(page)
        period = page.locator(".eee-sheet select")
        options = period.evaluate("s => [...s.options].map(o => o.value)")
        assert len(options) == 2
        period.select_option(options[1])
        _settle(page)
        assert page.locator(".eee-sheet select").evaluate("s => s.value") == options[1]
        assert _sheet(page)["cls"].split()[-1] == "on"


def test_the_blank_translation_entry_removes_the_card(browser, base_url):
    with _page(browser, base_url, WIDE) as page:
        picker = page.locator(TRANSLATION, has=page.locator("option", has_text="with margin notes"))
        assert page.locator(f"{STANZA} .eee-tr").count() == 1
        _settle(page)  # the other cells have drawn their poems
        poem_lines = page.locator(".eee-itext.wrap .eee-line")  # the lines of every wrapped poem on the page
        lines_before = poem_lines.count()
        assert lines_before >= 2  # the 2 lines of the stanza at least
        picker.select_option("--")
        _settle(page)
        assert page.locator(f"{STANZA} .eee-tr").count() == 0
        assert poem_lines.count() == lines_before  # the poem stays, without the grid around it


def test_in_a_dark_theme_the_chosen_word_and_note_stay_readable(browser, dark_url):
    with _page(browser, dark_url, WIDE) as page:
        _require_theme(page, dark=True)
        page.locator(f"{STANZA} .gk-note").first.click()
        _settle(page)
        note = _paint(page.locator(f"{STANZA} .gk-note.active"))
        assert _contrast(note["color"], note["background"]) >= 7
        page.locator(f"{STANZA} .gk-word", has_text="ἔπερσεν").first.click()
        _settle(page)
        word = _paint(page.locator(f"{STANZA} .gk-word.active"))
        assert _contrast(word["color"], word["background"]) >= 7


def test_in_a_dark_theme_the_focus_ring_and_the_noted_words_show_against_the_page(browser, dark_url):
    with _page(browser, dark_url, WIDE) as page:
        _require_theme(page, dark=True)
        page_background = _page_background(page)
        word, note = page.locator(f"{STANZA} .gk-word").nth(1), page.locator(f"{STANZA} .gk-note").nth(1)
        word.focus()
        assert _contrast(_paint(word)["outline"], page_background) >= 3
        note.focus()
        assert _contrast(_paint(note)["outline"], page_background) >= 3
        # a noted word is text now (the star is gone): it needs the contrast of text
        assert _contrast(_paint(note)["color"], page_background) >= 4.5


def test_in_a_light_theme_the_focus_ring_keeps_its_navy(browser, base_url):
    with _page(browser, base_url, WIDE) as page:
        _require_theme(page, dark=False)
        word, note = page.locator(f"{STANZA} .gk-word").nth(1), page.locator(f"{STANZA} .gk-note").nth(1)
        word.focus()
        assert _paint(word)["outline"] == [0, 61, 130]
        note.focus()
        assert _paint(note)["outline"] == [0, 61, 130]
        assert _paint(note)["color"] == [43, 108, 196]
        assert _contrast(_paint(note)["color"], _page_background(page)) >= 4.5


def test_the_phone_sheet_takes_the_background_of_the_theme(browser, base_url, dark_url):
    for url, dark in ((base_url, False), (dark_url, True)):
        with _page(browser, url, PHONE) as page:
            _require_theme(page, dark=dark)
            page.locator(f"{STANZA} .gk-word", has_text="ἔπερσεν").first.click()
            _settle(page)
            sheet = _paint(page.locator(".eee-sheet").first)
            assert (_luminance(sheet["background"]) < 0.1) == dark
            assert _contrast(sheet["color"], sheet["background"]) >= 7


def test_the_sheet_before_any_tap_shows_its_hint_as_text_not_as_markdown_source(browser, base_url):
    with _page(browser, base_url, WIDE) as page:
        sheet = _sheet(page)
        assert "on" not in sheet["cls"].split()  # no word is chosen: a block under the text, not a sheet
        assert "Select a word" in sheet["text"] and "*" not in sheet["text"]
        assert page.locator(".eee-sheet em").count() == 1


def test_the_row_of_dropdowns_wraps_on_a_phone_and_stays_on_one_row_on_a_wide_page(browser, base_url):
    for width, wraps in ((PHONE, True), (WIDE, False)):
        with _page(browser, base_url, width) as page:
            boxes = [_dropdown_with(page, text).bounding_box() for text in ("1.3-5", "with margin notes", "Русский")]
            assert all(b["x"] + b["width"] <= width for b in boxes)
            rows = max(b["y"] for b in boxes) - min(b["y"] for b in boxes)
            assert (rows > 10) == wraps, boxes


def test_a_second_stanza_has_its_own_lines_notes_and_words(browser, base_url):
    with _page(browser, base_url, WIDE) as page:
        _dropdown_with(page, "1.3-5").select_option("1.3-5")
        _settle(page)
        assert page.locator(f"{STANZA} .eee-line").count() == 3   # 3 Greek lines ...
        assert page.locator(f"{STANZA} .eee-tr-line").count() == 2  # ... for a translation of 2 lines
        assert page.locator(f"{STANZA} .gk-note").count() == 3  # cities, pains, homecoming
        assert page.locator(f"{STANZA} .gk-word").count() == 4  # only the words the lesson can gloss are clickable

        page.locator(f"{STANZA} .gk-note").nth(2).click()
        _settle(page)
        assert "the return home" in _sheet(page)["text"]

        page.locator(f"{STANZA} .gk-word", has_text="ἴδεν").first.click()
        _settle(page)
        assert "saw" in _sheet(page)["text"]
        assert page.locator(".eee-sheet select").evaluate("s => s.options.length") == 2  # two periods attest ἴδεν


def test_the_interface_language_changes_the_labels_and_the_meanings_of_the_sheet(browser, base_url):
    with _page(browser, base_url, WIDE) as page:
        for lang, name, meaning in (("ru", "Русский", "разрушил"), ("el", "Ελληνικά", "κατέστρεψε")):
            _dropdown_with(page, name).select_option(label=name)
            _settle(page)
            page.locator(f"{STANZA} .gk-word", has_text="ἔπερσεν").first.click()
            _settle(page)
            text = _sheet(page)["text"]
            assert meaning in text and _label("gloss_panel_era_caption", lang).strip("*") in text
            # the period, the line under it and the head of the table speak the language too
            assert _label("grc_lex_descr_homer", lang) in text and _label("grc_tense_aai", lang) in text
            assert "homer lexicon" not in text and page.locator(".eee-sheet select").evaluate("s => s.options[0].text") == _label("grc_period_homer", lang)
            # the margin notes are English only, so no note to tap here: the note label per language is a unit test of render_gloss_sheet


def test_the_translation_follows_the_interface_language(browser, base_url):
    # the section offers the translators of the language: Russian and Greek have the KB's crib and real translators, not the English text
    english, ru_text, el_text = "Tell me, Muse", "Муза, скажи мне о том многоопытном муже", "Τον άνδρα, μούσα, λέγε μου"
    with _page(browser, base_url, WIDE) as page:
        assert english in page.locator(f"{STANZA} .eee-tr").inner_text()
        for name, option, shown, hidden in (("Русский", "Жуковский", ru_text, english), ("Ελληνικά", "Πολυλάς", el_text, ru_text)):
            _dropdown_with(page, name).select_option(label=name)
            _settle(page)
            card = page.locator(f"{STANZA} .eee-tr").inner_text()
            assert shown in card and hidden not in card
            assert _dropdown_with(page, option).evaluate("s => s.options[s.selectedIndex].text") == option  # the 2nd of the list is chosen
        crib = _label("interlinear_label", "el")
        assert _dropdown_with(page, option).evaluate("s => [...s.options].map(o => o.text)") == ["--", crib, "Πολυλάς"]
        _dropdown_with(page, "English").select_option(label="English")
        _settle(page)
        assert english in page.locator(f"{STANZA} .eee-tr").inner_text()


_DEEP_TEXT = """() => { const out = []; const walk = (n) => {
    if (n.nodeType === Node.TEXT_NODE) { const t = n.textContent.trim(); if (t) out.push(t); return; }
    if (n.shadowRoot) walk(n.shadowRoot);
    for (const c of n.childNodes) walk(c); };
    walk(document.body); return out.join("\\n"); }"""


def _text_when(page, ready):
    """The text of the whole page (shadow DOM included) once `ready(text)` holds; a change of language rebuilds several cells."""
    for _ in range(80):
        text = page.evaluate(_DEEP_TEXT)
        if ready(text):
            return text
        page.wait_for_timeout(250)
    raise AssertionError("the page never showed what the test waited for")


def test_the_labels_the_presence_exercise_and_the_mixed_notes_follow_their_language_selectors(browser, base_url):
    with _page(browser, base_url, WIDE) as page:
        # the first selector: the dropdown labels (from the label files) and the translators of the presence exercise
        for name, lang, quoted in (("Русский", "ru", ("— Жуковский", "— Вересаев")), ("Ελληνικά", "el", ("— Πολυλάς",))):
            _dropdown_with(page, name).select_option(label=name)
            text = _text_when(page, lambda t: any(q in t for q in quoted))
            assert _label("stanza_label", lang) in text and _label("translation_label", lang).rstrip(":") in text
            assert "— Pope" not in text and "— Murray" not in text
        _dropdown_with(page, "English").select_option(label="English")
        text = _text_when(page, lambda t: "— Pope" in t or "— Murray" in t)
        assert _label("stanza_label", "en") in text and "— Πολυλάς" not in text
        # the second selector (the mixed_language_notes section further down): its own translator dropdown follows it
        second = page.locator("select", has=page.locator("option", has_text="Русский")).nth(1)
        for name, option, shown in (("Русский", "Жуковский", "О муже мне расскажи"), ("Ελληνικά", "Πολυλάς", "Τον άντρα σε μένα πες")):
            second.select_option(label=name)
            text = _text_when(page, lambda t: shown in t)
            assert page.locator("select", has=page.locator("option", has_text=option)).count() >= 1
        second.select_option(label="English")
        _text_when(page, lambda t: "О муже мне расскажи" not in t and "Τον άντρα σε μένα πες" not in t)


# ── the two translation exercises under the text: the choice of translators ──


def _exercise_radios_shown(page, timeout):
    """The direction radio, the question of the stanza match and the yes/no radio of the second exercise are on the page."""
    page.wait_for_function("() => document.querySelectorAll('marimo-radio').length >= 3", timeout=timeout)


def test_a_choice_of_fewer_translators_than_an_exercise_needs_shows_its_message_in_place_of_the_exercise(browser, base_url):
    msg2, msg1 = _label("stanza_match_min_translators", "en"), _label("presence_min_translators", "en")

    def toggle(page, nth, *names):
        page.locator("marimo-multiselect").nth(nth).locator("button").first.click()
        page.wait_for_timeout(700)
        for name in names:
            page.locator("[role=option]").filter(has_text=re.compile(rf"^\s*{re.escape(name)}\s*$")).first.click()
            page.wait_for_timeout(500)
        page.keyboard.press("Escape")

    def options(page, nth):
        return page.evaluate(f"() => JSON.parse(document.querySelectorAll('marimo-multiselect')[{nth}].getAttribute('data-options'))")

    with _page(browser, base_url, WIDE) as page:
        page.wait_for_function("() => document.querySelectorAll('marimo-multiselect').length >= 2", timeout=90000)
        _exercise_radios_shown(page, 90000)
        match, presence = options(page, 0), options(page, 1)  # each exercise has its own choice of translators
        assert len(match) == 2 and presence == ["Pope", "Murray"]
        toggle(page, 0, match[1])  # one translator: too few for the stanza match; "the word in the translation" keeps its own
        page.get_by_text(msg2).wait_for(timeout=20000)
        assert page.get_by_text(msg1).count() == 0 and page.locator("marimo-radio").count() == 2  # the direction radio and the yes/no radio
        toggle(page, 1, *presence)  # no translator for "the word in the translation"
        page.get_by_text(msg1).wait_for(timeout=20000)
        assert page.get_by_text(msg2).count() == 1
        toggle(page, 0, match[1])
        toggle(page, 1, *presence)  # both choices full again: the exercises are back
        page.get_by_text(msg2).wait_for(state="detached", timeout=20000)
        page.get_by_text(msg1).wait_for(state="detached", timeout=20000)
        _exercise_radios_shown(page, 20000)


def _counters(page):
    """The progress lines of the two exercises, in page order: the stanza match, then "the word in the translation"."""
    done = re.escape(_label("quiz_progress_correct", "en"))
    return [t.replace("\n", " ") for t in page.get_by_text(re.compile(rf"\d+\s*/\s*\d+\s*—\s*{done}")).all_inner_texts()]


def _answer(page, which):
    """Pick an answer: a long option of the stanza match (which=0), or yes/no of the second exercise (which=1)."""
    radios = page.get_by_role("radio")
    values = radios.evaluate_all("els => els.map(e => e.getAttribute('value'))")
    pool = [i for i, v in enumerate(values) if (v and len(v) > 25 if which == 0 else v in ("yes", "no"))]
    radios.nth(pool[0]).click()


@pytest.mark.parametrize("which", [0, 1], ids=["stanza match", "word in the translation"])
def test_a_click_on_next_with_no_answer_is_not_read_again_at_the_next_answer(browser, base_url, which):
    """The Next button keeps its click count until its cell runs again: before 1.27.6 the answer after an empty click jumped to the next question."""
    with _page(browser, base_url, WIDE) as page:
        _exercise_radios_shown(page, 90000)
        before = _counters(page)[which]
        page.get_by_role("button", name="Next", exact=True).nth(which).click()  # no answer: nothing advances
        _settle(page)
        assert _counters(page)[which] == before
        _answer(page, which)
        _settle(page)
        assert _counters(page)[which] == before


# ── a change of the interface language builds the widgets again; the choices that every language has stay ──


def _chosen(menu):
    return menu.evaluate("s => s.options[s.selectedIndex].text")


def test_a_new_language_keeps_the_stanza(browser, base_url):
    with _page(browser, base_url, WIDE) as page:
        _dropdown_with(page, "1.3-5").select_option("1.3-5")
        _settle(page)
        _dropdown_with(page, "Русский").select_option(label="Русский")
        _text_when(page, lambda t: "— Жуковский" in t)  # the page is in the new language
        _settle(page)  # a lost stanza shows only after the cells have run again
        assert _chosen(_dropdown_with(page, "1.3-5")) == "1.3-5"
        assert page.locator(f"{STANZA} .eee-line").count() == 3


def _tap_word(page, word="ἔπερσεν"):
    page.locator(f"{STANZA} .gk-word", has_text=word).first.click()
    _settle(page)


def _to_russian(page):
    _dropdown_with(page, "Русский").select_option(label="Русский")
    _text_when(page, lambda t: "— Жуковский" in t)  # the page is in the new language
    _settle(page)  # a lost choice shows only after the cells have run again


def test_a_new_language_keeps_the_clicked_word_and_the_picked_period(browser, base_url):
    with _page(browser, base_url, WIDE) as page:
        _tap_word(page)
        period = page.locator(".eee-sheet select")
        period.select_option(index=1)
        _settle(page)
        _to_russian(page)
        assert page.locator(f"{STANZA} .gk-word.active").all_inner_texts() == ["ἔπερσεν·"]
        sheet = _sheet(page)
        assert "on" in sheet["cls"].split() and "разрушил" in sheet["text"]
        assert _label("grc_lex_descr_lsj", "ru") in sheet["text"]  # the table of the 2nd period
        assert page.locator(".eee-sheet select").evaluate("s => [s.selectedIndex, s.options[1].text]") == [1, _label("grc_period_lsj", "ru")]


def test_a_new_translation_keeps_the_clicked_word_and_a_new_stanza_drops_it(browser, base_url):
    with _page(browser, base_url, WIDE) as page:
        _tap_word(page)
        page.locator(TRANSLATION, has=page.locator("option", has_text="with margin notes")).select_option("--")
        _settle(page)
        assert page.locator(".eee-itext.wrap .gk-word.active").count() == 1  # without a translation there is no card around the poem
        _dropdown_with(page, "1.3-5").select_option("1.3-5")
        _settle(page)
        assert page.locator(".eee-itext.wrap .gk-word.active").count() == 0
        assert "Select a word" in _sheet(page)["text"]


def test_on_a_phone_a_closed_sheet_stays_closed_after_a_new_language(browser, base_url):
    with _page(browser, base_url, PHONE) as page:
        _tap_word(page)
        page.locator(".eee-sheet-close").click()
        _to_russian(page)
        assert _sheet(page)["display"] == "none"
        assert page.locator(f"{STANZA} .gk-word.active").count() == 1


def test_a_chosen_comment_card_stays_after_a_new_translation_and_language(browser, base_url):
    with _page(browser, base_url, WIDE) as page:
        page.locator("label[for=mxr1]").click()
        translator, language = page.locator("select").nth(-2), page.locator("select").nth(-1)  # the dropdowns of the last section
        translator.select_option(index=1)
        _settle(page)
        sync_api.expect(page.locator("input#mxr1")).to_be_checked()
        language.select_option(label="Русский")
        _text_when(page, lambda t: "О муже мне расскажи" in t)
        _settle(page)
        sync_api.expect(page.locator("input#mxr1")).to_be_checked()


def test_the_translation_of_the_poem_stands_under_it_on_a_phone_and_beside_it_on_a_wide_page(browser, base_url):
    def columns(page):
        page.wait_for_selector(".mxt", timeout=60000)
        return _box(page, ".mxt > div:nth-child(1)"), _box(page, ".mxt > div:nth-child(2)")

    with _page(browser, base_url, PHONE) as page:
        greek, translation = columns(page)
        assert translation["y"] >= greek["y"] + greek["height"] - 1
        assert translation["x"] + translation["width"] <= PHONE
    with _page(browser, base_url, WIDE) as page:
        greek, translation = columns(page)
        assert translation["x"] >= greek["x"] + greek["width"] - 1
        assert abs(translation["y"] - greek["y"]) < 5


def _poem_html():  # the block as a lesson draws it, without the marimo page around it
    import marimo as mo

    from eee_project import mixed_language_notes

    stanza = {"ref": "1", "lines": ["Σα βγεις στον πηγαιμό για την Ιθάκη,", "να εύχεσαι νάναι μακρύς ο δρόμος,"],
              "translations": {"A": "When you set out for Ithaca,\nwish that the road be long,"}}
    return mixed_language_notes(mo, stanzas=[stanza], translator="A", notes=[{"fragments": "πηγαιμό", "en": "a note", "ru": "", "el": ""}]).text


@pytest.mark.parametrize("parent", ['<div style="display:flex">{}</div>', '<div style="display:inline-block">{}</div>'], ids=["flex row", "inline-block"])
def test_the_poem_block_keeps_its_width_in_a_parent_that_is_as_wide_as_its_content(browser, parent):
    # container-type: inline-size would draw the block 0 px wide here, as in an mo.hstack
    page = browser.new_page(viewport={"width": WIDE, "height": 700})
    try:
        page.set_content(f'<body style="margin:0">{parent.format(_poem_html())}</body>')
        block, translation = _box(page, ".mxc"), _box(page, ".mxt > div:nth-child(2)")
        assert block["width"] > 300
        assert translation["x"] + translation["width"] <= block["x"] + block["width"] + 1  # beside or under, never past the block
    finally:
        page.close()


def test_the_translation_goes_under_the_greek_lines_when_it_would_get_less_than_14rem(browser):
    page = browser.new_page(viewport={"width": 1400, "height": 700})
    try:
        def columns(block_width):
            page.set_content(f'<body style="margin:0"><div style="width:{block_width}px">{_poem_html()}</div></body>')
            return _box(page, ".mxt > div:nth-child(1)"), _box(page, ".mxt > div:nth-child(2)")

        greek_width = round(columns(1000)[0]["width"])
        gap, rem = 24, 16  # column-gap 1.5rem; 14rem = 224 px
        greek, translation = columns(greek_width + gap + 100)  # the Greek fits, 100 px are left for the translation
        assert translation["y"] >= greek["y"] + greek["height"] - 1
        greek, translation = columns(greek_width + gap + 14 * rem + 100)  # 14rem and more are left
        assert translation["x"] >= greek["x"] + greek["width"] - 1
        assert abs(translation["y"] - greek["y"]) < 5
    finally:
        page.close()


def test_a_new_language_keeps_the_exercise_direction(browser, base_url):
    with _page(browser, base_url, WIDE) as page:
        _exercise_radios_shown(page, 90000)
        page.get_by_role("radio", name=_label("stanza_match_toggle_tr_to_grc", "en"), exact=True).click()
        _settle(page)
        _dropdown_with(page, "Русский").select_option(label="Русский")
        reverse = page.get_by_role("radio", name=_label("stanza_match_toggle_tr_to_grc", "ru"), exact=True)
        sync_api.expect(reverse).to_be_visible(timeout=20000)
        _settle(page)
        sync_api.expect(reverse).to_be_checked()
