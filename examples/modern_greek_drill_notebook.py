# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "marimo>=0.25.1",
#     "eee-project>=1.30.3",
#     "modern-greek-backend-eee>=1.0.0",
#     "pandas==3.0.5",
# ]
# ///
"""Modern Greek paradigm drill — verb / noun / adjective, with personal vocab upload.

Run standalone (fetches packages from PyPI):
    uv run marimo run examples/modern_greek_drill_notebook.py

Run from within the repo (uses local packages):
    uv run marimo edit examples/modern_greek_drill_notebook.py
"""

import marimo

__generated_with = "0.23.16"
app = marimo.App(width="medium")


@app.cell(hide_code=True)
def _():
    import marimo as mo
    import pandas as pd
    import eee_project as eee
    from eee_project import GreekUtils
    from modern_greek_backend_eee import ModernGreekBackend

    mg_backend = ModernGreekBackend()
    eee.register_backend("el", mg_backend)
    gu = GreekUtils(mg_backend, mo, pd, eee_module=eee)
    t_ui = gu.ui_label

    # Anywidget bridge for cross-page language persistence (localStorage).
    # Kept in its own cell, undisplayed here: a cell that both builds this
    # and displays/uses it elsewhere would rerun (and reset the bridge) on
    # every dependent re-render.
    bridge = eee.language_bridge(mo)
    return bridge, eee, gu, mo, pd, t_ui


@app.cell(hide_code=True)
def _(bridge, eee, mo):
    # Kept undisplayed here, in its own cell (not folded into the bridge
    # cell above): must take *bridge* as a parameter, not just reference it
    # via closure, so marimo reruns this cell -- rebuilding the dropdown
    # with the real persisted language -- once the browser's (async)
    # localStorage read completes.
    language_selector = eee.language_selector(mo, bridge)
    return (language_selector,)


@app.cell(hide_code=True)
def _(bridge, eee, language_selector, mo):
    eee.language_picker(mo, language_selector, bridge)
    return


@app.cell(hide_code=True)
def _(language_selector, mo, t_ui):
    _lang = language_selector.value
    mo.md(f"""
    # {t_ui("drill_title", _lang)}

    {t_ui("drill_description", _lang)}
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    # Built once, in a cell that reads no language: a new language leaves the chosen file and its "clear" link.
    file_upload = mo.ui.file(label="TSV")  # the same in every language; the translated sentence stands above it
    return (file_upload,)


@app.cell(hide_code=True)
def _(file_upload, language_selector, mo, t_ui):
    mo.vstack([mo.md(t_ui("load_tsv_label", language_selector.value)), file_upload])
    return


@app.cell(hide_code=True)
def _(kept, language_selector, mo, t_ui):
    _lang = language_selector.value
    _options = {
        t_ui("verb_test_topic", _lang): "verb",
        t_ui("noun_test_topic", _lang): "noun",
        t_ui("adj_test_topic", _lang): "adjective",
        t_ui("pron_test_topic", _lang): "pronoun",
    }
    pos_selector = mo.ui.radio(
        options=_options,
        value=kept.label(_options, "pos", next(iter(_options))),
        label=t_ui("pos_label", _lang),
        inline=False,
        on_change=kept.keep("pos"),
    )
    pos_selector
    return (pos_selector,)


@app.cell(hide_code=True)
def _(file_upload, gu, pd, pos_selector):
    DEFAULT_VOCAB = {
        "verb": [
            {"form": "γράφω", "meaning": "I write"},
            {"form": "διαβάζω", "meaning": "I read"},
            {"form": "μιλάω", "meaning": "I speak"},
        ],
        "noun": [
            {"form": "το μήνυμα", "meaning": "message"},
            {"form": "ο φίλος", "meaning": "friend"},
            {"form": "η γυναίκα", "meaning": "woman"},
        ],
        "adjective": [
            {"form": "καλός", "meaning": "good"},
            {"form": "μεγάλος", "meaning": "big"},
            {"form": "όμορφος", "meaning": "beautiful"},
        ],
        # Gendered pronouns only (Case x Number x Gender shape) -- see
        # PRONOUN_LEMMAS_GENDERED in modern_greek_inflexion_eee. κανένας is
        # singular-only (no plural at all); ίδιος has a full paradigm like
        # a regular adjective -- both drill correctly, on purpose, to show
        # the "no data for this slot" vs "has data" cases side by side.
        "pronoun": [
            {"form": "κανένας", "meaning": "any, no one's"},
            {"form": "ίδιος", "meaning": "the same"},
        ],
    }

    # An uploaded TSV always has Word/Translation columns regardless of the
    # currently-selected part of speech — the same uploaded list is reused
    # across all 3 POS tabs, matching modern-greek-eee's old behavior.
    uploaded_df = gu.load_data(file_upload, None)
    if uploaded_df is not None and not uploaded_df.empty:
        _rows = [
            {"Word": str(row["Word"]).strip(), "Translation": str(row["Translation"]).strip()}
            for _, row in uploaded_df.iterrows()
            if str(row.get("Word", "")).strip()
        ]
    else:
        _rows = [{"Word": w["form"], "Translation": w["meaning"]} for w in DEFAULT_VOCAB[pos_selector.value]]
    vocab_df = pd.DataFrame(_rows)
    return (vocab_df,)


@app.cell(hide_code=True)
def _(eee, mo):
    confirmed_vocab, set_confirmed_vocab = mo.state([])
    confirmed_tense, set_confirmed_tense = mo.state("present")
    # The user's choices, for widgets built again on a language change. A write to `kept` starts no rerun.
    kept = eee.KeptChoices(pos="noun", article=True, indefinite=False, full=False, tense="present", ticked={}, typed={})
    return confirmed_tense, confirmed_vocab, kept, set_confirmed_tense, set_confirmed_vocab


@app.cell(hide_code=True)
def _(gu, kept, language_selector, mo, t_ui):
    # Kept in their own cell, undisplayed here: a cell that both builds a
    # widget and displays/uses it conditionally elsewhere would rerun on
    # every dependent re-render -- these widgets must depend on *only*
    # language_selector (kept never changes as an object), not on vocab_table
    # or anything downstream of it. An earlier merge folded the switches into
    # the same cell as vocab_table-derived state, which silently reset
    # indefinite_toggle on any table-selection change.
    _lang = language_selector.value
    article_toggle = mo.ui.switch(
        label=t_ui("require_article_label", _lang), value=kept["article"],
        on_change=kept.keep("article"),
    )
    indefinite_toggle = mo.ui.switch(
        label=t_ui("indefinite_label", _lang), value=kept["indefinite"],
        on_change=kept.keep("indefinite"),
    )
    full_mode_toggle = mo.ui.switch(
        label=t_ui("full_paradigm_label", _lang), value=kept["full"],
        on_change=kept.keep("full"),
    )
    _tense_options = gu.tense_dropdown_options(_lang)
    tense_selector = mo.ui.dropdown(
        options=_tense_options,
        value=kept.label(_tense_options, "tense", next(iter(_tense_options))),
        label=t_ui("tense_label", _lang),
        on_change=kept.keep("tense"),
    )
    return article_toggle, full_mode_toggle, indefinite_toggle, tense_selector


@app.cell(hide_code=True)
def _(confirmed_tense, set_confirmed_tense, tense_selector):
    # Only a new tense is committed, as for the word list below: a change of the language also rebuilds the dropdown.
    if tense_selector.value != confirmed_tense():
        set_confirmed_tense(tense_selector.value)
    return


@app.cell(hide_code=True)
def _(kept, mo, vocab_df):
    # Column headers are always "Word"/"Translation" (not translated) -- this
    # table's own cell must not depend on language_selector. Making it do so
    # once caused a confirmed live regression: since this table's *value*
    # is the source vocab is derived from, and the drill state resets
    # whenever vocab's upstream cell reruns, a plain language switch would
    # silently wipe drill progress (hist/w4t) with no word-content change
    # at all.
    _words = tuple(vocab_df["Word"])  # each list keeps its own ticked rows
    vocab_table = mo.ui.table(
        vocab_df,
        selection="multi",
        initial_selection=kept["ticked"].get(_words, list(range(len(_words)))),  # all, until the user changes it
        on_change=lambda rows, words=_words: kept["ticked"].update({words: list(rows.index)}),
    )
    vocab_table
    return (vocab_table,)


@app.cell(hide_code=True)
def _(confirmed_vocab, set_confirmed_vocab, vocab_table):
    # Only commits a new vocab list when its *content* actually changed --
    # vocab_table rebuilds as a new object on every language switch (pos_selector
    # and file_upload both have translated labels, so they rebuild too, and jCtf
    # depends on both), but that's a cosmetic rebuild, not a real selection
    # change. Without this guard, crmA would re-derive vocab from the rebuilt
    # vocab_table and call gu.make_paradigm_drill_state() again on every language
    # switch, silently wiping hist/w4t/etc with no word-content change at all --
    # confirmed via a live regression test (hist wiped by a plain language
    # switch, no completion involved).
    if vocab_table.value is not None and not vocab_table.value.empty:
        _cols = list(vocab_table.value.columns)
        _new_vocab = [
            {"form": str(r[_cols[0]]).strip(), "meaning": str(r[_cols[1]]).strip()}
            for _, r in vocab_table.value.iterrows()
        ]
    else:
        _new_vocab = []

    if _new_vocab != confirmed_vocab():
        set_confirmed_vocab(_new_vocab)
    return


@app.cell(hide_code=True)
def _(confirmed_tense, confirmed_vocab, gu):
    confirmed_tense()  # read here: a new tense starts a new round
    vocab = confirmed_vocab()
    (w4t, set_w4t, hist, set_hist, msg, set_msg, cap, set_cap,
     entered, set_entered, sub_cnt, set_sub_cnt, prev_cnt, set_prev_cnt,
     nxt_cnt, set_nxt_cnt, entercnt, set_entercnt, restart_cnt,
     set_restart_cnt) = gu.make_paradigm_drill_state(vocab)
    (errors, set_errors, retry_cnt, set_retry_cnt) = gu.make_error_tracking_state()
    return (
        cap,
        entercnt,
        entered,
        errors,
        hist,
        msg,
        nxt_cnt,
        prev_cnt,
        restart_cnt,
        retry_cnt,
        set_cap,
        set_entercnt,
        set_entered,
        set_errors,
        set_hist,
        set_msg,
        set_nxt_cnt,
        set_prev_cnt,
        set_restart_cnt,
        set_retry_cnt,
        set_sub_cnt,
        set_w4t,
        sub_cnt,
        vocab,
        w4t,
    )


@app.cell(hide_code=True)
def _(
    article_toggle,
    full_mode_toggle,
    indefinite_toggle,
    mo,
    pos_selector,
    tense_selector,
):
    if pos_selector.value == "verb":
        _controls = tense_selector
    elif pos_selector.value == "noun":
        # indefinite_toggle only makes sense once article_toggle is on (its
        # own slots always require the indefinite article regardless of
        # article_toggle's value -- see noun_paradigm_drill_form's docstring)
        # -- hidden rather than disabled since mo.ui.switch has no disabled
        # state to toggle post-construction, and reconstructing it here to
        # vary a disabled= arg would tie its build cell to article_toggle,
        # which the comment on that cell warns against.
        _controls = mo.hstack(
            [article_toggle] + ([indefinite_toggle] if article_toggle.value else []),
            gap=1.5,
            wrap=True,
        )
    else:
        _controls = full_mode_toggle
    _controls
    return


@app.cell(hide_code=True)
def _(
    article_toggle,
    entered,
    full_mode_toggle,
    gu,
    hist,
    indefinite_toggle,
    kept,
    language_selector,
    pos_selector,
    set_entercnt,
    set_nxt_cnt,
    set_prev_cnt,
    w4t,
):
    cur = w4t()[0] if w4t() else None
    noun_meta = None
    adj_meta = None
    pron_meta = None
    adj_mode = "full" if full_mode_toggle.value else "simple"
    _lang = language_selector.value
    if pos_selector.value == "verb":
        labels = gu.verb_slot_labels()
    elif pos_selector.value == "noun":
        noun_meta = gu.noun_drill_meta(cur["form"]) if cur else None
        active_cases = getattr(noun_meta, "active_cases", [])
        labels = gu.noun_slot_labels(active_cases, lang=_lang)
        # indefinite_toggle is hidden (and its effect ignored) whenever
        # article_toggle is off -- see the display cell for why.
        if article_toggle.value and indefinite_toggle.value:
            labels = labels + [f"Ind. {l}" for l in gu.noun_slot_labels(gu.noun_indef_cells(active_cases), lang=_lang)]
    elif pos_selector.value == "adjective":
        adj_meta = gu.adjective_drill_meta(cur["form"], adj_mode) if cur else None
        labels = gu.adjective_slot_labels(adj_mode, lang=_lang, active_slots=getattr(adj_meta, "active_slots", None))
    elif pos_selector.value == "pronoun":
        pron_meta = gu.pronoun_drill_meta(cur["form"], adj_mode) if cur else None
        labels = gu.pronoun_slot_labels(adj_mode, lang=_lang, active_slots=getattr(pron_meta, "active_slots", None))
    drill_form, prev_btn, nxt_btn, restart_btn = gu.paradigm_drill_widgets(
        labels=labels,
        values=entered().get(cur["form"]) if cur else None,
        history_len=len(hist()),
        remaining_len=len(w4t()),
        lang=_lang,
        nav_icons=True,
        keep=kept["typed"],
        word=cur["form"] if cur else None,
    )
    set_prev_cnt(0)
    set_nxt_cnt(0)
    set_entercnt(0)
    return adj_meta, adj_mode, cur, drill_form, noun_meta, nxt_btn, pron_meta, prev_btn, restart_btn


@app.cell(hide_code=True)
def _(cap, cur, drill_form, gu, language_selector, pos_selector, t_ui):
    check_btn = gu.dirty_check_button(
        drill_form, cap, cur,
        {"verb": "verb_word", "noun": "test_word", "adjective": "adj_word", "pronoun": "pron_word"}[pos_selector.value],
        label=t_ui("check_label", language_selector.value),
    )
    return (check_btn,)


@app.cell(hide_code=True)
def _(
    adj_meta,
    adj_mode,
    article_toggle,
    cap,
    check_btn,
    cur,
    drill_form,
    entercnt,
    entered,
    errors,
    gu,
    hist,
    indefinite_toggle,
    language_selector,
    msg,
    noun_meta,
    nxt_btn,
    nxt_cnt,
    pos_selector,
    prev_btn,
    prev_cnt,
    pron_meta,
    restart_btn,
    restart_cnt,
    retry_btn,
    retry_cnt,
    set_cap,
    set_entercnt,
    set_entered,
    set_errors,
    set_hist,
    set_msg,
    set_nxt_cnt,
    set_prev_cnt,
    set_restart_cnt,
    set_retry_cnt,
    set_sub_cnt,
    set_w4t,
    sub_cnt,
    t_ui,
    tense_selector,
    vocab,
    w4t,
):
    _lang = language_selector.value
    # translation_label already carries a trailing colon (e.g. "Translation:")
    # for use as standalone text elsewhere; meaning_label's own "{label}: "
    # formatting expects a colon-less string, so strip it here once.
    _meaning_label = t_ui("translation_label", _lang).removesuffix(":")
    if pos_selector.value == "verb":
        out = gu.verb_paradigm_drill_form(
            w4t, set_w4t, hist, set_hist, msg, set_msg,
            cap, set_cap, entered, set_entered,
            sub_cnt, set_sub_cnt, prev_cnt, set_prev_cnt,
            nxt_cnt, set_nxt_cnt, entercnt, set_entercnt,
            restart_cnt, set_restart_cnt,
            cur, drill_form, check_btn, prev_btn, nxt_btn, restart_btn,
            vocab=vocab,
            tense=tense_selector.value,
            meaning_label=_meaning_label,
            done_message=t_ui("test2_done", _lang),
            lang=_lang,
            nav_icons=True,
            show_prev_when_done=True,
            get_errors=errors, set_errors=set_errors,
            get_retry_cnt=retry_cnt, set_retry_cnt=set_retry_cnt,
            retry_btn=retry_btn,
        )
    elif pos_selector.value == "noun":
        out = gu.noun_paradigm_drill_form(
            w4t, set_w4t, hist, set_hist, msg, set_msg,
            cap, set_cap, entered, set_entered,
            sub_cnt, set_sub_cnt, prev_cnt, set_prev_cnt,
            nxt_cnt, set_nxt_cnt, entercnt, set_entercnt,
            restart_cnt, set_restart_cnt,
            cur, drill_form, check_btn, prev_btn, nxt_btn, restart_btn,
            vocab=vocab,
            noun_meta=noun_meta,
            article=article_toggle.value,
            indefinite=article_toggle.value and indefinite_toggle.value,
            meaning_label=_meaning_label,
            done_message=t_ui("test1_done", _lang),
            lang=_lang,
            nav_icons=True,
            show_prev_when_done=True,
            get_errors=errors, set_errors=set_errors,
            get_retry_cnt=retry_cnt, set_retry_cnt=set_retry_cnt,
            retry_btn=retry_btn,
        )
    elif pos_selector.value == "adjective":
        out = gu.adjective_paradigm_drill_form(
            w4t, set_w4t, hist, set_hist, msg, set_msg,
            cap, set_cap, entered, set_entered,
            sub_cnt, set_sub_cnt, prev_cnt, set_prev_cnt,
            nxt_cnt, set_nxt_cnt, entercnt, set_entercnt,
            restart_cnt, set_restart_cnt,
            cur, drill_form, check_btn, prev_btn, nxt_btn, restart_btn,
            vocab=vocab,
            adj_meta=adj_meta,
            mode=adj_mode,
            meaning_label=_meaning_label,
            done_message=t_ui("test3_done", _lang),
            lang=_lang,
            nav_icons=True,
            show_prev_when_done=True,
            get_errors=errors, set_errors=set_errors,
            get_retry_cnt=retry_cnt, set_retry_cnt=set_retry_cnt,
            retry_btn=retry_btn,
        )
    elif pos_selector.value == "pronoun":
        out = gu.pronoun_paradigm_drill_form(
            w4t, set_w4t, hist, set_hist, msg, set_msg,
            cap, set_cap, entered, set_entered,
            sub_cnt, set_sub_cnt, prev_cnt, set_prev_cnt,
            nxt_cnt, set_nxt_cnt, entercnt, set_entercnt,
            restart_cnt, set_restart_cnt,
            cur, drill_form, check_btn, prev_btn, nxt_btn, restart_btn,
            vocab=vocab,
            pron_meta=pron_meta,
            mode=adj_mode,
            meaning_label=_meaning_label,
            done_message=t_ui("test4_done", _lang),
            lang=_lang,
            nav_icons=True,
            show_prev_when_done=True,
            get_errors=errors, set_errors=set_errors,
            get_retry_cnt=retry_cnt, set_retry_cnt=set_retry_cnt,
            retry_btn=retry_btn,
        )
    out
    return


@app.cell(hide_code=True)
def _(errors, gu, language_selector):
    retry_btn = gu.retry_mistakes_button(errors(), lang=language_selector.value)
    return (retry_btn,)


@app.cell(hide_code=True)
def _(eee, mo):
    _ga = eee.load_ga_config("https://codeberg.org/EEE-project/eee-project/raw/branch/main/ga.json")
    eee.eee_ga_tracker(mo, _ga)
    return


if __name__ == "__main__":
    app.run()
