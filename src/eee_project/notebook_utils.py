"""Marimo notebook helper utilities for EEE language exercises.

Navigation
----------
eee_topbar(mo, back_url, lang, titles)  — sticky topbar with back link + EEE badge
eee_footer(mo, lang)                    — source footer bar, links to the source-code host matching the current page (Codeberg/GitHub/GitLab)
diacritics_text(mo, *, placeholder, label) — polytonic diacritics bar + text input

Both functions return a mo.Html() object and must be used as the **last expression**
in a marimo cell (no trailing ``return``), otherwise the output is silently dropped.

Greek comparison utilities
---------------------------
strip_diacritics(s)            — remove polytonic diacritical marks
greek_compare(a, b)            — unified comparison (case + diacritics flags)

GreekUtils (exercise widgets)
------------------------------
Backend-agnostic widget driver for noun, verb, adjective, and item-drill quiz cells.

Usage::

    import eee_project as eee
    from eee_project import GreekUtils, ANCIENT_GREEK
    import marimo as mo

    ag = AncientGreekBackend(...)
    eee.register_backend("grc", ag, backend="ancient-greek")
    gu = GreekUtils(ag, mo, eee_module=eee, config=ANCIENT_GREEK)

    # batch slot drill (show all items at once)
    inputs_2d, rows = gu.make_item_drill_rows(items, ["sg", "pl"], ...)
    feedback = gu.check_item_drill(items, inputs_2d, ["sg", "pl"], strict=False)

    # vocab quiz (multiple-choice)
    radio, word = gu.word_quiz_question(cv(), all_words, "ru", random)
    fb = gu.word_quiz_feedback(radio, word, score, "ru")

    # vocab quiz (write the word)
    path = gu.ensure_file("words.tsv", nb_dir=Path(__file__).parent, remote_base=REMOTE_URL)
    words = gu.load_vocab_tsv("verbs.tsv", "nouns.tsv", nb_dir=Path(__file__).parent, remote_base=REMOTE_URL)
    inp = gu.word_write_question(cv(), "ru")
    # feedback: check inp.value against cv()["form"] on your own Check-button
    # gate (see examples/greek_exercise_notebook.py); or for a fully-managed
    # gated write-drill use word_drill_widgets() + word_drill_form() instead
"""

from __future__ import annotations

import csv
import functools
import html as _html
import io
import os
import random as _random
import re
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

from eee_project._grammar_fmt import fmt_ud_feats, _FMT_CASE, _FMT_NUM, _FMT_GENDER
from eee_project._slot_template import SlotTemplate

from eee_project.content import (
    load_ga_config as load_ga_config, _find_local as _find_local,
    _not_fetched_by_page as _not_fetched_by_page,
    _raw_base_from_url as _raw_base_from_url,
    _parse_codeberg_raw_url as _parse_codeberg_raw_url,
    _cors_safe_raw_url as _cors_safe_raw_url, _rehost_raw_url as _rehost_raw_url,
    _fetch_url_bytes as _fetch_url_bytes, _fetch_json_url as _fetch_json_url,
    _fetch_url_bytes_async as _fetch_url_bytes_async,
    parent_back_url as parent_back_url, _source_host_base as _source_host_base,
    _GA_ESM_TMPL as _GA_ESM_TMPL, _make_ga_esm as _make_ga_esm,
    _make_ga_widget_class as _make_ga_widget_class,
    save_language_selection as save_language_selection, _BAR_CSS_TMPL as _BAR_CSS_TMPL,
    _bar_css as _bar_css, add_labels as add_labels, _lemma_of as _lemma_of,
    _PRON_TYPE as _PRON_TYPE, strip_diacritics as strip_diacritics,
    _PTM_DROP as _PTM_DROP, _PTM_REMAP as _PTM_REMAP, poly_to_mono as poly_to_mono,
    parse_stanza_text as parse_stanza_text,
    parse_stanza_translations as parse_stanza_translations,
    _STANZA_RANGE_RE as _STANZA_RANGE_RE, _parse_stanza_range as _parse_stanza_range,
    find_stanza_translation as find_stanza_translation,
    interlinear_translator_key as interlinear_translator_key,
    strip_comment_lines as strip_comment_lines, greek_compare as greek_compare,
    _load_tense_labels as _load_tense_labels, _load_ui_labels as _load_ui_labels,
    _UI_LABELS as _UI_LABELS, _UI_LANGS as _UI_LANGS, _ui_label as _ui_label,
    _translator_display_name as _translator_display_name,
    _without_note_stars as _without_note_stars,
    _LANGUAGE_OPTIONS as _LANGUAGE_OPTIONS,
    _lang_map as _lang_map, setup_ancient_greek as setup_ancient_greek,
    _GRC_NL as _GRC_NL, _GRC_DL as _GRC_DL, _GRC_TCOL as _GRC_TCOL,
    _GRC_PROW as _GRC_PROW, _GRC_INF_LBL as _GRC_INF_LBL, _GRC_IMP_LBL as _GRC_IMP_LBL,
    _GRC_LEX_PERIOD as _GRC_LEX_PERIOD, _GRC_LEX_DESCR as _GRC_LEX_DESCR,
    _GRC_CASE_KEY as _GRC_CASE_KEY, _GRC_HL as _GRC_HL, _GRC_TD as _GRC_TD,
    _GRC_TH as _GRC_TH, _GRC_ROW as _GRC_ROW, _GRC_CAP as _GRC_CAP,
    _GRC_NOTE as _GRC_NOTE, _norm_grc as _norm_grc,
    build_grc_paradigm_table as build_grc_paradigm_table, _EL_CASES as _EL_CASES,
    _EL_VERB_COLS as _EL_VERB_COLS, _EL_VERB_COL_LBL as _EL_VERB_COL_LBL,
    _EL_VOICE_CAP as _EL_VOICE_CAP,
    build_modern_paradigm_table as build_modern_paradigm_table,
    _strip_grc_caption as _strip_grc_caption,
    _GRC_PERIOD_HDR_STYLE as _GRC_PERIOD_HDR_STYLE,
    _GRC_PERIOD_DESC_STYLE as _GRC_PERIOD_DESC_STYLE,
    _wrap_grc_period_html as _wrap_grc_period_html,
    _resolve_grc_period_tables as _resolve_grc_period_tables,
    build_grc_lexicon_tabs as build_grc_lexicon_tabs,
    build_grc_period_tables as build_grc_period_tables,
    grc_period_options as grc_period_options,
    render_grc_period_table as render_grc_period_table,
    norm_grc_surface as norm_grc_surface, resolve_clicked_word as resolve_clicked_word,
    _grc_word_passes_filter as _grc_word_passes_filter,
    filter_grc_quiz_words as filter_grc_quiz_words,
    grc_coverage_words as grc_coverage_words,
    grc_lexicon_sources as grc_lexicon_sources,
    mixed_language_notes as mixed_language_notes,
    language_notes_problems as language_notes_problems,
)

_INC: Any = lambda v: (v or 0) + 1  # shared on_click incrementer for mo.ui.button


def _remote_file_url(remote_base: str, filename: str) -> str:
    """The URL of a lesson file under *remote_base*, in the form a browser page may fetch."""
    import urllib.parse

    return _cors_safe_raw_url(f"{remote_base.rstrip('/')}/{urllib.parse.quote(filename)}")


# ═══════════════════════════════════════════════ navigation ══

_TOPBAR_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Syne:wght@400;700;800&display=swap');
#eee-topbar {
  position: sticky; top: 0; z-index: 100;
  height: 48px; background: #f5f5f5;
  border-bottom: 2px solid #003d82;
  display: flex; align-items: center;
  padding: 0 12px; gap: 10px;
  margin: -16px -16px 16px -16px;
  font-family: Syne, sans-serif;
}
#eee-topbar .tb-back {
  font-size: 15px; font-weight: 700; letter-spacing: 0.02em;
  color: #003d82; text-decoration: none;
  padding: 4px 6px; flex: 1;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
#eee-topbar .tb-badge {
  font-family: "DM Mono", monospace; font-size: 12px; font-weight: 700;
  color: #003d82; background: rgba(0,61,130,0.08);
  border: 1px solid rgba(0,61,130,0.3); border-radius: 4px;
  padding: 4px 8px; letter-spacing: 0.1em; text-decoration: none; flex-shrink: 0;
}
/* marimo's own theme right-aligns .markdown table cells by default; every
   notebook's vocabulary/grammar/phrase tables need left alignment instead. */
.markdown table td, .markdown table th {
  text-align: left !important;
}
</style>"""

_BADGE = '<a class="tb-badge" href="https://telegram.me/+VuocC5la3ZwyNDky" target="_blank">EEE Community</a>'

_FOOTER_CSS = """
<style>
#eee-footer {
  height: 40px; background: #f5f5f5; border-top: 1px solid #e0e0e0;
  display: flex; align-items: center; justify-content: space-between;
  padding: 0 16px;
  margin: 16px -16px -16px -16px;
  font-family: "DM Mono", monospace;
}
#eee-footer .footer-center { display: flex; align-items: center; gap: 6px; }
#eee-footer .footer-label { font-size: 10px; color: #1a1a1a; }
#eee-footer a { font-size: 11px; color: #003d82; text-decoration: none; }
#eee-footer .footer-nav { font-size: 15px; width: 20px; text-align: center; }
#eee-footer .footer-nav-spacer { display: inline-block; width: 20px; }
</style>"""


class ConfigStore:
    """Navigation and GA config storage with pluggable backends.

    The on-disk/remote filename this class looks for is the single
    ``_FILENAME`` class attribute below, not repeated as a literal string
    at each call site — renaming the convention (e.g. the 2026-07-27
    ``lessons.tsv`` → ``index.tsv`` rename) only needs to change that one
    line here.

    Use :meth:`from_url`, :meth:`from_file`, :meth:`from_file_or_url`, or
    :meth:`from_dict` to create an instance, then call :meth:`lessons`,
    :meth:`index_url`, and :meth:`ga_config` wherever a notebook needs
    config — the API is identical regardless of storage backend.

    TSV columns: ``url, icon, greek, label, title, desc, index_url`` —
    or per-language variants (``label_ru``, ``title_el``, ...); every
    column present in the file is kept, not just this set. ``url`` and
    ``index_url`` are both complete, ready-to-link URLs — the TSV owns
    hosting-specific details, not the notebook code.

    Example — molab (fetch TSV and GA config from Codeberg)::

        _ROOT = "https://codeberg.org/api/v1/repos/EEE-project/created_with_eee/raw"
        _cfg = ConfigStore.from_url(
            f"{_ROOT}/ancient_greek/palaestra/index.tsv",
            ga=f"{_ROOT}/ga.json",
        )
        eee_topbar(mo, back_url=_cfg.index_url(), ...)

    Example — local dev (files next to the notebook)::

        _cfg = ConfigStore.from_file(__file__)  # reads index.tsv + ga.json

    Example — index/card-list notebooks (local-first, molab-safe)::

        _ROOT = "https://codeberg.org/api/v1/repos/EEE-project/created_with_eee/raw"
        _cfg = ConfigStore.from_file_or_url(
            __file__, f"{_ROOT}/ancient_greek/palaestra/index.tsv", ga=f"{_ROOT}/ga.json",
        )
    """

    _FILENAME = "index.tsv"

    def __init__(self, lessons: "list[dict]", ga: "dict | None" = None, *,
                 _raw_base: "str | None" = None):
        self._lessons = lessons
        self._ga = ga or {}
        self._raw_base = _raw_base

    @classmethod
    def _parse_tsv(cls, text: str) -> "list[dict]":
        """Parse a lessons TSV, keeping every column the file actually has.

        Not restricted to the common single-language schema (``url``,
        ``icon``, ``greek``, ``label``, ``title``, ``desc``, ``index_url``)
        — courses with per-language columns (``label_ru``, ``title_el``,
        ...) get those back too.
        """
        import csv as _csv
        import io as _io
        return list(_csv.DictReader(_io.StringIO(text), delimiter="\t"))

    # ── Factory methods ───────────────────────────────────────────────────────

    @classmethod
    def from_file(cls, path=None) -> "ConfigStore":
        """Load from ``index.tsv`` + ``ga.json`` next to ``path``.

        Pass ``__file__`` from a notebook cell. Walks up one level if the
        files are not found in the same directory (lesson-in-subdir layout).
        Missing files are silently ignored.
        """
        from pathlib import Path as _Path

        base = (_Path(path).parent if path and _Path(path).is_file() else
                _Path(path) if path else _Path.cwd())

        tsv = _find_local(base, cls._FILENAME) or _find_local(base.parent, cls._FILENAME)
        lessons = cls._parse_tsv(tsv.read_text(encoding="utf-8")) if tsv else []
        return cls(lessons, load_ga_config(path) or {})

    @classmethod
    def from_url(
        cls, url: str, ga: "dict | str | None" = None, timeout: int = 5
    ) -> "ConfigStore":
        """Fetch a lessons TSV from ``url`` and build a ConfigStore.

        ``ga`` can be:

        - a dict ``{"measurement_id": "G-..."}`` — used as-is
        - a URL string — fetched and parsed as JSON
        - ``None`` — no GA config

        On network failure the ConfigStore is empty (no lessons, no GA) but
        ``nb_remote()`` still works because ``_raw_base`` is derived from the
        URL without a network call.
        """
        import json as _json

        _raw_base = _raw_base_from_url(url)
        try:
            lessons = cls._parse_tsv(_fetch_url_bytes(_cors_safe_raw_url(url), timeout).decode("utf-8"))
            if isinstance(ga, str):
                ga = _json.loads(_fetch_url_bytes(_cors_safe_raw_url(ga), timeout).decode("utf-8"))
        except Exception:
            lessons = []
            ga = {}
        return cls(lessons, ga or {}, _raw_base=_raw_base)

    @classmethod
    def from_dict(cls, lessons: "list[dict]", ga: "dict | None" = None) -> "ConfigStore":
        """Create from in-memory data — embed config inline in a notebook."""
        return cls(list(lessons), ga or {})

    @classmethod
    def from_file_or_url(
        cls, path, url: str, ga: "dict | str | None" = None, timeout: int = 5
    ) -> "ConfigStore":
        """Load ``index.tsv`` from next to ``path`` if present; else fetch ``url``.

        Local-dev-friendly: a real local checkout (or a course being edited
        before its first push) reads its own ``index.tsv`` straight off
        disk, walking up one level like :meth:`from_file` — no network call,
        no molab-only 404. Once the file genuinely isn't there (e.g. running
        from a fresh molab upload), falls back to :meth:`from_url`.

        ``raw_base`` is always derived from ``url``, even when lessons load
        from disk, so ``nb_remote()``/``raw_base`` still work for fetching
        other remote assets (images, PDFs) regardless of where the lesson
        list itself came from. GA config is only read locally (next to
        ``path``) in the local-file branch — not fetched remotely just
        because lessons loaded from disk.
        """
        local = cls.from_file(path)
        if local.lessons():
            local._raw_base = _raw_base_from_url(url)
            return local
        return cls.from_url(url, ga=ga, timeout=timeout)

    # ── Accessors ─────────────────────────────────────────────────────────────

    def lessons(self) -> "list[dict]":
        """Return all lesson rows as a list of dicts."""
        return list(self._lessons)

    def ga_config(self) -> "dict | None":
        """Return GA config dict (``{"measurement_id": "G-..."}``), or ``None``."""
        return dict(self._ga) if self._ga else None

    def index_url(self) -> "str | None":
        """Return the back-link URL from the first lesson row's ``index_url`` column."""
        return self._lessons[0].get("index_url") if self._lessons else None

    def _lesson_index(self, own_url: str) -> "int | None":
        """Return the index of the lesson row whose ``url`` column matches
        ``own_url`` (trailing slash optional on either side), or ``None``.
        """
        own_url = own_url.rstrip("/")
        for i, row in enumerate(self._lessons):
            if row.get("url", "").rstrip("/") == own_url:
                return i
        return None

    def adjacent_urls(self, own_url: str) -> "tuple[str | None, str | None]":
        """Return ``(prev_url, next_url)`` for the lesson whose ``url`` column
        matches ``own_url`` (trailing slash optional on either side).

        Neighbors are the previous/next *row* in ``index.tsv`` — courses
        that skip numbers (e.g. no chapter 5) simply have no row for it, so
        the gap is invisible here for free. Either side is ``None`` at the
        start/end of the list, or if ``own_url`` isn't found. Each URL is
        ``index_url() + row["url"]`` — root-relative like ``index_url()``
        itself, so it resolves correctly on every hosting mirror.
        """
        i = self._lesson_index(own_url)
        if i is None:
            return (None, None)
        base = self.index_url() or ""

        def _at(idx: int) -> "str | None":
            return f"{base}{self._lessons[idx]['url']}" if 0 <= idx < len(self._lessons) else None

        return (_at(i - 1), _at(i + 1))

    def page_titles(self, titles: "dict | str", own_url: str, *, sep: str = " — ") -> "dict[str, str]":
        """Browser-tab titles, one per language, for the lesson whose ``url``
        column matches ``own_url`` (trailing slash optional on either side).

        Each is ``"<course><sep><label>: <title>"``: the course name from
        ``titles`` (a ``{lang: name}`` dict, or a plain string used for every
        language), then the row's ``label_<lang>`` and ``title_<lang>``
        columns — the text the index page's lesson cards already show. A
        language is left out when its ``title_<lang>`` is empty, and the
        label part is dropped when its ``label_<lang>`` is.

        Returns ``{}`` when no row matches or the TSV has no per-language
        title columns; pass the result as ``eee_topbar(page_titles=...)``,
        which then leaves the tab title alone.
        """
        i = self._lesson_index(own_url)
        if i is None:
            return {}
        row = self._lessons[i]
        out: "dict[str, str]" = {}
        for key, value in row.items():
            title = value.strip() if isinstance(value, str) else ""
            if not isinstance(key, str) or not key.startswith("title_") or not title:
                continue
            lang = key[len("title_"):]
            if isinstance(titles, dict):
                course = titles.get(lang) or titles.get("en") or next(iter(titles.values()), "")
            else:
                course = titles
            label = (row.get(f"label_{lang}") or "").strip()
            out[lang] = f"{course}{sep}{label}: {title}" if label else f"{course}{sep}{title}"
        return out

    @property
    def raw_base(self) -> "str | None":
        """Raw Codeberg base URL (parent of the index.tsv directory), or None."""
        return self._raw_base

    def nb_remote(self, nb_file_or_name: str) -> str:
        """Return the raw Codeberg base URL for the calling notebook's directory.

        Only available when the instance was created via :meth:`from_url`.
        Preferred usage — pass the lesson directory name explicitly::

            NB_REMOTE = cfg.nb_remote("2026_06_16")

        Legacy usage (fragile in containers where ``__file__`` may be wrong)::

            NB_REMOTE = cfg.nb_remote(__file__)
        """
        if self._raw_base is None:
            raise RuntimeError("nb_remote() requires ConfigStore.from_url — no remote base known")
        from pathlib import Path
        p = Path(nb_file_or_name)
        # Plain name "2026_06_16" → use as-is; file path "/foo/2026_06_16/nb.py" → use parent name
        dir_name = p.parent.name if p.parent != Path(".") else p.name
        return f"{self._raw_base}/{dir_name}"


def eee_topbar(mo, back_url: str, lang: str, titles: "dict | str", *, style: str = "back", icon: str = "●", ga_config=None, parent_titles: "dict | str | None" = None, same_window: bool = False, page_titles: "dict | str | None" = None):
    """Render the EEE sticky navigation topbar.

    Must be the **last expression** in a marimo cell — no trailing ``return``.

    Args:
        mo:            The marimo module (passed from the cell's imports).
        back_url:      URL for the left-side link. Pass ``None`` or ``""`` to
                       suppress the link: the title stays, as plain text, in
                       both styles (``style="index"`` also keeps the icon).
        lang:          Current language code (e.g. ``"ru"``, ``"el"``, ``"en"``).
        titles:        This page's own name, as a ``{lang: name}`` dict or a
                       plain string. In ``style="index"`` with no
                       ``back_url``, shown as a plain-text self-badge.
        style:         ``"back"`` (default) renders "◀ {title}" linking to
                       ``back_url`` — for content pages one level below an
                       index. ``"index"`` is for index/landing pages: with no
                       ``back_url`` it renders "{icon} {title}" as plain
                       text (a top-level index, or one scoped only to its own
                       level); with a ``back_url`` (an index that points up
                       to a parent index) it renders "◀ {parent_titles}" as
                       a link — the *parent's* name, not this page's own, so
                       pass ``parent_titles`` too or the link mislabels
                       itself with the wrong page's name.
        icon:          Glyph shown before the title in ``style="index"``
                       when there's no ``back_url`` (self-badge case only).
        ga_config:     Dict from :func:`load_ga_config`, or ``None`` to skip GA.
        parent_titles: Name of the index ``back_url`` points to, as a
                       ``{lang: name}`` dict or plain string. Only used in
                       ``style="index"`` when ``back_url`` is set. Falls back
                       to ``titles`` (this page's own name) if not given —
                       kept working for existing callers, but that mislabels
                       the link, so always pass it once ``back_url`` comes
                       from :func:`parent_back_url`.
        same_window:   ``False`` (default) opens the link in a new tab
                       (``target="_blank" rel="noopener"``) — required on
                       molab, where same-window navigation duplicates its
                       outer chrome (a molab-specific bug, not a general
                       navigation problem). Pass ``True`` for notebooks
                       hosted outside molab (e.g. static WASM exports on
                       Codeberg Pages), where that bug doesn't apply and
                       same-window navigation is the expected behavior.
        page_titles:   Browser-tab title, as a ``{lang: title}`` dict or a
                       plain string — typically
                       :meth:`ConfigStore.page_titles`. When given, the
                       topbar also sets ``document.title`` to the entry for
                       ``lang`` (falling back to ``"en"``, then the first
                       entry) every time the cell re-renders, so the tab
                       title follows the language dropdown. ``None``
                       (default) leaves the title alone. A static export
                       still starts with marimo's ``app_title`` (what link
                       previews and the page before its scripts run show).

    Example cell::

        from eee_project.notebook_utils import eee_topbar, load_ga_config
        _ga = load_ga_config(__file__)
        _TITLES = {"ru": "Каподистриас", "el": "Καποδίστριας", "en": "Kapodistrias"}
        eee_topbar(mo, back_url="https://molab.marimo.io/...", lang=lang_sel.value,
                   titles=_TITLES, ga_config=_ga)

        # index/landing page, linking up to a parent index:
        eee_topbar(mo, back_url="https://.../created_with_eee/", lang=lang_sel.value,
                   titles="Kapodistrias", parent_titles="created_with_eee", style="index")
    """
    extras = [w for w in (_make_ga_widget(mo, ga_config), _make_title_widget(mo, page_titles, lang)) if w is not None]
    title = titles.get(lang, next(iter(titles.values()))) if isinstance(titles, dict) else titles
    _target_attr = "" if same_window else ' target="_blank" rel="noopener"'
    if style == "index":
        if back_url:
            _parent = parent_titles if parent_titles is not None else titles
            parent_title = _parent.get(lang, next(iter(_parent.values()))) if isinstance(_parent, dict) else _parent
            left = f'<a class="tb-back" href="{back_url}"{_target_attr}>◀ {parent_title}</a>'
        else:
            left = f'<span class="tb-back">{icon} {title}</span>'
    elif not back_url:
        # No back_url (e.g. the lesson list did not load): title only, no link.
        left = f'<span class="tb-back">{title}</span>'
    else:
        left = f'<a class="tb-back" href="{back_url}"{_target_attr}>◀ {title}</a>'
    bar = mo.Html(f"""{_TOPBAR_CSS}
<div id="eee-topbar">
  {left}
  {_BADGE}
</div>""")
    return mo.vstack([bar, *extras], gap=0) if extras else bar


def eee_ga_tracker(mo, ga_config: "dict | None"):
    """Fire a GA4 pageview with no visible UI, or ``None`` if GA is unset.

    For a notebook with no topbar/back-link chrome at all (a standalone
    library-usage demo, say) -- routing that case through :func:`eee_topbar`
    would mean passing dummy ``back_url``/``lang``/``titles`` purely to reach
    its own no-back-url short-circuit. Must be the last expression in a
    marimo cell, same as :func:`eee_topbar`.
    """
    # vstack-wrapped even though there's nothing else to stack -- see the
    # identical comment on eee_topbar's own back_url="" branch, which this
    # mirrors: a bare mo.ui.anywidget(...) cell output doesn't reliably
    # mount/execute in a real WASM export, confirmed via a real browser.
    widget = _make_ga_widget(mo, ga_config)
    return mo.vstack([widget], gap=0) if widget is not None else None


_INDEX_HEADER_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Syne:wght@400;700;800&display=swap');
.eee-index-header { text-align: center; padding: 32px 16px 24px; font-family: Syne, sans-serif; }
.eee-subtitle { font-size: 15px; color: #666; line-height: 1.6; max-width: 480px; margin: 0 auto; }
.eee-title {
  font-size: 30px; font-weight: 800; letter-spacing: -0.02em;
  background: linear-gradient(90deg, #003d82, #5f27cd);
  -webkit-background-clip: text; -webkit-text-fill-color: transparent;
  margin-bottom: 10px;
}
</style>
"""


def eee_index_header(mo, lang: str, titles: "dict[str, tuple[str, str]]", *, lang_fallback: str = "el"):
    """Render the title and the subtitle at the top of an EEE index page.

    Must be the **last expression** in a marimo cell — no trailing ``return``.

    Args:
        mo:            The marimo module.
        lang:          Current language code (e.g. ``"ru"``, ``"el"``, ``"en"``).
        titles:        ``{lang: (title, subtitle)}`` — falls back to
                       ``lang_fallback`` when ``lang`` has no entry.
        lang_fallback: Language to fall back to. Default ``"el"``.

    Example cell::

        from eee_project.notebook_utils import eee_index_header
        eee_index_header(mo, lang_sel.value, {
            "ru": ("Каподистриас", "Серия уроков"),
            "el": ("Καποδίστριας", "Σειρά μαθημάτων"),
            "en": ("Kapodistrias", "Lesson series"),
        })
    """
    title, subtitle = titles[lang] if lang in titles else titles[lang_fallback]
    return mo.Html(f"""{_INDEX_HEADER_CSS}
<div class="eee-index-header">
  <div class="eee-title">{title}</div>
  <div class="eee-subtitle">{subtitle}</div>
</div>""")


eee_hero = eee_index_header  # old name, kept so that notebooks that still call it keep working


_CARD_LIST_CSS = """
<style>
.eee-card, .eee-card-disabled {
  display: block; text-decoration: none; color: #1a1a1a;
  background: #f8f9fa; border: 1px solid #e0e0e0;
  border-radius: 12px; padding: 20px; margin-bottom: 16px;
  font-family: Syne, sans-serif;
  transition: border-color 0.2s, box-shadow 0.2s;
}
.eee-card:hover { border-color: rgba(0,61,130,.25); box-shadow: 0 0 18px rgba(0,61,130,.07); }
.eee-card-disabled { opacity: 0.55; }
.eee-card-header { display: flex; align-items: center; gap: 12px; margin-bottom: 8px; }
.eee-card-icon {
  font-size: 26px; width: 46px; height: 46px; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  background: rgba(0,61,130,.06); border-radius: 10px;
}
.eee-card-label {
  font-family: "DM Mono", monospace; font-size: 10px; color: #003d82;
  letter-spacing: .12em; text-transform: uppercase; margin-bottom: 2px;
}
.eee-card-title { font-size: 19px; font-weight: 700; letter-spacing: 0.01em; }
.eee-card-greek { font-family: "DM Mono", monospace; font-size: 13px; color: #003d82; margin-top: 2px; }
.eee-card-desc { font-size: 14px; color: #666; line-height: 1.5; }
.eee-card-arrow {
  text-align: right; margin-top: 10px;
  font-family: "DM Mono", monospace; font-size: 11px; color: #5f27cd; letter-spacing: 0.1em;
}
</style>
"""


def eee_card_list(mo, cfg: "ConfigStore", lang: str, *, lang_fallback: str = "el", same_window: bool = False):
    """Render the EEE index-page lesson/course card list.

    Must be the **last expression** in a marimo cell — no trailing ``return``.

    Reads rows from ``cfg.lessons()``. Each row needs ``url``, ``icon``,
    ``greek``, and ``label_<lang>``/``title_<lang>``/``desc_<lang>`` columns
    — text falls back to ``lang_fallback`` when the current ``lang`` has no
    translation. ``url`` is used verbatim (no molab-specific construction —
    the TSV owns the full URL, so notebooks stay portable to other hosting).
    A linked card ends with a localized "OPEN →" (label ``card_list_open``).
    A falsy ``url`` renders a disabled "coming soon" card. Card links open in
    a new tab (``target="_blank" rel="noopener"``) unless ``same_window`` is
    set — see that parameter below. Renders a translated "couldn't load"
    message instead when ``cfg.lessons()`` comes back empty.

    Args:
        mo:            The marimo module.
        cfg:           A loaded ``ConfigStore`` (from the topbar's setup cell).
        lang:          Current language code (e.g. ``"ru"``, ``"el"``, ``"en"``).
        lang_fallback: Language suffix for row text and the "soon"/error
                       strings when ``lang`` isn't translated. Default ``"el"``.
        same_window:   ``False`` (default) opens card links in a new tab —
                       required on molab, where same-window navigation
                       duplicates its outer chrome (a molab-specific bug).
                       Pass ``True`` for notebooks hosted outside molab
                       (e.g. static WASM exports on Codeberg Pages).

    Example cell::

        from eee_project.notebook_utils import eee_card_list
        eee_card_list(mo, cfg, lang_sel.value)
    """
    def _label(key):  # the label of the current language, else of lang_fallback, else the key
        entry = _UI_LABELS.get(key, {})
        return entry.get(lang, entry.get(lang_fallback, key))

    rows = cfg.lessons()
    if not rows:
        _tsv_url = f"{cfg.raw_base}/{ConfigStore._FILENAME}"
        return mo.md(_label('card_list_load_error').format(url=_tsv_url))

    soon, open_label = _label('card_list_soon'), _label('card_list_open')
    label_key, label_fb = f'label_{lang}', f'label_{lang_fallback}'
    title_key, title_fb = f'title_{lang}', f'title_{lang_fallback}'
    desc_key, desc_fb = f'desc_{lang}', f'desc_{lang_fallback}'
    _target_attr = "" if same_window else ' target="_blank" rel="noopener"'
    cards = []
    for row in rows:
        url = row["url"] or None
        inner = f"""<div class="eee-card-header">
              <div class="eee-card-icon">{row['icon']}</div>
              <div>
                <div class="eee-card-label">{row[label_key] if label_key in row else row[label_fb]}</div>
                <div class="eee-card-title">{row[title_key] if title_key in row else row[title_fb]}</div>
                <div class="eee-card-greek">{row['greek']}</div>
              </div>
            </div>
            <div class="eee-card-desc">{row[desc_key] if desc_key in row else row[desc_fb]}</div>"""
        if url:
            cards.append(f'<a class="eee-card" href="{url}"{_target_attr}>{inner}<div class="eee-card-arrow">{open_label} →</div></a>')
        else:
            cards.append(f'<div class="eee-card eee-card-disabled">{inner}<div class="eee-card-arrow">{soon}</div></div>')

    return mo.Html(_CARD_LIST_CSS + "\n".join(cards))


def eee_footer(mo, lang: str, *, prev_url: "str | None" = None, next_url: "str | None" = None,
                same_window: bool = False):
    """Render the EEE source footer bar.

    Links to whichever host is actually serving the page (Codeberg, GitHub,
    or GitLab) rather than always pointing at Codeberg — see
    :func:`_source_host_base`.

    Must be the **last expression** in a marimo cell — no trailing ``return``.

    Args:
        mo:          The marimo module.
        lang:        Current language code for the "Source:" label.
        prev_url:    Root-relative URL to the previous lesson, or ``None`` to
                     omit the ◀ link (e.g. this is the first lesson). See
                     :meth:`ConfigStore.adjacent_urls`.
        next_url:    Root-relative URL to the next lesson, or ``None`` to omit
                     the ▶ link.
        same_window: ``False`` (default) opens prev/next links in a new tab
                     (``target="_blank" rel="noopener"``) — required on
                     molab, same as :func:`eee_topbar`'s ``back_url``, where
                     same-window navigation duplicates its outer chrome. Pass
                     ``True`` for notebooks hosted outside molab. Only
                     affects prev/next — the "Source" link always opens in a
                     new tab, since it leaves the course entirely.

    Example cell::

        from eee_project.notebook_utils import eee_footer
        _prev_url, _next_url = _cfg.adjacent_urls("chapter_01/")
        eee_footer(mo, lang=lang_sel.value, prev_url=_prev_url, next_url=_next_url,
                   same_window=True)
    """
    lbl = _ui_label('footer_label', lang)
    base = _source_host_base()
    label_text = base.removeprefix("https://")
    _target_attr = "" if same_window else ' target="_blank" rel="noopener"'

    def _nav_link(url: "str | None", arrow: str) -> str:
        if not url:
            return '<span class="footer-nav-spacer"></span>'
        return f'<a class="footer-nav" href="{url}"{_target_attr}>{arrow}</a>'

    prev_html = _nav_link(prev_url, "◀")
    next_html = _nav_link(next_url, "▶")
    return mo.Html(f"""{_FOOTER_CSS}
<div id="eee-footer">
  {prev_html}
  <span class="footer-center">
    <span class="footer-label">{lbl}</span>
    <a href="{base}" target="_blank">{label_text}</a>
  </span>
  {next_html}
</div>""")


def magnify_image(mo, path, *, raw_base: str, width: "int | None" = None,
                   prefer_local: bool = False) -> Any:
    """Render an image that opens full-size in a new tab on click.

    The click-through ``<a href>`` always points at a remote raw-content URL
    (``raw_base`` + the file's name), never a base64 data-URI — confirmed in
    practice that a data-URI does NOT reliably open on click when the page is
    embedded in a sandboxed iframe (molab and the TG mini-app wrappers both
    embed notebooks this way). That constraint is about the click *target*,
    not image *display*: by default the inline thumbnail ``<img src>`` also
    uses that same remote URL (so it benefits from normal HTTP caching), but
    pass ``prefer_local=True`` to instead read the local file directly (as a
    data-URI) when present, falling back to the remote URL only if it isn't.
    That's for a lesson whose images haven't been pushed yet: the thumbnail
    renders immediately in local dev/preview rather than 404ing until the
    first push. Leave the default off for already-published lessons — it
    only trades away caching for a problem they don't have. Do not point the
    ``<a href>`` at a data-URI either way — that reintroduces the
    click-through bug this function exists to avoid.

    Args:
        mo:           The marimo module.
        path:         ``pathlib.Path`` to the local copy of the image.
        raw_base:     Base raw-content URL for the file's directory, e.g.
                       ``"https://codeberg.org/ORG/REPO/raw/branch/main/dir"``.
                       Required (no default) so every call site names its own
                       repo/branch/path explicitly.
        width:        Optional max-width in pixels for the inline thumbnail.
        prefer_local: When ``True``, read the thumbnail from the local file
                       (data-URI) if it exists, instead of the remote URL.
                       Default ``False`` matches every existing call site.

    Example cell::

        from pathlib import Path
        from eee_project.notebook_utils import magnify_image
        magnify_image(
            mo, Path(__file__).parent / "map.jpg",
            raw_base="https://codeberg.org/EEE-project/created_with_eee/raw/branch/main/odyssey/2026_06_15",
            width=280,
        )
    """
    url = f"{raw_base.rstrip('/')}/{path.name}"
    if prefer_local and path.exists():
        import base64
        import mimetypes
        _mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
        _b64 = base64.b64encode(path.read_bytes()).decode("ascii")
        img_src = f"data:{_mime};base64,{_b64}"
    else:
        img_src = url
    style = f"max-width:{width}px;" if width else "max-width:100%;"
    return mo.Html(
        f'<a href="{url}" target="_blank" rel="noopener">'
        f'<img src="{img_src}" style="{style}width:100%;border-radius:4px;'
        f'object-fit:cover;cursor:pointer"/>'
        f'</a>'
    )


# ════════════════════════════════════════ polytonic diacritics bar ══

try:
    import anywidget as _anywidget
    import traitlets as _traitlets
    _ANYWIDGET_OK = True
except ImportError:
    _ANYWIDGET_OK = False


# ═══════════════════════════════════ GA4 pageview tracker (anywidget) ══
# mo.Html() can't execute inline <script> tags — content inserted that way
# is inert, the same browser rule that makes innerHTML-inserted scripts
# inert (present in the DOM, never run). This is true on any marimo-
# rendered page, molab or local, not a molab-specific limitation. A real
# anywidget render() call, by contrast, genuinely executes: it fires
# gtag's tracking calls directly and dynamically creates the external
# <script src="...gtag/js"> tag via createElement+appendChild, which does
# execute (only *inline*, innerHTML-inserted scripts are inert — a
# dynamically created element is not).


def _make_ga_widget(mo, ga_config: "dict | None"):
    """Return an anywidget instance that fires a GA4 pageview, or None if
    ga_config has no measurement_id or anywidget isn't installed — either
    way GA is silently skipped."""
    measurement_id = ga_config.get("measurement_id") if ga_config else None
    if not measurement_id or not _ANYWIDGET_OK:
        return None
    return mo.ui.anywidget(_make_ga_widget_class(measurement_id)())


# document.title is main-thread state and a static export's <title> never changes: a real widget render() sets it.
_PAGE_TITLE_ESM = """\
function render({ model, el }) {
  el.style.display = "none";
  const apply = () => { document.title = model.get("page_title"); };
  apply();
  model.on("change:page_title", apply);
}
export default { render };
"""

if _ANYWIDGET_OK:
    class _PageTitleWidget(_anywidget.AnyWidget):
        _esm = _PAGE_TITLE_ESM
        page_title = _traitlets.Unicode("").tag(sync=True)


def _make_title_widget(mo, page_titles: "dict | str | None", lang: str):
    """Return an anywidget that sets the browser-tab title for *lang*, or
    None if *page_titles* is empty or anywidget isn't installed."""
    if not page_titles or not _ANYWIDGET_OK:
        return None
    if isinstance(page_titles, dict):
        title = page_titles.get(lang) or page_titles.get("en") or next(iter(page_titles.values()))
    else:
        title = page_titles
    return mo.ui.anywidget(_PageTitleWidget(page_title=title))


# ═══════════════════════════ cross-page language persistence (anywidget) ══
# localStorage is main-thread-only -- inaccessible from marimo's Pyodide
# kernel, which runs in a Web Worker (a plain `import js; js.localStorage`
# from notebook code raises AttributeError: "Did you mean: 'CacheStorage'?",
# CacheStorage being the Worker-accessible, async equivalent). A real
# anywidget's render() runs on the actual main thread like any other
# browser-rendered widget, so it has genuine localStorage access -- same
# reasoning as the GA tracker above, different browser API.
_LANG_ESM = """\
function render({ model, el }) {
  el.style.display = "none";
  const KEY = "eee_lang";
  const existing = localStorage.getItem(KEY) || "";
  // Another stored language is a value change (the cells run again); nothing stored or the same one goes as a custom message.
  let told = false;
  const tell = () => {
    const onShow = model.get("save") || model.get("shown") || "";  // after a change the saved language is the one on show
    if (told || (existing && !onShow)) return;
    told = true;
    if (existing && existing !== onShow) {
      model.set("stored", existing);
      model.save_changes();
    } else {
      model.send({ stored: existing });
    }
  };
  model.on("change:shown", tell);
  tell();
  model.on("change:save", () => {
    const v = model.get("save");
    if (v) localStorage.setItem(KEY, v);
  });
}
export default { render };
"""

if _ANYWIDGET_OK:
    class _LangPersistWidget(_anywidget.AnyWidget):
        _esm = _LANG_ESM
        # None means "the browser's async localStorage read hasn't landed
        # yet" -- distinct from "" (a real, confirmed localStorage miss).
        stored = _traitlets.Unicode(allow_none=True, default_value=None).tag(sync=True)
        save = _traitlets.Unicode("").tag(sync=True)
        # the language the page shows (set by language_selector): the browser compares the stored one with it
        shown = _traitlets.Unicode("").tag(sync=True)

        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.on_msg(self._on_browser_message)

        def _on_browser_message(self, _widget, content, _buffers):
            # what the browser has stored when that changes nothing on show: set here, so no cell runs again
            if isinstance(content, dict) and isinstance(content.get("stored"), str):
                self.stored = content["stored"]


def language_bridge(mo):
    """Anywidget bridge for cross-page UI-language persistence
    (browser ``localStorage``, key ``"eee_lang"``) — pass the result to
    :func:`language_selector` and :func:`language_picker` (or
    :func:`save_language_selection`).

    Returns ``None`` if ``anywidget`` isn't installed; the functions that
    take it degrade to a plain, non-persisted dropdown in that case.

    Must be created in its own cell (not inlined into
    :func:`language_selector`'s cell) — marimo's reactivity is
    cell-scoped, so :func:`language_selector` needs to take this bridge
    as an explicit cell parameter to be rerun once the browser's
    (asynchronous) stored-value read completes.

    That rerun happens only when the stored language differs from the one
    on show (since 1.27.3; see "Language persistence" in docs/api-patterns.md).
    """
    if not _ANYWIDGET_OK:
        return None
    return mo.ui.anywidget(_LangPersistWidget())


def language_selector(mo, bridge, options: dict | None = None, default: str = "en"):
    """``mo.ui.dropdown`` for UI language, seeded from *bridge*'s
    persisted value (see :func:`language_bridge`) once the browser read
    completes — until then, or if *bridge* is ``None``, starts at
    *default*. Falls back to *default* if the stored value isn't one of
    *options*' codes (e.g. a stale/removed language).

    Call from a cell that takes *bridge* as a parameter — marimo then
    reruns this cell (rebuilding the dropdown with the real stored
    value) the moment the browser read lands, since it's watching
    *bridge* for changes. The language the dropdown starts with goes into
    the bridge (``shown``): the browser reports a stored language as a
    change only when it differs from that one.
    """
    options = options or dict(_LANGUAGE_OPTIONS)
    initial_code = default
    if bridge is not None:
        stored = getattr(bridge, "stored", None)
        if stored is not None and stored in options.values():
            initial_code = stored
    initial_label = next((label for label, code in options.items() if code == initial_code), next(iter(options)))
    if bridge is not None:
        bridge.shown = options[initial_label]
    return mo.ui.dropdown(options=options, value=initial_label, label="🌐")


def language_picker(mo, lang_sel, bridge=None):
    """The language menu row: saves the choice of *lang_sel* through *bridge*
    (see :func:`save_language_selection`) and returns the row
    (``div.eee-lang-picker``) that holds the dropdown and the bridge.

    Call it as the last expression of its own cell, which takes *lang_sel*
    and *bridge* as parameters: the row must be shown, because that also
    starts the browser side of *bridge*. With *bridge* ``None`` the row holds
    the dropdown alone.
    """
    save_language_selection(bridge, lang_sel)
    return mo.Html(
        '<div class="eee-lang-picker" style="width:max-content;margin:6px 12px 0 auto;'
        'background:white;padding:6px 10px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,.12);">'
        f'{lang_sel}{"" if bridge is None else bridge}</div>'
    )


class KeptChoices(dict):
    """What the reader chose on a lesson page, kept while a change of the interface language builds the widgets again.

    Make one in a cell that reads no language: a write to it starts no rerun. It is a plain ``dict`` with methods for the widgets of a lesson.
    """

    def keep(self, name):
        """An ``on_change`` function that keeps the new value under *name*."""
        return lambda value: self.update({name: value})

    def label(self, options, name, default):
        """The label of the kept value of *name* among *options* (label -> value), else *default*."""
        return next((label for label, value in options.items() if value == self.get(name)), default)

    def ticked_rows(self, df, name):
        """The rows of the vocabulary table *df* (column ``Word``) whose word was ticked in the table *name*; None when none was."""
        words = self.get(name)
        if df is None or not words:
            return None
        return self._rows(df, words)

    def take_out(self, words, word):
        """Note that pass or Skip takes *word* out of the verb round of *words*: :meth:`rows_for_new_tense` brings it back."""
        now = {w["Word"] for w in words}
        out = self["verb_out"] if self.get("verb_left") == now else set()
        self["verb_out"], self["verb_left"] = out | {word}, now - {word}

    def rows_for_new_tense(self, df, tense, words):
        """The rows of *df* to tick when *tense* differs from the tense of the call before, else None (also on the first call and without *df*).

        They are the rows of *words*, the ticked words. When these are just the words left after the last :meth:`take_out`
        (nothing was ticked by hand since then), the words that were taken out come back too.
        """
        if self.setdefault("tense_used", tense) == tense:
            return None
        self["tense_used"] = tense
        chosen = {w["Word"] for w in words}
        if chosen == self.get("verb_left"):
            chosen |= self["verb_out"]
        return None if df is None else self._rows(df, chosen)

    @staticmethod
    def _rows(df, words):
        return [i for i, word in enumerate(df["Word"]) if str(word).strip() in words]


_DIA_CSS = _bar_css(".eee-dia-bar") + """\
.eee-dia-inp{width:100%;box-sizing:border-box;padding:6px 8px;font-size:16px;
  border:1px solid #ccc;border-radius:4px;margin-top:2px;
  font-family:'GFS Didot','New Athena Unicode','Noto Serif',serif}
"""

# Shared by both diacritics-bar ESM widgets (_DIA_ESM, _PARA_ESM) --
# was duplicated verbatim in each until 2026-07-26. clearMarks/clearAllMarks/
# getMarksFor take `activeMarks` as an explicit parameter rather than closing
# over it, since each widget's render() owns its own per-instance Map and
# these functions now live at module level, shared across every instance.
_DIACRITIC_CORE_JS = """\
const ALL_MARKS = [
  {ch: 'ά', dia: '\\u0301', label: 'acute',  cat: 'accent'},
  {ch: 'ὰ', dia: '\\u0300', label: 'grave',  cat: 'accent'},
  {ch: 'ᾶ', dia: '\\u0342', label: 'tilde',  cat: 'accent'},
  {ch: 'ἁ', dia: '\\u0314', label: 'rough',  cat: 'breath'},
  {ch: 'ἀ', dia: '\\u0313', label: 'smooth', cat: 'breath'},
  {ch: 'ᾳ', dia: '\\u0345', label: 'iotsub', cat: 'subscr'},
  {ch: 'ϊ', dia: '\\u0308', label: 'diaer',  cat: 'diaer'},
];

// Modern Greek monotonic orthography (post-1982) only uses the acute accent
// and diaeresis -- grave/circumflex accent and breathing/iota-subscript are
// polytonic-only and would confuse a Modern Greek exercise, not just clutter it.
const MONOTONIC_MARKS = ALL_MARKS.filter(m => m.label === 'acute' || m.cat === 'diaer');

// Clicking a mark clears its own category plus any listed exclusions.
const EXCL = {
  accent: ['accent'],
  breath: ['breath', 'diaer'],
  subscr: ['subscr', 'diaer'],
  diaer:  ['diaer', 'breath', 'subscr'],
};

// Canonical order: breathing must precede accent in NFD for correct NFC composition.
// (Both have CCC 230, so Unicode does not reorder them automatically.)
const CAT_ORDER = {breath: 0, accent: 1, diaer: 2, subscr: 3};

const VOWELS = new Set('αεηιουωΑΕΗΙΟΥΩ');
const DIA_VOWELS = {
  '\\u0342': new Set('αηιυωΑΗΙΥΩ'),
  '\\u0345': new Set('αηωΑΗΩ'),
  '\\u0308': new Set('ιυΙΥ'),
};

function getMarksFor(activeMarks, base) {
  const m = [...activeMarks.entries()]
    .sort(([a], [b]) => (CAT_ORDER[a] ?? 9) - (CAT_ORDER[b] ?? 9))
    .filter(([, {dia}]) => { const s = DIA_VOWELS[dia]; return !s || s.has(base); })
    .map(([, {dia}]) => dia).join('');
  return m || null;
}

function clearMarks(activeMarks, ...cats) {
  for (const cat of cats) {
    const m = activeMarks.get(cat);
    if (m) { m.btn.classList.remove('dia-active'); activeMarks.delete(cat); }
  }
}

function clearAllMarks(activeMarks) {
  for (const {btn} of activeMarks.values()) btn.classList.remove('dia-active');
  activeMarks.clear();
}

function makeMarkButton(ch, label) {
  const btn = document.createElement('button');
  btn.innerHTML = `<span class="dia-ch">${ch}</span><span class="dia-sub">${label}</span>`;
  btn.addEventListener('mousedown', e => e.preventDefault());
  return btn;
}

function makeClearButton() {
  const btn = document.createElement('button');
  btn.className = 'dia-clr';
  btn.innerHTML = '<span class="dia-ch">✕</span><span class="dia-sub">clear</span>';
  btn.addEventListener('mousedown', e => e.preventDefault());
  return btn;
}

// The mark buttons are off until the user switches them on; the browser keeps the choice, for every form.
const DIA_KEY = 'eee_dia_buttons';
function makeMarkSwitch(model, bar, activeMarks, refocus) {
  const tgl = document.createElement('button');
  tgl.className = 'dia-tgl';
  const marks = document.createElement('span');
  marks.className = 'dia-marks';
  tgl.textContent = model.get('toggle_label');
  let on = false;
  try { on = localStorage.getItem(DIA_KEY) === 'on'; } catch {}  // blocked storage: off
  const show = value => {
    on = value;
    marks.style.display = on ? 'contents' : 'none';  // contents: the buttons stay items of the bar's row
    tgl.classList.toggle('dia-active', on);
    tgl.setAttribute('aria-pressed', String(on));
    if (!on) clearAllMarks(activeMarks);
  };
  show(on);
  const onSwitch = e => show(e.detail);
  window.addEventListener(DIA_KEY, onSwitch);
  tgl.addEventListener('mousedown', e => e.preventDefault());
  tgl.addEventListener('click', () => {
    const next = !on;
    try { localStorage.setItem(DIA_KEY, next ? 'on' : 'off'); } catch {}
    window.dispatchEvent(new CustomEvent(DIA_KEY, {detail: next}));
    refocus();
  });
  bar.append(tgl, marks);
  return {marks, release: () => window.removeEventListener(DIA_KEY, onSwitch)};
}

// Toggles `cat`'s mark: clears it if `dia` is already the active mark for
// that category, otherwise clears whatever EXCL[cat] conflicts with it and
// activates this one. Pure activeMarks/DOM-class mutation -- doesn't touch
// focus, since which element to refocus differs by widget (a single fixed
// input vs. whichever field currently has focus).
function toggleMark(activeMarks, cat, dia, btn) {
  const cur = activeMarks.get(cat);
  if (cur && cur.dia === dia) {
    clearMarks(activeMarks, cat);
  } else {
    clearMarks(activeMarks, ...(EXCL[cat] || [cat]));
    activeMarks.set(cat, {dia, btn});
    btn.classList.add('dia-active');
  }
}

// Strips the diacritic marks from the character immediately before `pos` in
// `inp.value` (NFD-decompose, drop combining marks, NFC-recompose) and
// updates inp.value + its selection to match. Returns the new cursor
// position, or null if pos was 0 (nothing before the cursor to strip --
// caller decides what "nothing to do" means for it, e.g. still refocusing).
// Deliberately does not persist the change (model.set/save_changes) or
// refocus -- callers persist differently (immediate vs. debounced).
function stripLastDiacritic(inp, pos) {
  if (pos === 0) return null;
  const chars = Array.from(inp.value.slice(0, pos));
  const last = chars.pop();
  const stripped = last.normalize('NFD').replace(/[̀-ͯ]/g, '').normalize('NFC');
  const pre = chars.join('');
  inp.value = pre + stripped + inp.value.slice(pos);
  const newPos = pre.length + stripped.length;
  inp.setSelectionRange(newPos, newPos);
  return newPos;
}
"""

# The input lives INSIDE the widget so beforeinput fires without crossing
# the marimo-text shadow DOM boundary.
_DIA_ESM = _DIACRITIC_CORE_JS + """\
function render({ model, el }) {
  const activeMarks = new Map(); // cat → {dia, btn}
  let biSnapshot = null;         // {value, pos} saved in beforeinput for Android fix

  const bar = document.createElement('div');
  bar.className = 'eee-dia-bar';

  const sp = document.createElement('span');
  sp.className = 'dia-lbl';
  const syncLabel = () => {
    const lbl = model.get('label') || '';
    sp.textContent = lbl;
    sp.style.display = lbl ? '' : 'none';
  };
  syncLabel();
  model.on('change:label', syncLabel);
  bar.appendChild(sp);

  const inp = document.createElement('input');
  inp.type = 'text';
  inp.className = 'eee-dia-inp';
  const syncPlaceholder = () => { inp.placeholder = model.get('placeholder') || ''; };
  syncPlaceholder();
  model.on('change:placeholder', syncPlaceholder);

  const sw = makeMarkSwitch(model, bar, activeMarks, () => inp.focus());
  const MARKS = model.get('polytonic') ? ALL_MARKS : MONOTONIC_MARKS;
  for (const {ch, dia, label, cat} of MARKS) {
    const btn = makeMarkButton(ch, label);
    btn.addEventListener('click', () => {
      toggleMark(activeMarks, cat, dia, btn);
      inp.focus();
    });
    sw.marks.appendChild(btn);
  }

  const clr = makeClearButton();
  clr.addEventListener('click', () => {
    clearAllMarks(activeMarks);
    const pos = inp.selectionStart ?? inp.value.length;
    const newPos = stripLastDiacritic(inp, pos);
    if (newPos !== null) {
      model.set('value', inp.value);
      model.save_changes();
      inp.setSelectionRange(newPos, newPos);
    }
    inp.focus();
  });
  sw.marks.appendChild(clr);

  inp.addEventListener('beforeinput', e => {
    biSnapshot = null;
    if (!activeMarks.size || (e.inputType !== 'insertText' && e.inputType !== 'insertCompositionText') || !e.data) return;
    const base = e.data.normalize('NFD')[0];
    if (!VOWELS.has(base)) { clearAllMarks(activeMarks); return; }
    const marks = getMarksFor(activeMarks, base);
    if (!marks) return;
    e.preventDefault();
    const start = inp.selectionStart ?? inp.value.length;
    const end   = inp.selectionEnd   ?? start;
    const composed = (base + marks).normalize('NFC');
    const newVal = inp.value.slice(0, start) + composed + inp.value.slice(end);
    const newPos = start + composed.length;
    inp.value = newVal;
    inp.setSelectionRange(newPos, newPos);
    biSnapshot = {value: newVal, pos: newPos};
    model.set('value', newVal);
    model.save_changes();
  });

  inp.addEventListener('input', e => {
    if (biSnapshot) {
      // Android ignored beforeinput.preventDefault() (inputType may be insertCompositionText).
      // Restore the composed state we saved in beforeinput.
      inp.value = biSnapshot.value;
      inp.setSelectionRange(biSnapshot.pos, biSnapshot.pos);
      biSnapshot = null;
      model.set('value', inp.value);
      model.save_changes();
      return;
    }
    model.set('value', inp.value);
    model.save_changes();
  });

  // keydown handles desktop Enter (stopPropagation prevents marimo eating it;
  // preventDefault prevents form double-submit)
  inp.addEventListener('keydown', e => {
    if (e.key === 'Enter') {
      e.stopPropagation();
      // an Enter of an input method only confirms the composed text (Safari: keyCode 229): not cancelled here
      if (e.isComposing || e.keyCode === 229) return;
      e.preventDefault();
      model.set('enter_pressed', (model.get('enter_pressed') || 0) + 1);
      model.save_changes();
    }
  });

  // form submit handles mobile "Go" button (doesn't fire keydown 'Enter')
  const form = document.createElement('form');
  form.style.display = 'contents';
  form.addEventListener('submit', e => {
    e.preventDefault();
    model.set('enter_pressed', (model.get('enter_pressed') || 0) + 1);
    model.save_changes();
  });
  form.appendChild(inp);

  inp.value = model.get('value') || '';
  model.on('change:value', () => { inp.value = model.get('value') || ''; });

  el.appendChild(bar);
  el.appendChild(form);
  return sw.release;
}
export default { render };
"""


if _ANYWIDGET_OK:
    class _DiacriticsTextWidget(_anywidget.AnyWidget):
        _css = _DIA_CSS
        _esm = _DIA_ESM
        value = _traitlets.Unicode("").tag(sync=True)
        enter_pressed = _traitlets.Int(0).tag(sync=True)
        polytonic = _traitlets.Bool(True).tag(sync=True)
        placeholder = _traitlets.Unicode("").tag(sync=True)
        label = _traitlets.Unicode("").tag(sync=True)
        toggle_label = _traitlets.Unicode("").tag(sync=True)


class _DiacriticsElement:
    """Thin wrapper: exposes .value as a plain string; display forwards to widget."""

    def __init__(self, ui_widget: Any) -> None:
        self._ui = ui_widget

    @property
    def value(self) -> str:
        return self._ui.widget.value

    @property
    def enter_pressed(self) -> int:
        """Increments each time Enter is pressed in the input (not for an Enter that only
        confirms an input method) — treat as a second
        "check requested" signal alongside a submit button's own click counter
        (same convention as ``make_paradigm_form``'s ``.widget.submit_request["request_id"]``)."""
        return self._ui.widget.enter_pressed

    @property
    def label(self) -> str:
        """Label text; assigning it updates the rendered widget in place."""
        return self._ui.widget.label

    @label.setter
    def label(self, text: str) -> None:
        self._ui.widget.label = text

    @property
    def placeholder(self) -> str:
        """Placeholder text; assigning it updates the rendered widget in place."""
        return self._ui.widget.placeholder

    @placeholder.setter
    def placeholder(self, text: str) -> None:
        self._ui.widget.placeholder = text

    def _mime_(self) -> Any:
        return self._ui._mime_()


def diacritics_text(mo, *, placeholder: str = "", label: str = "", value: str = "",
                     polytonic: bool = True, lang: "str | None" = None) -> Any:
    """Combined diacritics bar + text input widget.

    Returns an element whose ``.value`` is the typed text as a plain string
    (drop-in for ``mo.ui.text().value``); assigning its ``.label`` or
    ``.placeholder`` updates the rendered widget in place.
    Buttons stay highlighted until pressed again (persistent diacritic mode).
    The mark buttons are off until the user switches them on with the «Diacritics buttons» switch; the browser
    keeps that choice. ``lang`` (``ru``/``en``/``el``) picks the text of the switch, English without it.
    ``polytonic`` (default ``True``, matching this function's original
    Ancient-Greek-only behavior): ``False`` shows only the acute accent and
    diaeresis (Modern Greek's monotonic orthography) instead of the full
    breathing/circumflex/iota-subscript mark set, which would confuse a
    Modern Greek exercise. Mirrors :func:`make_paradigm_form`'s own
    ``polytonic`` parameter — prefer ``self._cfg.polytonic`` (from
    :class:`GreekConfig`) over hardcoding, same as that function's callers do.
    Requires ``anywidget``. See ``GreekUtils.word_write_question`` for the
    ``.enter_pressed`` reactivity caveat if hand-rolling a cell around this.
    """
    if not _ANYWIDGET_OK:
        return mo.ui.text(placeholder=placeholder or "Greek word…", full_width=True,
                          value=value)
    inst = _DiacriticsTextWidget()
    inst.polytonic = polytonic
    inst.toggle_label = _ui_label("dia_toggle_label", lang)
    inst.placeholder = placeholder
    inst.label = label
    if value:
        inst.value = value
    return _DiacriticsElement(mo.ui.anywidget(inst))


# ════════════════════════════════════════ paradigm form widget ══

_PARA_CSS = _bar_css(".eee-para-bar", "margin:6px 0 8px") + """\
.eee-para-row{display:flex;align-items:center;gap:10px;margin:3px 0}
.eee-para-lbl{min-width:58px;font-size:13px;color:#444;font-family:sans-serif;text-align:right}
@supports (color:light-dark(#000,#fff)){.eee-para-lbl{color:light-dark(#444,#ccc)}}
.eee-para-inp{flex:1;min-width:0;padding:5px 8px;font-size:15px;border:1px solid #ccc;border-radius:4px;
  font-family:'GFS Didot','New Athena Unicode','Noto Serif',serif}
.eee-para-inp:focus{outline:none;border-color:#003d82;box-shadow:0 0 0 2px rgba(0,61,130,0.15)}
.eee-para-note{margin:0 0 4px;font-size:13px;line-height:1.4;color:#b3261e;font-family:sans-serif}
@supports (color:light-dark(#000,#fff)){.eee-para-note{color:light-dark(#b3261e,#ff8a80)}}
"""

_PARA_ESM = _DIACRITIC_CORE_JS + r"""
function render({model,el}){
  // anywidget calls this fresh for every new widget instance, and
  // make_paradigm_form() always constructs a brand-new _ParadigmFormWidget
  // (paradigm_drill_widgets() creates one per word, never reuses/caches
  // one across words) -- so the lock state below is naturally scoped to
  // one word's drill. If that ever changes (e.g. a widget instance gets
  // reused/cached across words), the lock-request bookkeeping would need
  // to be reset explicitly on each new word instead.
  const MARKS=model.get('polytonic')?ALL_MARKS:MONOTONIC_MARKS;
  const activeMarks=new Map();
  let focusedInp=null;
  let biSnap=null;
  // submit_request.request_id doubles as the request id (each fireSubmit
  // sends the next value and every reply echoes back the one it answered),
  // so no separate "last sent" counter is needed -- model.get('submit_request')
  // after a model.set() already reads the just-sent value, synchronously,
  // before save_changes() does the real network round trip.
  const pendingOrigin=new Map();  // request_id -> origin field index, while its reply is in flight

  function focusAndSelect(inp){inp.focus();inp.select();}

  // A field can (rarely) have more than one request in flight -- fireSubmit
  // itself refuses to re-lock an already-locked field, but the mobile "Go"
  // form-submit path and the keydown path both funnel through it, so treat
  // this as belt-and-suspenders rather than assuming it can't happen. Only
  // actually unlock once no *other* pending request still names this field --
  // unlocking on any single reply, even a stale or superseded one, would
  // reopen the corruption window for whichever request is still outstanding.
  function releaseLock(idx){
    for(const v of pendingOrigin.values())if(v===idx)return;
    inputs[idx].readOnly=false;
  }

  let _debTimer=0;  // not 0 while typed text waits to be sent
  function flushValues(){
    clearTimeout(_debTimer);
    _debTimer=0;
    model.set('values',inputs.map(inp=>inp.value));
  }
  function updateValues(){
    clearTimeout(_debTimer);
    _debTimer=setTimeout(()=>{flushValues();model.save_changes();},300);
  }
  // A click on a button takes the focus from the field first: send the typed text now, so that Python has it before the click.
  function flushOnBlur(){
    if(!_debTimer)return;
    flushValues();
    model.save_changes();
  }

  const bar=document.createElement('div');
  bar.className='eee-para-bar';

  const sw=makeMarkSwitch(model,bar,activeMarks,()=>focusedInp&&focusedInp.focus());
  for(const{ch,dia,label,cat}of MARKS){
    const btn=makeMarkButton(ch,label);
    btn.addEventListener('click',()=>{
      toggleMark(activeMarks,cat,dia,btn);
      if(focusedInp)focusedInp.focus();
    });
    sw.marks.appendChild(btn);
  }

  const clrBtn=makeClearButton();
  clrBtn.addEventListener('click',()=>{
    clearAllMarks(activeMarks);
    if(!focusedInp||focusedInp.readOnly)return;
    const inp=focusedInp;
    const pos=inp.selectionStart??inp.value.length;
    const newPos=stripLastDiacritic(inp,pos);
    if(newPos!==null){showNote(inputs.indexOf(inp),null);updateValues();inp.setSelectionRange(newPos,newPos);}
    inp.focus();
  });
  sw.marks.appendChild(clrBtn);
  el.appendChild(bar);

  const inputs=[];
  const labels=model.get('labels')||[];
  const initVals=model.get('values')||[];

  // A wrong answer's lines go under their own field: the message block below the rows is off a phone's screen. No lines hides it.
  const notes=[];
  function showNote(i,lines,scroll){
    let n=notes[i];
    if(!lines||!lines.length){if(n)n.hidden=true;return;}
    if(!n){
      n=document.createElement('div');
      n.className='eee-para-note';
      n.setAttribute('role','status');
      inputs[i].parentElement.after(n);
      notes[i]=n;
    }
    n.replaceChildren(...lines.map(t=>{const d=document.createElement('div');d.textContent=t;return d;}));
    n.hidden=false;
    if(scroll)n.scrollIntoView({block:'nearest'});
  }

  // shared by keydown-Enter and mobile "Go" (form submit) below — idx is
  // -1 (submit_request.field_index's own documented "unset" default) when
  // nothing was focused; fireSubmit skips locking/pendingOrigin entirely
  // for it below, so change:focus_request's reply naturally finds no
  // origin to act on instead of needing its own -1 check.
  function fireSubmit(idx){
    // Already locked (a reply for this field is still in flight) -- a
    // repeat Enter/"Go" while waiting can't mean anything new since the
    // field is read-only and hasn't changed, so drop it instead of piling
    // up a second concurrent request for the same field.
    if(idx>=0&&idx<inputs.length&&inputs[idx].readOnly)return;
    flushValues();
    const reqId=(model.get('submit_request').request_id||0)+1;
    if(idx>=0&&idx<inputs.length){
      // Lock the field the instant Enter fires. Python's validation is a
      // real async round trip (a full reactive-cell rerun); without this,
      // an impatient typist's next keystrokes land in this still-focused
      // field instead of waiting -- which was the actual cause of both
      // "focus jumps to a stale field" and "my typing erases itself" (a
      // late .select() landing mid-keystroke). Released the moment the
      // reply for reqId comes back, or after 3s as a backstop in case a
      // reply never arrives for this exact request.
      inputs[idx].readOnly=true;
      pendingOrigin.set(reqId,idx);
      setTimeout(()=>{
        if(pendingOrigin.delete(reqId))releaseLock(idx);
      },3000);
    }
    // request_id and field_index only ever mean something together (a
    // count with no origin field, or vice versa, is meaningless here), so
    // one Dict trait replaces what used to be two separate Int traits --
    // both fields land in the same model.set() call, with no window where
    // a listener could see one updated but not the other. Deliberately NOT
    // merged further with focus_request into a single bidirectional trait:
    // model.set() fires this same client's own change: handlers
    // synchronously (confirmed empirically), so a trait written by both
    // sides would need explicit self-echo detection that submit_request
    // (JS-only writer) and focus_request (Python-only writer) each avoid
    // by construction.
    model.set('submit_request',{request_id:reqId,field_index:idx});
    model.save_changes();
  }

  // form submit handles mobile "Go" button (doesn't fire keydown 'Enter')
  const form=document.createElement('form');
  form.style.display='contents';
  form.addEventListener('submit',e=>{
    e.preventDefault();
    fireSubmit(inputs.indexOf(focusedInp));
  });

  labels.forEach((lbl,i)=>{
    const row=document.createElement('div');
    row.className='eee-para-row';
    const lblEl=document.createElement('span');
    lblEl.className='eee-para-lbl';
    lblEl.textContent=lbl;
    const inp=document.createElement('input');
    inp.type='text';
    // without it a phone keyboard makes Enter a «Next» key in every field but the last
    inp.enterKeyHint='go';
    inp.className='eee-para-inp';
    inp.value=initVals[i]||'';
    inp.addEventListener('focus',()=>{focusedInp=inp;});
    inp.addEventListener('blur',flushOnBlur);
    inp.addEventListener('keydown',e=>{
      if(e.key!=='Enter')return;
      // an Enter of an input method only confirms the composed text (Safari: keyCode 229): not cancelled here
      if(e.isComposing||e.keyCode===229)return;
      e.preventDefault();
      fireSubmit(i);
    });
    inp.addEventListener('beforeinput',e=>{
      biSnap=null;
      // readOnly blocks the browser's own native text insertion, but this
      // handler bypasses that entirely with its own preventDefault()+manual
      // inp.value= assignment below -- readOnly must be checked explicitly
      // here too, or a locked field can still be edited via diacritic
      // mark composition even though plain typing is correctly blocked.
      if(inp.readOnly)return;
      if(!activeMarks.size||(e.inputType!=='insertText'&&e.inputType!=='insertCompositionText')||!e.data)return;
      const base=e.data.normalize('NFD')[0];
      if(!VOWELS.has(base)){clearAllMarks(activeMarks);return;}
      const marks=getMarksFor(activeMarks,base);
      if(!marks)return;
      e.preventDefault();
      const s=inp.selectionStart??inp.value.length,end=inp.selectionEnd??s;
      const composed=(base+marks).normalize('NFC');
      inp.value=inp.value.slice(0,s)+composed+inp.value.slice(end);
      inp.setSelectionRange(s+composed.length,s+composed.length);
      biSnap={inp,value:inp.value,pos:s+composed.length};
      updateValues();
    });
    inp.addEventListener('input',()=>{
      showNote(i,null);
      if(biSnap&&biSnap.inp===inp){
        inp.value=biSnap.value;inp.setSelectionRange(biSnap.pos,biSnap.pos);biSnap=null;
        updateValues();return;
      }
      updateValues();
    });
    row.appendChild(lblEl);row.appendChild(inp);
    form.appendChild(row);
    inputs.push(inp);
  });
  el.appendChild(form);

  // Auto-focus the first field on mount -- e.g. right after advancing to a
  // fresh word's form, so typing can start immediately without a manual
  // click. This cell also reruns for reasons that have nothing to do with
  // the word advancing (e.g. a language switch, which rebuilds this widget
  // for the *same* word), so only steal focus when nothing else already
  // has it -- otherwise this would yank focus away from wherever the user
  // actually is. When the previous word's form loses focus (its DOM node
  // gets removed on advance), the browser moves focus to <body>, which is
  // exactly the case this is meant to catch. Page load looks the same, so a
  // first field below the fold is skipped too: focus() would scroll down to it.
  if (inputs.length && (!document.activeElement || document.activeElement === document.body) && inputs[0].getBoundingClientRect().bottom <= window.innerHeight) {
    focusAndSelect(inputs[0]);
  }

  // Unlike the beforeinput/clrBtn guards above, this one doesn't need its
  // own readOnly check: values is only ever written by flushValues() below
  // (client -> server), so a change:values event is always an echo of data
  // this same client just sent -- reapplying it to a locked field re-sets
  // the same value already there, never a surprising external overwrite.
  model.on('change:values',()=>{
    const vals=model.get('values')||[];
    inputs.forEach((inp,i)=>{if(inp.value!==(vals[i]||''))inp.value=vals[i]||'';});
  });

  model.on('change:focus_request',()=>{
    const{request_id,advance_to,note,notes,values,check}=model.get('focus_request')||{};
    const originIdx=pendingOrigin.get(request_id);
    // notes: one list of lines per field, for the checked values; a field edited since then is left alone
    if(notes){
      const first=notes[originIdx]?.length?originIdx:notes.findIndex(n=>n.length);
      const scroll=originIdx!==undefined||check;
      inputs.forEach((inp,i)=>{if(inp.value===values[i])showNote(i,notes[i],scroll&&i===first);});
    }
    // No locked field matches this reply (nothing was focused when Enter
    // fired, so fireSubmit never locked or recorded an origin for it) --
    // nothing to unlock or apply.
    if(originIdx===undefined)return;
    pendingOrigin.delete(request_id);
    releaseLock(originIdx);
    if(!notes)showNote(originIdx,note,true);
    // A newer Enter has been sent since this reply was computed -- it's
    // for a request that's no longer the latest, so don't act on it.
    if(request_id!==(model.get('submit_request').request_id||0))return;
    // The user has manually moved away (click/tab) from the origin field
    // since submitting -- respect that instead of yanking focus back.
    if(focusedInp!==inputs[originIdx])return;
    // advance_to is null on a wrong answer or the last field -- this reply
    // exists only to release the lock, there's nowhere to move focus to.
    if(advance_to!=null&&advance_to<inputs.length){focusAndSelect(inputs[advance_to]);}
  });
  return sw.release;
}
export default{render};
"""


if _ANYWIDGET_OK:
    class _ParadigmFormWidget(_anywidget.AnyWidget):
        _css = _PARA_CSS
        _esm = _PARA_ESM
        labels = _traitlets.List(_traitlets.Unicode()).tag(sync=True)
        values = _traitlets.List(_traitlets.Unicode()).tag(sync=True)
        submit_request = _traitlets.Dict().tag(sync=True)
        focus_request = _traitlets.Dict().tag(sync=True)
        polytonic = _traitlets.Bool(True).tag(sync=True)
        toggle_label = _traitlets.Unicode("").tag(sync=True)


def make_paradigm_form(mo, labels, values=None, polytonic=True, lang: "str | None" = None):
    """Multi-input paradigm drill form with a shared diacritics bar.

    Returns a ``mo.ui.anywidget`` whose ``.widget.values`` is a list of strings
    (one per label), suitable for verb/noun paradigm exercises.
    Requires ``anywidget``.

    ``values``: optional pre-fill, one string per label (e.g. to restore
    what was previously typed for this word when navigating back to it).
    Defaults to blank fields. Length must match ``labels`` if given.

    ``polytonic``: ``True`` (default) shows the full mark set (acute, grave,
    circumflex, rough/smooth breathing, iota subscript, diaeresis) for Ancient
    Greek. ``False`` shows only acute accent and diaeresis — the two marks
    Modern Greek's monotonic orthography actually uses; breathing marks and
    iota subscript were dropped in the 1982 reform, so offering them for
    Modern Greek content is confusing, not just unnecessary. Pass
    ``config.polytonic`` (from :class:`GreekConfig`) rather than hardcoding.

    The mark buttons are off until the user switches them on with the «Diacritics buttons» switch; the browser
    keeps that choice. ``lang`` (``ru``/``en``/``el``) picks the text of the switch, English without it.

    Typed text reaches ``.widget.values`` 300 ms after the last key, and at
    once when a field loses focus: a click on a button right after typing
    reads the typed text.

    On mount, the first field auto-focuses (and its existing value, if
    any, is selected) — but only when nothing else already has focus, so
    a widget rebuilt for a reason unrelated to genuinely showing a new
    word (e.g. a language switch elsewhere on the page) doesn't steal
    focus from wherever the user actually is.

    Pressing Enter in any field (desktop keydown, or a mobile virtual
    keyboard's "Go"/submit action — both wired) flushes the current values
    immediately (no debounce wait) and sets
    ``.widget.submit_request = {"request_id": seq, "field_index": idx}``
    (``field_index`` is ``-1`` if none was focused) — treat a new
    ``request_id`` as an additional "check" trigger alongside a submit
    button, the same way the button's own click counter is watched. The
    triggering field is locked read-only client-side until a reply comes
    back (see below), so it can't take an "advance was correct — jump
    here" reply based on a value the user already changed again.

    Set ``.widget.focus_request = {"request_id": seq, "advance_to": index}``
    (pair ``request_id`` with ``submit_request["request_id"]`` — both to
    guarantee change-detection and because the JS side matches it against
    the request it's still waiting on; a reply for any other ``request_id``
    is superseded) to move focus to a field programmatically — e.g. to the
    next field after confirming the current one is correct via a per-slot
    check. Reply on *every* Enter, including a wrong answer or the last
    field (``advance_to=None``) — the field stays locked until its exact
    ``request_id`` gets a reply, so a reply that only unlocks and moves
    nowhere is still required.

    A reply may also carry ``"note": [line, ...]`` (plain-text lines): the form
    draws them right under the field the Enter came from, scrolls them into
    view when they are off the screen, and removes them when that field is
    edited or when a reply without a ``note`` comes for it. Use it to say why a
    wrong answer is wrong: a phone shows only a few rows. The
    ``*_paradigm_drill_form`` helpers send ``"notes"`` (one list of lines per
    field) with ``"values"`` (the checked answers) instead.
    """
    if not _ANYWIDGET_OK:
        raise ImportError("anywidget is required for make_paradigm_form")
    w = _ParadigmFormWidget()
    w.labels = list(labels)
    w.values = list(values) if values is not None else [""] * len(labels)
    w.polytonic = polytonic
    w.toggle_label = _ui_label("dia_toggle_label", lang)
    return mo.ui.anywidget(w)


# ════════════════════════════════════════ interactive text (clickable words) ══

_ITEXT_CSS_BASE = """\
.eee-itext{font-family:'Gentium Plus','GFS Didot',serif;font-size:1.15em;line-height:2;white-space:nowrap;flex-shrink:0}
.eee-itext .gk-word{cursor:pointer;border-bottom:1px dotted #7a7a7a;padding-bottom:0}
.eee-itext .gk-word:hover{border-bottom-color:#003d82}
.eee-itext .gk-word:focus{outline:2px solid #003d82;outline-offset:1px}
.eee-itext .gk-word.homer{background:#f2ecd8;color:#1d1d1b}
.eee-itext.wrap{white-space:normal;flex-shrink:1;min-width:0;line-height:1.5}
.eee-itext .eee-line{padding-left:1.1em;text-indent:-1.1em;text-wrap:balance}
@supports (color:light-dark(#000,#fff)){
.eee-itext .gk-word:hover{border-bottom-color:light-dark(#003d82,#9cc4f5)}
.eee-itext .gk-word:focus{outline-color:light-dark(#003d82,#9cc4f5)}
}
"""
# Declared last, so the selected word beats every highlight class, including ones added via `css=`.
# Pale highlights carry dark text: the inherited text is light in a dark theme.
_ITEXT_CSS_ACTIVE = ".eee-itext .gk-word.active{background:#dceeff;color:#1d1d1b;border-bottom:2px solid #003d82}\n"
_ITEXT_CSS = _ITEXT_CSS_BASE + _ITEXT_CSS_ACTIVE
# Only a widget with a translation gets these: inline-size containment would collapse a nowrap widget in a row.
_ITEXT_CSS_TR = """\
.eee-stanza-wrap{container-type:inline-size}
.eee-stanza{display:grid;grid-template-columns:minmax(0,1fr);gap:1.2em;align-items:start}
@container (min-width: __PX__px){.eee-stanza{grid-template-columns:minmax(0,1.15fr) minmax(0,1fr)}}
.eee-tr{border:1px solid rgba(127,127,127,.45);border-radius:10px;background:rgba(127,127,127,.08);padding:.75em .9em;line-height:1.5}
.eee-tr-line{padding-left:1.1em;text-indent:-1.1em}
.eee-tr-line + .eee-tr-line{margin-top:.2em}
.eee-tr .gk-note{cursor:pointer;color:var(--eee-note-color,#2b6cc4);border-bottom:1px dotted var(--eee-note-color,#2b6cc4)}
.eee-tr .gk-note:hover{border-bottom-color:#003d82}
.eee-tr .gk-note:focus{outline:2px solid #003d82;outline-offset:1px}
@supports (color:light-dark(#000,#fff)){
.eee-tr .gk-note{color:var(--eee-note-color,light-dark(#2b6cc4,#8ab8f0));border-bottom-color:var(--eee-note-color,light-dark(#2b6cc4,#8ab8f0))}
.eee-tr .gk-note:hover{border-bottom-color:light-dark(#003d82,#9cc4f5)}
.eee-tr .gk-note:focus{outline-color:light-dark(#003d82,#9cc4f5)}
}
.eee-tr .gk-note.active{background:#dceeff;color:#1d1d1b;border-bottom:2px solid #003d82}
"""

# Tokenizer/normalizer mirror norm_grc_surface (strip_diacritics + strip
# "',.··᾽᾿ʼ", including both the middle dot U+00B7 and Greek ano teleia
# U+0387) so a rendered token's key matches a `clickable` set built by that
# function (e.g. via the public grc_coverage_words(..., mode="none", ...)) --
# NOT the pilot notebook's separate _norm/_bare pair, which strips a
# different punctuation set.
_ITEXT_ESM = r"""
const EDGE_PUNCT = /^[',.··᾽᾿ʼ]+|[',.··᾽᾿ʼ]+$/g;

function normKey(text) {
  return text.replace(EDGE_PUNCT, '')
    .normalize('NFD').replace(/[̀-ͯ]/g, '').normalize('NFC');
}

function bareText(html) {
  let text = '', inTag = false;
  for (const ch of html) {
    if (ch === '<') inTag = true;
    else if (ch === '>') inTag = false;
    else if (!inTag) text += ch;
  }
  return text.replace(EDGE_PUNCT, '');
}

function splitTokens(html) {
  const tokens = [];
  let buf = '', depth = 0;
  for (const ch of html) {
    if (ch === '<') { depth++; buf += ch; }
    else if (ch === '>') { depth--; buf += ch; }
    else if (ch === ' ' && depth === 0) { if (buf) tokens.push(buf); buf = ''; }
    else buf += ch;
  }
  if (buf) tokens.push(buf);
  return tokens;
}

function escapeHtml(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function render({ model, el }) {
  // marimo can replace the adopted style sheets of the shadow root after the widget has added its own: keep the rules in a <style> too.
  const shadow = el.getRootNode();
  if (shadow instanceof ShadowRoot) {
    const style = shadow.querySelector('style[data-eee-itext]') || shadow.appendChild(document.createElement('style'));
    style.setAttribute('data-eee-itext', '');
    const applyCss = () => { style.textContent = model.get('_css') || ''; };
    applyCss();
    model.on('change:_css', applyCss);
  }

  const container = document.createElement('div');
  container.className = 'eee-itext';
  // With a translation, text and card sit in one grid (root); without one, the text is el's only child.
  const root = document.createElement('div');
  root.className = 'eee-stanza-wrap';
  const grid = document.createElement('div');
  grid.className = 'eee-stanza';
  const trHost = document.createElement('div');
  grid.appendChild(container);
  grid.appendChild(trHost);
  root.appendChild(grid);

  function draw() {
    const lines = model.get('lines') || [];
    const clickableSet = new Set(model.get('clickable') || []);
    const classSets = Object.entries(model.get('word_classes') || {})
      .map(([cls, forms]) => [cls, new Set(forms)]);
    const showIctus = model.get('show_ictus');
    const ictusHtml = model.get('ictus_html') || {};
    const selected = model.get('selected_word') || '';
    const wrap = !!model.get('wrap');
    container.className = wrap ? 'eee-itext wrap' : 'eee-itext';

    const lineHtml = lines.map(line => {
      // ictusHtml values are trusted, internally-authored markup (e.g. <b>
      // ictus spans) and must render as-is; a plain `line` is guaranteed
      // tag-free, so its tokens are safe (and, per stray-character defense,
      // required) to HTML-escape before display.
      const trusted = showIctus && ictusHtml[line];
      const source = trusted || line;
      const parts = splitTokens(source).map(tok => {
        const bare = bareText(tok);
        const key = normKey(bare);
        const display = trusted ? tok : escapeHtml(tok);
        if (!clickableSet.has(key)) return display;
        const activeCls = bare === selected ? ' active' : '';
        const extraCls = classSets.filter(([, set]) => set.has(key))
          .map(([cls]) => ' ' + cls).join('');
        return `<span class="gk-word${extraCls}${activeCls}" role="button" tabindex="0" data-w="${escapeHtml(bare)}">${display}</span>`;
      });
      return parts.join(' ');
    });

    // wrap: one block per line (hanging indent); otherwise one nowrap run separated by <br>.
    container.innerHTML = wrap
      ? lineHtml.map(l => '<div class="eee-line">' + (l || '&nbsp;') + '</div>').join('')
      : lineHtml.join('<br>');

    // translation_html comes escaped from Python; a word with a note is a .gk-note span (data-i line, data-k number of its star in the text).
    const trHtml = model.get('translation_html') || '';
    if (trHtml) {
      trHost.innerHTML = trHtml;
      const sn = model.get('selected_note') || {};
      if (sn.word !== undefined) {
        const sp = trHost.querySelector('.gk-note[data-i="' + sn.line + '"][data-k="' + sn.k + '"]');
        if (sp) sp.classList.add('active');
      }
      if (container.parentNode !== grid) grid.insertBefore(container, trHost);
      if (el.firstChild !== root) el.replaceChildren(root);
    } else {
      trHost.innerHTML = '';
      if (el.firstChild !== container) el.replaceChildren(container);
    }
  }

  function activate(span) {
    model.set('selected_word', span.dataset.w);
    model.set('selected_note', {});
    model.set('click_seq', (model.get('click_seq') || 0) + 1);
    model.save_changes();
    draw();
  }

  // A tap on a word with a note selects its note and clears the Greek word: the panel shows one thing at a time.
  function activateNote(span) {
    const i = span.dataset.i, k = Number(span.dataset.k);
    const note = ((model.get('notes') || {})[i] || [])[k];
    if (!note) return;
    model.set('selected_note', { line: Number(i), k: k, word: note[0], meaning: note[1] });
    model.set('selected_word', '');
    model.set('click_seq', (model.get('click_seq') || 0) + 1);
    model.save_changes();
    draw();
  }

  container.addEventListener('click', e => {
    const span = e.target.closest('.gk-word');
    if (span) activate(span);
  });
  container.addEventListener('keydown', e => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const span = e.target.closest('.gk-word');
    if (!span) return;
    e.preventDefault();
    activate(span);
  });
  trHost.addEventListener('click', e => {
    const span = e.target.closest('.gk-note');
    if (span) activateNote(span);
  });
  trHost.addEventListener('keydown', e => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const span = e.target.closest('.gk-note');
    if (!span) return;
    e.preventDefault();
    activateNote(span);
  });

  // Python swapping lines/clickable/word_classes/show_ictus/ictus_html must
  // redraw so the new content (and the persisted .active highlight) render.
  // selected_word, selected_note and click_seq: a click writes them here and
  // redraws itself; Python sets them only before the first draw (`keep=`), so
  // no listener — it would draw every click twice.
  model.on('change:lines', draw);
  model.on('change:clickable', draw);
  model.on('change:word_classes', draw);
  model.on('change:show_ictus', draw);
  model.on('change:ictus_html', draw);
  model.on('change:wrap', draw);
  model.on('change:translation_html', draw);
  model.on('change:notes', draw);

  draw();
}
export default { render };
"""


_ITEXT_CLASS_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
_ITEXT_RESERVED_CLASSES = frozenset({"gk-word", "active"})


if _ANYWIDGET_OK:
    class _InteractiveTextWidget(_anywidget.AnyWidget):
        _css = _ITEXT_CSS
        _esm = _ITEXT_ESM
        lines = _traitlets.List(_traitlets.Unicode()).tag(sync=True)
        clickable = _traitlets.List(_traitlets.Unicode()).tag(sync=True)
        word_classes = _traitlets.Dict(value_trait=_traitlets.List(_traitlets.Unicode())).tag(sync=True)
        ictus_html = _traitlets.Dict().tag(sync=True)
        show_ictus = _traitlets.Bool(True).tag(sync=True)
        wrap = _traitlets.Bool(False).tag(sync=True)
        translation_html = _traitlets.Unicode("").tag(sync=True)
        notes = _traitlets.Dict().tag(sync=True)
        selected_note = _traitlets.Dict().tag(sync=True)
        selected_word = _traitlets.Unicode("").tag(sync=True)
        click_seq = _traitlets.Int(0).tag(sync=True)


def _esc(text) -> str:
    return _html.escape(str(text), quote=False)


def _note_star_chunks(line: str):
    """Split a translation line at its margin-note stars: ``(text, k)`` pairs, ``k`` None for plain text, else the 0-based number of the star that ends the word ``text``."""
    pos, k = 0, 0
    for m in re.finditer(r"([^\s*]+)\*", line):
        yield line[pos:m.start()], None
        yield m.group(1), k
        k += 1
        pos = m.end()
    yield line[pos:], None


def _translation_card_html(lines, notes) -> str:
    """Escaped HTML of the translation card: no star is drawn; the word before the k-th star of line i is a button if line i has a k-th note."""
    rows = []
    for i, line in enumerate(lines):
        line_notes = notes.get(i) or []
        out = []
        for text, k in _note_star_chunks(str(line)):
            word = _esc(_without_note_stars(text))
            if k is not None and k < len(line_notes):
                out.append(f'<span class="gk-note" role="button" tabindex="0" data-i="{i}" data-k="{k}">{word}</span>')
            else:
                out.append(word)
        rows.append(f'<div class="eee-tr-line">{"".join(out)}</div>')
    return f'<div class="eee-tr">{"".join(rows)}</div>'


def interactive_text(mo, *, lines, clickable, homer_words=None, word_classes=None, css=None, ictus_html=None, show_ictus=True, wrap=False,
                     translation=None, notes=None, two_columns_from_px: int = 600, keep: "dict | None" = None) -> Any:
    """Render poem `lines` with vocabulary words as permanent clickable spans.

    Returns the real ``mo.ui.anywidget`` — a panel cell must reference
    ``.widget.selected_word`` (bumped alongside ``.widget.click_seq`` on every
    click, including repeat-clicks on the same word) to re-run when a word is
    clicked. Requires ``anywidget``.

    ``clickable``: an iterable of normalized surface forms (as produced by
    :func:`grc_coverage_words`, e.g. with ``mode="none"`` for "all words", or
    directly via :func:`norm_grc_surface`) — a rendered token is clickable
    when its own normalized form (mirroring :func:`norm_grc_surface`) is a
    member.

    ``homer_words``: optional iterable of normalized surface forms (e.g.
    :func:`grc_coverage_words` with ``mode="homer"``) — a clickable token
    whose normalized form is a member gets an extra ``.homer`` CSS class
    (background highlight), signaling the word-form table for this exact
    attested form is confirmed by the Homeric corpus lexicon specifically,
    not just reachable via some lexicon in the combined engine.

    ``word_classes``: optional ``{css_class: iterable_of_normalized_forms}`` —
    generalizes ``homer_words`` to any number of highlight sets. A clickable
    token whose normalized form is in a set gets that CSS class on its
    ``.gk-word`` span (a token in several sets gets all of them). Class names
    must match ``[A-Za-z_][A-Za-z0-9_-]*`` and not be ``gk-word`` or
    ``active`` (checked for every key, even one whose set is empty). The
    widget ships CSS only for ``.homer``; give the rules for any other class
    in ``css``. ``homer_words`` stays as shorthand for
    ``word_classes={"homer": ...}`` (an explicit ``word_classes["homer"]``
    wins).

    ``css``: optional extra stylesheet text, placed after the widget's own
    highlight rules (so it can override ``.homer``) but before its
    selected-word rule (so a clicked word still stands out). A ``<style>``
    emitted by another cell cannot reach the widget (marimo mounts anywidgets
    in a shadow root), so the rules for ``word_classes`` sets go here, e.g.
    ``css=".eee-itext .gk-word.lxx{background:#e3f0e3;color:#1d1d1b}"`` (a pale
    ``background:`` needs a ``color:`` too: the page's text is light in a dark theme).

    ``ictus_html``: optional ``{raw_line: html_with_markup}`` map; shown per
    line when ``show_ictus`` is true, else the plain line text.

    ``wrap``: when true, every line is its own block that wraps inside its
    box and indents the continuation lines (a hanging indent), so the poem
    fits a narrow screen. The default (false) keeps each line on one row
    (``white-space: nowrap``), as in a wide two-column layout; the widget
    then cannot shrink below its longest line.

    ``translation``: optional list of the translator's lines for the whole
    stanza; their number need not equal the number of Greek lines (a free verse
    translation, a prose translation). The widget then draws the Greek text and
    the translation as one block: beside each other when the box that holds the
    widget is at least ``two_columns_from_px`` wide (a container query: what
    counts is the width the notebook gives the widget, not the window), the
    translation under the Greek when it is narrower. ``None`` (the default)
    draws the Greek text alone. Use it with ``wrap=True``.

    ``notes``: the translator's margin notes, ``{line_index: [(word, meaning), ...]}``
    (needs ``translation``). The star of a translation line is not drawn; when the
    line has a note for it, the word before the star is a link (in a link's colour,
    with a dotted underline) that is clickable like a Greek word. A tap on it sets ``.widget.selected_note`` to
    ``{"line": i, "k": k, "word": ..., "meaning": ...}`` and clears
    ``selected_word`` (a tap on a Greek word clears ``selected_note``), and
    bumps ``click_seq``. The k-th star of a line belongs to the k-th note of
    that line. All translation text is HTML-escaped.

    ``keep``: a plain dict of the notebook (made in a cell that reads no
    language) that keeps the reader's click when the widget is built again
    for the same poem, e.g. after a change of the interface language, of the
    translator or of a switch. With the same ``lines`` the new widget starts
    with the clicked word (when it is still clickable) and the same
    ``click_seq``; the clicked margin note stays only with the same
    translation and notes. Other lines (a new stanza) start with nothing
    selected. Each widget with ``keep`` needs a dict of its own, also two
    widgets made by one function. Opt-in, default unchanged.
    """
    if not _ANYWIDGET_OK:
        raise ImportError("anywidget is required for interactive_text")
    for name in word_classes or ():
        if name in _ITEXT_RESERVED_CLASSES or not _ITEXT_CLASS_RE.fullmatch(name):
            raise ValueError(f"invalid word_classes key {name!r}")
    w = _InteractiveTextWidget()
    extra = _ITEXT_CSS_TR.replace("__PX__", str(int(two_columns_from_px))) if translation is not None else ""
    if css:
        extra += css + "\n"
    if extra:
        w._css = _ITEXT_CSS_BASE + extra + _ITEXT_CSS_ACTIVE
    w.lines = list(lines)
    w.clickable = list(clickable)
    w.word_classes = {name: list(forms) for name, forms in {"homer": homer_words, **(word_classes or {})}.items() if forms}
    w.ictus_html = dict(ictus_html) if ictus_html else {}
    w.show_ictus = bool(show_ictus)
    w.wrap = bool(wrap)
    if translation is not None:
        by_line = {int(i): [(str(word), str(meaning)) for word, meaning in lst] for i, lst in (notes or {}).items()}
        w.translation_html = _translation_card_html(list(translation), by_line)
        w.notes = {str(i): [[word, meaning] for word, meaning in lst] for i, lst in by_line.items()}
    if keep is not None:
        old = keep.get("widget")
        if old is not None and old.lines == w.lines:
            w.click_seq = old.click_seq  # the word sheet tells a new click by its count: a closed sheet stays closed
            if norm_grc_surface(old.selected_word) in w.clickable:
                w.selected_word = old.selected_word
            if (old.translation_html, old.notes) == (w.translation_html, w.notes):
                w.selected_note = old.selected_note
        keep["widget"] = w
    return mo.ui.anywidget(w)


# The last rule: on a static or WASM page marimo draws its "made with marimo" badge above every cell output, so the open sheet hides it.
_GLOSS_SHEET_CSS = """\
<style>
.eee-sheet{margin-top:1em}
.eee-sheet-table{margin-top:1.5em}
.eee-note-word{font-size:1.15em}
.eee-note-src{opacity:.7;font-size:.85em;margin-top:.3em}
.eee-sheet-x{position:absolute;opacity:0;width:1px;height:1px}
.eee-sheet-close{display:none}
@media (max-width: __PX__px){
.eee-sheet.on{position:fixed;left:0;right:0;bottom:0;z-index:40;box-sizing:border-box;max-height:55vh;overflow-y:auto;margin:0;padding:14px 16px 16px;background:var(--background,#fff);border-top:1px solid rgba(127,127,127,.4);border-radius:16px 16px 0 0;box-shadow:0 -10px 30px rgba(0,0,0,.14)}
.eee-sheet.on .eee-sheet-close{display:flex;position:absolute;top:2px;right:4px;width:44px;height:44px;align-items:center;justify-content:center;font-size:26px;line-height:1;cursor:pointer}
.eee-sheet.on .eee-sheet-x:focus-visible + .eee-sheet-close{outline:2px solid #003d82}
.eee-sheet.on:has(.eee-sheet-x:checked){display:none}
body:has(.eee-sheet.on .eee-sheet-x:not(:checked)) [data-testid="watermark"]{display:none}
}
</style>"""


# ════════════════════════════════════════════════════ greek configs ══


@dataclass(frozen=True)
class GreekConfig:
    """Language-period config for GreekUtils quiz widgets.

    Pass ``config=ANCIENT_GREEK`` to ``GreekUtils(backend, mo, pd, config=...)``
    to switch between Modern and Ancient Greek exercise conventions.

    Frozen so a course can never accidentally mutate the shared
    ``MODERN_GREEK``/``ANCIENT_GREEK`` singletons in place (which would
    silently change every other course reusing them, e.g. kavafis_ithaki
    alongside ellinika_b) -- customize via ``dataclasses.replace(MODERN_GREEK,
    nav_icons=True, ...)`` to get a new, independent instance instead.
    """
    language: str                       # EEE language code ("el", "grc")
    articles: "dict | None"             # definite articles by gender/num/case
    indef_articles: "dict | None"       # indefinite articles; None = not used
    noun_cells: "list[tuple[str,str]]"  # (num, case) slots per noun exercise
    tense_feats: dict                   # tense_key → UD feature dict
    tense_labels: dict                  # tense_key → {"greek": ..., "label": {"en"/"ru"/"el": ...}}
    path_map: dict                      # tense_key → paradigm() key (backend fallback)
    verb_prefix: dict                   # tense_key → particle string (e.g. "θα")
    defective_fallback: dict            # tense_key → tense_key to substitute when a verb has no forms at all for the first (e.g. aspectually defective verbs like είμαι lack "future" entirely; "future_continuous" is the genuine, textbook-correct substitute)
    verb_slots: "list[tuple[str,str]]"  # (num, person) slots per verb exercise
    verb_labels: "list[str]"            # display label per verb slot
    adj_cases: "list[str]"              # cases for full adjective paradigm
    compare_diacritics: bool            # default diacritics flag for _ci
    polytonic: bool                     # show breathing/subscript/diaeresis marks in make_paradigm_form's bar, not just the acute accent
    nav_icons: bool = False             # course-wide default for the ◀/▶/↺ nav_icons param on the quiz/drill widget+form functions
    show_prev_when_done: bool = False   # course-wide default for the same-named param -- lets Prev review the done screen instead of only restarting


# ─────────────────────────────────────────────────── article tables ──

_ARTS = {
    'masc': {'sg': {'nom': {'ο'}, 'acc': {'τον'}, 'gen': {'του'}},
             'pl': {'nom': {'οι'}, 'acc': {'τους'}, 'gen': {'των'}}},
    'fem':  {'sg': {'nom': {'η'}, 'acc': {'την', 'τη'}, 'gen': {'της'}},
             'pl': {'nom': {'οι'}, 'acc': {'τις'}, 'gen': {'των'}}},
    'neut': {'sg': {'nom': {'το'}, 'acc': {'το'}, 'gen': {'του'}},
             'pl': {'nom': {'τα'}, 'acc': {'τα'}, 'gen': {'των'}}},
}

_IARTS = {
    'masc': {'sg': {'nom': {'ένας'}, 'acc': {'ένα', 'έναν'}, 'gen': {'ενός'}}},
    'fem':  {'sg': {'nom': {'μια', 'μία'}, 'acc': {'μια', 'μία'}, 'gen': {'μιας', 'μίας'}}},
    'neut': {'sg': {'nom': {'ένα'}, 'acc': {'ένα'}, 'gen': {'ενός'}}},
}

_AG_ARTS = {
    'masc': {
        'sg': {'nom': {'ὁ'},  'acc': {'τόν', 'τὸν'}, 'gen': {'τοῦ'}, 'dat': {'τῷ'}},
        'pl': {'nom': {'οἱ'}, 'acc': {'τούς', 'τοὺς'}, 'gen': {'τῶν'}, 'dat': {'τοῖς'}},
    },
    'fem': {
        'sg': {'nom': {'ἡ'},  'acc': {'τήν', 'τὴν'}, 'gen': {'τῆς'}, 'dat': {'τῇ'}},
        'pl': {'nom': {'αἱ'}, 'acc': {'τάς', 'τὰς'}, 'gen': {'τῶν'}, 'dat': {'ταῖς'}},
    },
    'neut': {
        'sg': {'nom': {'τό'}, 'acc': {'τό'}, 'gen': {'τοῦ'}, 'dat': {'τῷ'}},
        'pl': {'nom': {'τά'}, 'acc': {'τά'}, 'gen': {'τῶν'}, 'dat': {'τοῖς'}},
    },
}

# ─────────────────────────────── UD feature tables (language-agnostic) ──

_CASE   = {'nom': 'Nom', 'acc': 'Acc', 'gen': 'Gen', 'dat': 'Dat', 'voc': 'Voc'}
_NUM    = {'sg': 'Sing', 'pl': 'Plur', 'du': 'Dual'}
_GENDER = {'masc': 'Masc', 'fem': 'Fem', 'neut': 'Neut'}
_PERSON = {'pri': '1', 'sec': '2', 'ter': '3'}
# A hyphen between Greek letters shows the parts of a word (κατα-δύνω); an engine may not know the word with it.
_INNER_HYPHEN = re.compile("(?<=[\u0300-\u036f\u0370-\u03ff\u1f00-\u1fff])[-\u2010\u2011](?=[\u0370-\u03ff\u1f00-\u1fff])")


def _without_hyphen(word: str) -> str:
    return _INNER_HYPHEN.sub("", word)


def _retry_without_hyphen(call, word: str, *args, **kwargs):
    """``call(word, ...)``; when that gives nothing and the word holds a hyphen, ``call`` the word without it."""
    plain = _without_hyphen(word)
    if plain == word:
        return call(word, *args, **kwargs)
    try:
        result = call(word, *args, **kwargs)
    except Exception:
        result = None
    return result or call(plain, *args, **kwargs)


def _prefer_real_forms(forms: set) -> set:
    """Drop ``""`` ("no data") beside a real form; a lone ``{""}`` stays, as ``_gendered_slot_ok`` expects."""
    return {f for f in forms if f} or forms

# ──────────────────────────── quiz display labels (noun/adjective UI) ──
# All four are DERIVED from _grammar_fmt.py's _FMT_CASE/_FMT_NUM/_FMT_GENDER
# (re-keyed/re-cased to match this dict's own key format) rather than
# re-authored, so they can't silently drift out of sync with the canonical
# translations there. This makes _QUIZ_ADJ_GENDER's fallback text terser
# than its pre-1.9.1 hand-authored values ("m."/"ж."/"θηλ." instead of
# "Masc"/"Муж"/"Θηλ") -- accepted deliberately: it's the by_feats template
# lookup's fallback, rarely hit in practice, and a second independently
# authored gender-translation table was judged not worth keeping just to
# preserve a fuller word there.

_QUIZ_CASE_LABEL = {lang: {k.lower(): v for k, v in d.items()} for lang, d in _FMT_CASE.items()}
_QUIZ_NUM_LABEL = {lang: {'sg': d['Sing'].capitalize(), 'pl': d['Plur'].capitalize(),
                           'du': d['Dual'].capitalize()} for lang, d in _FMT_NUM.items()}
_QUIZ_ADJ_NUM = {lang: {'sg': d['Sing'].rstrip('.').capitalize(), 'pl': d['Plur'].rstrip('.').capitalize()}
                  for lang, d in _FMT_NUM.items()}
_QUIZ_ADJ_GENDER = {lang: {k.lower(): v for k, v in d.items()} for lang, d in _FMT_GENDER.items()}

# ────────────────────────────────────────────── tense / verb tables ──


_MG_TENSE_FEATS = {
    'present':               {'Tense': 'Pres', 'Mood': 'Ind'},
    'past_continuous':       {'Tense': 'Past', 'Aspect': 'Imp',  'Mood': 'Ind'},  # Παρατατικός -- "past continuous" is ellinika_b's own name for this tense, not "imperfect"
    'aorist':                {'Tense': 'Past', 'Aspect': 'Perf', 'Mood': 'Ind'},
    'future':                {'Tense': 'Fut',  'Aspect': 'Perf', 'Mood': 'Ind'},
    'future_continuous':     {'Tense': 'Fut',  'Aspect': 'Imp',  'Mood': 'Ind'},
    'subjunctive_simple':    {'Mood': 'Sub', 'Aspect': 'Perf'},  # να + aorist-subjunctive stem
    # {Mood: Sub, Aspect: Imp} isn't supported by the engine (raises, "not in
    # the v1 spec") -- continuous subjunctive reuses present-tense forms with
    # a να prefix instead, the same pattern future_continuous already uses
    # (θα + present-tense forms) rather than a distinct conjugation.
    'subjunctive_continuous': {'Tense': 'Pres', 'Mood': 'Ind'},
    # Modern Greek has no synthetic conditional conjugation -- these reuse
    # the same forms as subjunctive_simple/present respectively, introduced
    # by αν instead of να (confirmed against the old engine's own notes:
    # "conditional_simple ... uses aorist forms", "conditional_continuous
    # ... uses present forms").
    'conditional_simple':     {'Mood': 'Sub', 'Aspect': 'Perf'},
    'conditional_continuous': {'Tense': 'Pres', 'Mood': 'Ind'},
}
_MG_PATH_MAP = {
    'present':                'present',
    'past_continuous':         'paratatikos',
    'subjunctive_simple':      'conjunctive',
    'subjunctive_continuous':  'present',
    'conditional_simple':      'conjunctive',
    'conditional_continuous':  'present',
    'aorist':            'aorist',
    'future':            'conjunctive',
    'future_continuous': 'present',
}
# Verbs with no perfective/aorist stem at all (είμαι, ξέρω, ανήκω, ...) have
# no distinct "simple" tense -- θα/να/αν + the continuous (present-based)
# forms is the standard, textbook-correct substitute, not a special case
# specific to any one verb. Their past is the past continuous (είχα, ήξερα),
# so it stands in for the missing aorist too.
_MG_DEFECTIVE_FALLBACK = {
    'aorist':            'past_continuous',
    'future':            'future_continuous',
    'subjunctive_simple': 'subjunctive_continuous',
    'conditional_simple': 'conditional_continuous',
}
_AG_TENSE_FEATS = {
    'present':   {'VerbForm': 'Fin', 'Tense': 'Pres', 'Mood': 'Ind'},
    'imperfect': {'VerbForm': 'Fin', 'Tense': 'Imp',  'Mood': 'Ind'},
    'aorist':    {'VerbForm': 'Fin', 'Tense': 'Aor',  'Mood': 'Ind'},
    'perfect':   {'VerbForm': 'Fin', 'Tense': 'Perf', 'Mood': 'Ind'},
    'future':    {'VerbForm': 'Fin', 'Tense': 'Fut',  'Mood': 'Ind'},
}

_VERB_SLOTS = [('sg', 'pri'), ('sg', 'sec'), ('sg', 'ter'),
               ('pl', 'pri'), ('pl', 'sec'), ('pl', 'ter')]

# ───────────────────────────────────────────────── config instances ──

MODERN_GREEK = GreekConfig(
    language='el',
    articles=_ARTS,
    indef_articles=_IARTS,
    noun_cells=[
        ('sg', 'nom'), ('sg', 'acc'), ('sg', 'gen'),
        ('pl', 'nom'), ('pl', 'acc'), ('pl', 'gen'),
    ],
    tense_feats=_MG_TENSE_FEATS,
    tense_labels=_load_tense_labels('modern_greek'),
    path_map=_MG_PATH_MAP,
    defective_fallback=_MG_DEFECTIVE_FALLBACK,
    verb_prefix={'future': 'θα', 'future_continuous': 'θα',
                 'subjunctive_simple': 'να', 'subjunctive_continuous': 'να',
                 'conditional_simple': 'αν', 'conditional_continuous': 'αν'},
    verb_slots=_VERB_SLOTS,
    verb_labels=['εγώ', 'εσύ', 'αυτός,-ή,-ό', 'εμείς', 'εσείς', 'αυτοί,-ές,-ά'],
    adj_cases=['nom', 'acc', 'gen'],
    compare_diacritics=True,
    polytonic=False,
)

ANCIENT_GREEK = GreekConfig(
    language='grc',
    articles=_AG_ARTS,
    indef_articles=None,
    noun_cells=[
        ('sg', 'nom'), ('sg', 'acc'), ('sg', 'gen'), ('sg', 'dat'),
        ('pl', 'nom'), ('pl', 'acc'), ('pl', 'gen'), ('pl', 'dat'),
    ],
    tense_feats=_AG_TENSE_FEATS,
    tense_labels=_load_tense_labels('ancient_greek'),
    path_map={},
    defective_fallback={},
    verb_prefix={},
    verb_slots=_VERB_SLOTS,
    verb_labels=['1 sg', '2 sg', '3 sg', '1 pl', '2 pl', '3 pl'],
    adj_cases=['nom', 'acc', 'gen', 'dat'],
    compare_diacritics=True,
    polytonic=True,
)


# Two DIFFERENT, independent sets used by the Odyssey lesson notebooks --
# easy to conflate (a past session's stale-kernel save silently reverted one
# while editing the other). LEXICON_TAG_POS controls which words get a
# lexicon-coverage badge computed at all; TRANSLATION_PRESENCE_CONTENT_POS
# controls which words are eligible for the translation-presence exercise.
# Changing one never implies changing the other.

# POS values eligible for a "which lexicon confirms this exact attested
# form" coverage badge (see the per-notebook `_lexicon_tag` helper).
LEXICON_TAG_POS = {"noun", "verb", "adj", "pronoun"}

# Short POS code -> the string form/paradigm-lookup functions expect,
# for the POS values in LEXICON_TAG_POS that don't already match
# (only "adj" needs remapping; the others are already spelled correctly).
LEXICON_TAG_POS_ALIASES = {"adj": "adjective"}

# POS values treated as "content words" for the translation-presence
# exercise -- function words (particles, conjunctions, prepositions,
# pronouns) are excluded by design: "is this function word reflected"
# isn't a meaningful question for a literary translation.
TRANSLATION_PRESENCE_CONTENT_POS = {"noun", "verb", "adj", "adv", "name"}


class GreekUtils:
    """Marimo notebook helper for Greek noun/verb/adjective quiz cells."""

    def __init__(self, backend: Any = None, mo_module: Any = None, pd_module: Any = None,
                 eee_module: Any = None,
                 config: GreekConfig = MODERN_GREEK) -> None:
        self._mg = backend
        self._mo = mo_module
        self._pd = pd_module
        self._eee = eee_module
        self._cfg = config
        self._paradigm_cache: dict = {}
        self._eee_forms_cache: dict = {}

    @property
    def TENSE_LABELS(self) -> dict:
        return self._cfg.tense_labels

    def tense_dropdown_options(self, lang: str = "en") -> dict:
        """Localized ``{"Continuous Future (Συνεχής Μέλλοντας)": "future_continuous", ...}``
        options dict for a verb-tense-selector dropdown, keyed by ``tense_labels``'
        insertion order (present/imperfect/aorist/future/... as configured).
        Falls back to English if ``lang`` has no entry for a given tense. Drops the
        parenthetical Greek reference when it's already the label (``lang="el"``) --
        "Ενεστώτας (Ενεστώτας)" would just be a redundant echo of itself.
        """
        out = {}
        for key, info in self._cfg.tense_labels.items():
            labels = info['label']
            label = labels[lang] if lang in labels else labels['en']
            display = label if label == info['greek'] else f"{label} ({info['greek']})"
            out[display] = key
        return out

    def ui_label(self, key: str, lang: str | None = None) -> str:
        """Translated paradigm-drill widget-chrome string (heading, button
        label, empty-state text) for ``key``, backed by
        ``data/labels/ui-{lang}.tsv``. Falls back to English if ``lang`` has
        no entry, then to the bare ``key`` if the key itself is unknown --
        same fallback shape as the notebook-local ``t_ui()`` helper this
        replaces. Not Config-scoped (unlike :meth:`tense_dropdown_options`)
        since this text belongs to the shared widget, not one course's
        grammar -- assign ``t_ui = gu2.ui_label`` in a notebook to keep every
        existing ``t_ui("key", lang)`` call site unchanged.
        """
        return _ui_label(key, lang)

    # ------------------------------------------------------------------ utils

    def _paradigm(self, word: str, pos: str) -> dict:
        """Backend paradigm lookup, memoized per (word, pos) for this instance.

        Callers (_noun_forms/_verb_forms/_adj_forms/...) invoke this once per
        grammatical cell being checked/rendered — the same (word, pos) recurs
        many times per word (e.g. once per case/number/gender combination).
        """
        key = (word, pos)
        if key not in self._paradigm_cache:
            try:
                self._paradigm_cache[key] = _retry_without_hyphen(self._mg.paradigm, word, pos)
            except Exception:
                self._paradigm_cache[key] = {}
        return self._paradigm_cache[key]

    def _ci(self, value: str, forms) -> bool:
        if not forms:
            return False
        # expand "form(x)" optional-suffix notation (e.g. λύουσι(ν) → λύουσι + λύουσιν)
        expanded: set = set()
        for f in forms:
            expanded.add(f)
            i = f.find('(')
            if i != -1 and f.endswith(')'):
                base, opt = f[:i], f[i+1:-1]
                expanded.add(base)
                expanded.add(base + opt)
        expanded |= {_without_hyphen(f) for f in expanded}  # κατα-δύνω is also right without its hyphen
        return any(
            greek_compare(typed, f, case_sensitive=False,
                          diacritics=self._cfg.compare_diacritics)
            for typed in {value, _without_hyphen(value)}
            for f in expanded
        )

    # -------------------------------------------------------- slot-based helpers

    def _eee_forms(self, word: str, pos: str, features: dict) -> set | None:
        """Inflect via eee.inflect_slot(); None when no eee module was provided.

        Memoized per (word, pos, features) for this instance — the per-slot
        checkers (check_verb_slot/check_noun_slot, called once per Enter
        press) and the full-form checkers (check_verb_test/check_noun_test,
        called on submit) resolve the same slots for the same word, so
        without this cache a submit re-queries the backend for every slot
        already resolved via Enter.
        """
        if self._eee is None:
            return None
        key = (word, pos, tuple(sorted(features.items())))
        if key not in self._eee_forms_cache:
            slot = SlotTemplate(tag_type="ud", label="", features=features)
            try:
                forms = _retry_without_hyphen(self._eee.inflect_slot, word, slot, pos, language=self._cfg.language)
                self._eee_forms_cache[key] = _prefer_real_forms(forms)
            except Exception:
                self._eee_forms_cache[key] = set()
        return self._eee_forms_cache[key]

    def _noun_forms(self, word: str, num: str, case: str) -> set:
        forms = self._eee_forms(word, "noun", {"Case": _CASE[case], "Number": _NUM[num]})
        if forms is not None:
            return forms
        p = self._paradigm(word, 'noun')
        result: set = set()
        for g in ('masc', 'fem', 'neut'):
            result |= p.get(g, {}).get(num, {}).get(case, set())
        return _prefer_real_forms(result)

    def _noun_pt_gender(self, na: "str | None") -> "str | None":
        """Gender of a pluralia-tantum noun's own plural article *na*
        (e.g. "τα" -> "neut"), or ``None`` if *na* isn't a configured
        plural article at all. Unlike :meth:`_noun_gender_from_article`
        (which matches SINGULAR article tables, for a normal noun's own
        lemma-with-article), this matches PLURAL tables -- pluralia-tantum
        entries are stored as ``ARTICLE PLURAL-FORM``, never singular.
        """
        if na is None:
            return None
        for g, g_arts in (self._cfg.articles or {}).items():
            if na in g_arts.get('pl', {}).get('nom', set()):
                return g
        return None

    def _noun_pt_candidate_lemma(self, nw: str) -> "str | None":
        """A candidate true singular lemma for a neuter pluralia-tantum
        noun's own plural surface form, by stripping its final vowel --
        the -ι/-ια and -ί/-ιά declension classes both singularize this
        way (e.g. "σκουπίδια" -> "σκουπίδι", "γυαλιά" -> "γυαλί"). This is
        a GUESS, never trusted on its own -- see
        :meth:`_noun_pt_genitive_plural`, the only caller, which requires
        it to round-trip before using it for anything.
        """
        if len(nw) > 1 and nw[-1] in ('α', 'ά'):
            return nw[:-1]
        return None

    def _noun_pt_genitive_plural(self, nw: str) -> set:
        """Genitive plural for a neuter pluralia-tantum noun, recovered
        via its candidate singular lemma (:meth:`_noun_pt_candidate_lemma`)
        -- but ONLY trusted once validated: re-inflecting the candidate
        for (pl, nom) must reproduce nw exactly, confirmed against the
        real backend for every neuter pluralia-tantum word actually in
        use (2026-08-18) before shipping this. Masculine/feminine
        pluralia-tantum nouns never reach this path (see
        :meth:`_noun_pt_active_cases`) -- checked separately and found
        genuinely ambiguous: "κανόνες" round-trips against both "κανόνας"
        (masc) and "κανόνα" (fem-shaped) equally, but the two disagree on
        genitive plural (κανόνων vs κανονών), so a round-trip check alone
        can't tell which is real for that gender.
        Returns an empty set (never a guess) when the candidate can't be
        validated, or the backend has no genitive-plural data for it
        (the same "no data for this cell" signal any other noun gets).
        """
        candidate = self._noun_pt_candidate_lemma(nw)
        if candidate is None or nw not in self._noun_forms(candidate, 'pl', 'nom'):
            return set()
        return self._noun_forms(candidate, 'pl', 'gen')

    def _noun_pt_cell_values(self, parts: "list[str]", nw: str) -> dict:
        """Which plural cells a pluralia-tantum noun's own plural surface
        form can safely answer, and the answer for each -- single source of
        truth for both :meth:`_noun_pt_active_cases` (which cells to offer
        a student) and :meth:`_noun_correct_answer` (what to accept for
        one), so the two can never drift out of sync with each other.

        (pl, nom) always -- nw IS that answer verbatim. (pl, acc) too when
        neuter: Nom = Acc = Voc always holds for a neuter noun, a
        grammatical certainty rather than a guess -- true in both
        MODERN_GREEK's and ANCIENT_GREEK's article config (`_AG_ARTS`'s
        neuter table has the same "τά" for both nom and acc), so this isn't
        Modern-Greek-specific despite every pluralia-tantum noun tested so
        far being Modern Greek. (pl, gen) too when neuter AND a validated
        singular-lemma candidate has real genitive-plural data (see
        :meth:`_noun_pt_genitive_plural`). Masculine/feminine
        pluralia-tantum nouns (article "οι") get only (pl, nom): their
        singular can't be safely recovered from the plural alone (see
        :meth:`_noun_pt_genitive_plural`'s "κανόνες" docstring example).
        Empty when *parts[0]* isn't a configured plural article at all --
        nw is only trustworthy as a verbatim answer for a word actually
        marked plural by its own article; a regular noun's plural cells
        (queried the normal way, via the config's singular lemma) must
        fall through to :meth:`_noun_forms` instead, same as before this
        method existed.
        """
        na = parts[0].strip() if len(parts) > 1 else None
        gender = self._noun_pt_gender(na)
        if gender is None:
            return {}
        cells = {('pl', 'nom'): {nw}}
        if gender == 'neut':
            cells[('pl', 'acc')] = {nw}
            gen = self._noun_pt_genitive_plural(nw)
            if any(gen):
                cells[('pl', 'gen')] = gen
        return cells

    def _noun_pt_active_cases(self, parts: "list[str]", nw: str) -> list:
        """Which plural cells to offer a student for a pluralia-tantum
        noun -- see :meth:`_noun_pt_cell_values`."""
        return list(self._noun_pt_cell_values(parts, nw).keys())

    def _noun_correct_answer(self, parts: "list[str]", nw: str, num: str, case: str) -> set:
        """Correct-answer set for one noun-form slot.

        For a pluralia-tantum entry (the TSV stores the word as its own
        plural surface form, e.g. "τα σκουπίδια" -- the only sensible way
        to write a plural-only noun), feeding nw into the backend as if it
        needed inflecting from a lemma misclassifies its ending against an
        unrelated paradigm instead -- confirmed 2026-08-18: "σκουπίδια"'s
        "-ία" ending matched a "κυρία -> κυρίες"-style feminine pattern,
        fabricating "σκουπίδιες" as the "correct" plural and rejecting the
        actually-correct "σκουπίδια" a student typed. :meth:`_noun_pt_cell_values`
        gives the safe answer for the handful of cells a pluralia-tantum
        noun can answer about itself; this method answers whichever cell
        it's asked about regardless of what a caller's active_cases says,
        so it stays correct even if that fell out of sync. Every other
        cell (non-pluralia-tantum, or pl/acc & pl/gen for a masc/fem
        pluralia-tantum noun) falls through to the normal backend lookup.
        """
        if num == 'pl' and len(parts) > 1:
            value = self._noun_pt_cell_values(parts, nw).get((num, case))
            if value is not None:
                return value
        return self._noun_forms(nw, num, case)

    def _noun_forms_gender(self, word: str, num: str, case: str, gender: str) -> set:
        forms = self._eee_forms(word, "noun", {
            "Case": _CASE[case], "Number": _NUM[num], "Gender": _GENDER[gender]})
        if forms is not None:
            return forms
        return self._paradigm(word, 'noun').get(gender, {}).get(num, {}).get(case, set())

    def _verb_forms(self, word: str, tense: str, person: str, number: str) -> set:
        base = self._cfg.tense_feats.get(tense)
        if base is None:
            return set()
        forms = self._eee_forms(word, "verb", {
            **base, 'Voice': 'Act', 'Person': _PERSON[person], 'Number': _NUM[number]})
        if forms is None:
            p = self._paradigm(word, 'verb')
            tense_key = self._cfg.path_map.get(tense, tense)
            forms = set()
            for voice in ('active', 'passive'):
                forms = p.get(tense_key, {}).get(voice, {}).get('ind', {}).get(number, {}).get(person, set())
                if forms:
                    break
        if not forms:
            fallback_tense = self._cfg.defective_fallback.get(tense)
            if fallback_tense:
                return self._verb_forms(word, fallback_tense, person, number)
        return forms

    def _adj_forms(self, word: str, num: str, gender: str, case: str) -> set:
        forms = self._eee_forms(word, "adjective", {
            "Case": _CASE[case], "Number": _NUM[num], "Gender": _GENDER[gender]})
        if forms is not None:
            return forms
        return self._paradigm(word, 'adjective').get('adj', {}).get(num, {}).get(gender, {}).get(case, set())

    def _pronoun_forms(self, word: str, num: str, gender: str, case: str) -> set:
        """Gendered-pronoun forms only (Case x Number x Gender) -- the shape
        PRONOUN_LEMMAS_GENDERED lemmas (κανένας, ίδιος, αυτός, ...) resolve
        to. Personal (εγώ/εσύ) and indeclinable (πού/πότε) pronouns use a
        different shape entirely and are not covered by this helper or the
        pronoun test built on it -- content curation is responsible for only
        routing gendered pronouns here, same as adjective testing already
        relies on curation to route real adjectives (see _PRONOUN_ONLY_LEMMAS
        in modern-greek-inflexion-eee for the enforced half of that contract).
        """
        forms = self._eee_forms(word, "pronoun", {
            "Case": _CASE[case], "Number": _NUM[num], "Gender": _GENDER[gender]})
        if forms is not None:
            return forms
        return self._paradigm(word, 'pronoun').get(num, {}).get(gender, {}).get(case, set())

    @functools.cached_property
    def _adv_slot(self) -> "SlotTemplate | None":
        """The backend's adjective→adverb slot template, resolved once per
        instance — ``get_slot_templates()`` depends only on (language, pos),
        so per-word callers (``adverb_vocab``'s loop) needn't re-fetch it.
        """
        if self._eee is None:
            return None
        slots = self._eee.get_slot_templates(self._cfg.language, "adjective") or []
        return next((s for s in slots if s.tag_type == "ag-paradigm"), None)

    def _adv_forms(self, word: str) -> set:
        """Adverb derived from an adjective (e.g. δίκαιος → δικαίως).

        Goes through the same routing layer as every other slot
        (``get_slot_templates`` + ``inflect_slot``), not a direct backend
        ``.paradigm()`` call — the backend's adverb slot is tagged
        ``tag_type="ag-paradigm"`` (``features=None``) rather than ``"ud"``,
        but ``inflect_slot`` dispatches on that itself, so the caller-side
        shape is identical to any other slot lookup.
        """
        if self._adv_slot is None:
            return set()
        try:
            return _retry_without_hyphen(self._eee.inflect_slot, word, self._adv_slot, "adjective", language=self._cfg.language)
        except Exception:
            return set()

    def adverb_vocab(self, adjectives: list, word_key: str = "form", meaning_key: str = "meaning") -> "list[dict]":
        """Build a word_drill_form/word_quiz_form-ready vocab list of adjectives'
        derived adverbs (e.g. δίκαιος → δικαίως), via :meth:`_adv_forms`.

        Each output entry is ``{word_key: <adverb>, meaning_key: <original
        meaning>}``; adjectives with no derivable adverb are skipped. When
        ``_adv_forms`` returns more than one variant, the alphabetically
        first is used as the single accepted answer — callers needing every
        variant accepted should check via ``_adv_forms`` directly instead.
        """
        result = []
        for entry in adjectives:
            forms = self._adv_forms(entry[word_key])
            if not forms:
                continue
            result.append({word_key: sorted(forms)[0], meaning_key: entry.get(meaning_key, "")})
        return result

    def _plural_articles(self) -> set:
        """All plural article forms from config (used for pluralia tantum detection)."""
        result: set = set()
        for g_arts in (self._cfg.articles or {}).values():
            for case_forms in g_arts.get('pl', {}).values():
                result.update(case_forms)
        return result

    # --------------------------------------------------------------- data I/O

    @staticmethod
    def _clean_word_row(r) -> "dict | None":
        """Strip Word/Translation from a TSV row; return None if Word is blank."""
        word = str(r.get('Word', '')).strip()
        if not word:
            return None
        return {'Word': word, 'Translation': str(r.get('Translation', '')).strip()}

    def load_slot_drill(
        self,
        path: Any,
        field_features: "dict[str, dict | None]",
        pos: str,
        *,
        backend: "str | None" = None,
    ) -> "list[dict]":
        """Load a Word/Translation TSV and augment each row with inflected forms via UD FEATS.

        ``field_features`` maps output field name → UD feature dict, or ``None``
        to copy the word column unchanged.  Uses ``eee.inflect`` internally —
        no backend-specific slot tags (PAD.2S etc.) needed.

        Example::

            _IMP = {"VerbForm": "Fin", "Tense": "Pres", "Voice": "Act", "Mood": "Imp"}
            VERBS = gu.load_slot_drill(
                Path(__file__).parent / "verbs.tsv",
                {
                    "verb": None,
                    "sg": {**_IMP, "Person": "2", "Number": "Sing"},
                    "pl": {**_IMP, "Person": "2", "Number": "Plur"},
                },
                pos="verb",
            )
        """
        import csv

        lang = self._cfg.language
        result = []
        with open(path, encoding="utf-8") as _f:
            for r in csv.DictReader(_f, delimiter="\t"):
                row = self._clean_word_row(r)
                if row is None:
                    continue
                word = row["Word"]
                item: dict = {"meaning": row["Translation"]}
                for field, feats in field_features.items():
                    if feats is None:
                        item[field] = word
                    else:
                        forms = _retry_without_hyphen(self._eee.inflect, word, feats, pos, language=lang, backend=backend)
                        item[field] = min((f for f in forms if f), default="")
                result.append(item)
        return result

    def load_data(self, file_upload, _default=None):
        if file_upload.value:
            return self._pd.read_csv(
                io.BytesIO(file_upload.value[0].contents), sep='\t'
            )
        return None

    def vocab_table(self, df, *, select_state=None, initial_selection=None):
        """Build a full-page (``page_size=len(df)``, no pagination) multi-select
        vocab table, or ``None`` if *df* is ``None``.

        ``select_state``: an optional 0-arg getter (e.g. a state getter from
        :meth:`make_paradigm_drill_state` or a hand-rolled ``mo.state()``
        pair) returning the persisted selection, or ``None`` if nothing
        persisted yet — in which case every row starts selected. Computes
        ``len(df)`` once and reuses it for both ``page_size`` and the
        select-all fallback, rather than each call site doing its own
        ``list(range(len(df)))``.

        ``initial_selection``: a plain pass-through for callers that don't
        need persistence (e.g. leave both unset for nothing pre-selected).
        Mutually exclusive with ``select_state``.

        Wraps every column's text (``wrapped_columns=list(df.columns)``,
        not a hardcoded ``["Word", "Translation"]`` — ``mo.ui.table`` raises
        if a named column doesn't exist, and this stays correct regardless
        of the DataFrame's actual schema) rather than letting a long entry
        get cut off mid-word — harmless for the short single-word vocab
        this was originally built for (nothing to wrap), but load-bearing
        once a course's vocab is a full phrase (e.g. a "Useful Phrases"
        quiz) rather than one word.
        """
        if df is None:
            return None
        n = len(df)
        if select_state is not None:
            sel = select_state()
            initial_selection = sel if sel is not None else list(range(n))
        return self._mo.ui.table(df, selection="multi", page_size=n, initial_selection=initial_selection,
                                  wrapped_columns=list(df.columns))

    def get_words(self, table) -> list[dict]:
        if table is None:
            return []
        val = table.value
        if val is None:
            return []
        if isinstance(val, self._pd.DataFrame):
            if val.empty:
                return []
            rows = (self._clean_word_row(r) for _, r in val.iterrows())
            return [r for r in rows if r is not None]
        if not val:
            return []
        rows = (self._clean_word_row(r) for r in val)
        return [r for r in rows if r is not None]

    def make_snapshot(self, form, **kwargs):
        snap = SimpleNamespace(value=list(form.value) if form is not None else [])
        for attr in ('test_word', 'verb_word', 'adj_word', 'adj_mode',
                     'is_pluralia_tantum', 'active_cases', 'active_slots'):
            if hasattr(form, attr):
                setattr(snap, attr, getattr(form, attr))
        for k, v in kwargs.items():
            setattr(snap, k, v)
        return snap

    def resolve_word_grammar(self, words, backend, lang="ru"):
        """Augment word dicts with ``grammar_label`` from backend paradigm reverse-lookup.

        For each word with pos ``noun``/``verb``/``adjective``/``pronoun``, finds the
        paradigm slot whose forms contain the word's ``form`` field and formats its UD
        features as a human-readable label.  Words the backend cannot handle get
        ``grammar_label = ""``. All other pos values (particle, adv, prep, conj,
        proper …) are passed through unchanged with ``grammar_label = ""``.

        For ``pos="pronoun"``, slots are additionally filtered by the word's own
        lemma against :data:`_PRON_TYPE` before the tag-matching loop runs --
        pronoun-tags.tsv legitimately has multiple slots sharing the same tag
        across pronoun families (PronType is a per-lemma-family fact layered onto
        an otherwise POS-level tag table), and a naive first-tag-match would
        always resolve to whichever family's row happens to sort first,
        regardless of the word's actual lemma. Lemmas absent from
        :data:`_PRON_TYPE` (i.e. not one of the 10 known pronoun lemmas) fall
        back to the unfiltered slot list, matching the pre-fix behavior rather
        than silently producing no label at all.

        ``lemma`` falls back to ``form`` when absent (flat vocab from
        :meth:`load_vocab_tsv`) — see the "form vs. lemma" note in
        ``docs/api-patterns.md``.
        """
        _slots_by_pos: dict = {}
        result = []
        for w in words:
            w = dict(w)
            pos = w.get("pos", "")
            eee_pos = LEXICON_TAG_POS_ALIASES.get(pos, pos)
            w["grammar_label"] = ""
            if pos in LEXICON_TAG_POS and backend is not None:
                form = w.get("form", "")
                lemma = _lemma_of(w, form)
                try:
                    paradigm = backend.paradigm(lemma, eee_pos)
                    if eee_pos not in _slots_by_pos:
                        _slots_by_pos[eee_pos] = backend.get_slot_templates("grc", eee_pos, lang) or []
                    slots = _slots_by_pos[eee_pos]
                    if eee_pos == "pronoun":
                        # Unnormalized dict lookup on Greek text -- if a
                        # vocab lemma ever arrives in a different Unicode
                        # normalization form than _PRON_TYPE's own
                        # literals, this silently misses and falls back
                        # to unfiltered (pre-fix) behavior rather than
                        # erroring. Mirrors backend.paradigm(lemma, ...)
                        # just above, which has the same unnormalized-
                        # lookup shape -- not a new risk class introduced
                        # here, flagged in code review as worth knowing
                        # about rather than a confirmed live bug.
                        want_prontype = _PRON_TYPE.get(lemma)
                        if want_prontype is not None:
                            slots = [s for s in slots if (s.features or {}).get("PronType") == want_prontype]
                    for slot in slots:
                        if form in paradigm.get(slot.tag, set()):
                            feats = slot.features or {}
                            ud = "|".join(f"{k}={v}" for k, v in feats.items())
                            w["grammar_label"] = fmt_ud_feats(ud, lang)
                            break
                except Exception:
                    pass
            result.append(w)
        return result

    # ------------------------------------------------------------------ nouns

    def noun_drill_meta(self, word: str) -> SimpleNamespace:
        """``is_pluralia_tantum`` + ``active_cases`` for one noun lemma
        (article-prefixed, e.g. "ὁ λόγος") — the metadata
        :meth:`noun_paradigm_drill_form` needs, without building any
        widgets. :meth:`create_noun_test_ui` attaches the same two fields
        to the form it returns.
        """
        parts = word.split()
        nw = parts[1].strip() if len(parts) > 1 else word.strip()
        na = parts[0].strip() if len(parts) > 1 else None
        noun_cells = self._cfg.noun_cells
        _sg_nom_forms = self._noun_forms(nw, 'sg', 'nom')
        is_pt = (
            (na is not None and na in self._plural_articles()) or
            not any(_sg_nom_forms)
        )
        active_cases = (
            # See _noun_pt_active_cases: always (pl, nom); (pl, acc) too
            # when neuter (Nom = Acc = Voc always, not a guess); (pl, gen)
            # too when neuter AND a validated singular-lemma candidate has
            # real data. Never guessed blind (bug found 2026-08-18 —
            # feeding nw itself into the backend for these cells
            # misclassifies its ending against an unrelated paradigm
            # instead, e.g. "σκουπίδια" -> "σκουπίδιες").
            self._noun_pt_active_cases(parts, nw) if is_pt else
            # noun_cells[0] is always ('sg', 'nom') — reuse _sg_nom_forms
            # instead of re-querying it (it's truthy here, since is_pt is False)
            [noun_cells[0]] + [c for c in noun_cells[1:] if any(self._noun_forms(nw, c[0], c[1]))]
        )
        return SimpleNamespace(is_pluralia_tantum=is_pt, active_cases=active_cases)

    def _slot_label_index(self, pos: str, lang: str) -> dict:
        """``{frozenset(features): label}`` for every backend-resolved slot
        template of *pos* in *lang* — shared by :meth:`noun_slot_labels` and
        :meth:`_gendered_slot_names`. ``label == tag`` means the backend echoed
        its internal tag string back unresolved (no real localized text
        available for this slot, or at all -- e.g. ancient-greek-backend-eee's
        get_slot_templates() never resolves terms_lang, by its own
        docstring) -- treated the same as "not found" rather than surfacing
        a raw tag like ".NSM" to a student.
        """
        slots = self._eee.get_slot_templates(self._cfg.language, pos, lang) if self._eee else None
        return {
            frozenset(s.features.items()): s.label
            for s in (slots or []) if s.features and s.label != s.tag
        }

    def noun_slot_labels(self, active_cases: list, lang: str = "en") -> list:
        """Labels for a noun paradigm-drill's slots — one per ``(number,
        case)`` pair in ``active_cases`` (see :meth:`noun_drill_meta`),
        e.g. "Nom. Sg.:", in the same slot order ``check_noun_slot`` indexes.

        ``lang`` (``"en"``/``"ru"``/``"el"``) selects the label language via
        ``get_slot_templates(..., terms_lang=lang)`` — the bundled
        ``eee_project.data.labels/noun-{lang}.tsv`` backs this the same way
        it backs any other slot-template consumer (never read directly here;
        always through the routing layer, per this project's own tagging
        rule). Falls back to the ``_QUIZ_CASE_LABEL``/``_QUIZ_NUM_LABEL``
        quiz-label dicts (also ``lang``-selected) for any (number, case)
        pair the template doesn't cover (e.g. no ``eee_module``).
        """
        by_feats = self._slot_label_index("noun", lang)
        _case_lbl = _QUIZ_CASE_LABEL.get(lang, _QUIZ_CASE_LABEL["en"])
        _num_lbl = _QUIZ_NUM_LABEL.get(lang, _QUIZ_NUM_LABEL["en"])
        labels = []
        for n, c in active_cases:
            label = by_feats.get(frozenset({"Case": _CASE.get(c, c), "Number": _NUM.get(n, n)}.items()))
            if label is None:
                label = f"{_case_lbl.get(c, c)} {_num_lbl.get(n, n)}"
            labels.append(f"{label}:")
        return labels

    def noun_indef_cells(self, active_cases: list) -> list:
        """The singular-only subset of *active_cases* indefinite-article
        slots apply to — indefinite articles don't inflect for plural.

        Returns ``[]`` when ``config.indef_articles`` is unset (e.g.
        Ancient Greek), so callers (:meth:`create_noun_test_ui`,
        :meth:`check_noun_test`, :meth:`check_noun_slot`, and notebooks
        building an ``indefinite=True`` label list) can call this
        unconditionally without checking the config themselves first.
        """
        return [c for c in active_cases if c[0] == 'sg'] if self._cfg.indef_articles else []

    def create_noun_test_ui(self, words_list, mode='simple', lang: str = "ru"):
        mo = self._mo
        word = translation = noun_form = None
        if words_list and words_list[0]:
            entry = words_list[0]
            word = entry['Word'] if isinstance(entry, dict) else entry
            translation = entry.get('Translation', '') if isinstance(entry, dict) else ''
            meta = self.noun_drill_meta(word)
            is_pt, active_cases = meta.is_pluralia_tantum, meta.active_cases
            indef_cells = self.noun_indef_cells(active_cases)
            if mode == 'simple':
                labels = self.noun_slot_labels(active_cases, lang=lang)
            else:
                _def, _indef = self.ui_label('def_prefix', lang), self.ui_label('indef_prefix', lang)
                labels = (
                    [f"{_def} {l}" for l in self.noun_slot_labels(active_cases, lang=lang)] +
                    [f"{_indef} {l}" for l in self.noun_slot_labels(indef_cells, lang=lang)]
                )
            noun_form = mo.ui.array([mo.ui.text(label=l) for l in labels])
            noun_form.test_word = word
            noun_form.is_pluralia_tantum = is_pt
            noun_form.active_cases = active_cases
        return word, translation, noun_form

    def _noun_gender_from_article(self, parts: list) -> "list | None":
        """Detect gender from a noun lemma's leading article (e.g. ["ὁ", "ἀγρός"] -> ["masc"]).

        Shared by check_noun_test and check_noun_slot — the ancient-greek
        backend returns forms for every gender requested rather than only
        the word's actual gender, so detecting from the article avoids
        _noun_forms_gender's own gender fan-out returning a false-positive
        union of genders (bug-719).
        """
        arts = self._cfg.articles
        if not arts or len(parts) <= 1:
            return None
        nom_art = parts[0].strip()
        from_art = [g for g in ('masc', 'fem', 'neut')
                    if nom_art in arts.get(g, {}).get('sg', {}).get('nom', set())]
        return from_art or None

    def _noun_genders_at(self, nw: str, num: str, case: str, detected: "list | None") -> list:
        """Resolve genders for one noun-form slot: ``detected`` if known,
        else every gender that has any form there (per _noun_forms_gender's
        own imperfect fan-out — see _noun_gender_from_article).
        """
        if detected is not None:
            return detected
        return [g for g in ('masc', 'fem', 'neut') if self._noun_forms_gender(nw, num, case, g)]

    def check_noun_test(self, noun, noun_form, mode='simple', *, article: bool = False, indefinite: bool = False,
                         lang: str = "ru"):
        """Check noun paradigm form against backend.

        Returns ``(ok, feedback_html)`` where ``feedback_html`` is a
        ``'<br>'``-joined string of error messages (empty when correct).
        ``article=True`` requires the definite article in each field (Ancient Greek drills).
        ``article=False`` (default): articles are validated if the user types one,
        but not required — a bare noun form is accepted.

        ``indefinite=True`` (``mode='simple'`` only) additionally checks
        extra indefinite-article slots appended after the definite ones, one
        per singular case (indefinite articles don't inflect for plural) —
        pass ``noun_form.value`` with that many extra entries, e.g. built via
        ``noun_slot_labels(active_cases) + noun_slot_labels(noun_indef_cells(active_cases))``
        (see :meth:`check_noun_slot`'s matching ``indefinite`` param for the
        Enter-driven per-slot equivalent). No-ops when ``config.indef_articles``
        is unset (e.g. Ancient Greek). ``mode='full'`` already tests both
        halves unconditionally, independent of this param — see below.
        """
        if not noun or noun_form is None or not noun_form.value:
            return False, ""
        if hasattr(noun_form, 'test_word') and noun_form.test_word != noun:
            return False, ""
        parts = noun.split()
        nw = parts[1].strip() if len(parts) > 1 else noun.strip()
        is_pt = getattr(noun_form, 'is_pluralia_tantum', False)
        ac = getattr(noun_form, 'active_cases', None)
        noun_cells = self._cfg.noun_cells
        if not isinstance(ac, list):
            ac = [list(c) for c in self._noun_pt_active_cases(parts, nw)] if is_pt else [list(c) for c in noun_cells]
        arts = self._cfg.articles
        indef_arts = self._cfg.indef_articles
        _detected_genders = self._noun_gender_from_article(parts)
        _quiz_num_lbl = _QUIZ_NUM_LABEL.get(lang, _QUIZ_NUM_LABEL["en"])
        _quiz_case_lbl = _QUIZ_CASE_LABEL.get(lang, _QUIZ_CASE_LABEL["en"])

        def _genders_at(num, case):
            return self._noun_genders_at(nw, num, case, _detected_genders)

        def _chk(val, num, case, art_table=None, require_art=True):
            if not val:
                return False, []
            ws = val.split()
            uw, ua = ws[-1].strip(), (ws[0].strip() if len(ws) > 1 else None)
            correct = self._noun_correct_answer(parts, nw, num, case)
            correct_arts: set = set()
            if art_table is not None:
                for g in _genders_at(num, case):
                    correct_arts.update(art_table.get(g, {}).get(num, {}).get(case, set()))
            _n = _quiz_num_lbl.get(num, num)
            _c = _quiz_case_lbl.get(case, case)
            errs = []
            if art_table is not None:
                if ua is None:
                    if require_art:
                        _msg = self.ui_label('noun_check_article_missing', lang).format(
                            expected=" / ".join(sorted(correct_arts)))
                        errs.append(f'❌ [{_c} {_n}]: {_msg}')
                elif not self._ci(ua, correct_arts):
                    _msg = self.ui_label('noun_check_article_wrong', lang).format(
                        value=ua, expected=" / ".join(sorted(correct_arts)))
                    errs.append(f'❌ [{_c} {_n}]: {_msg}')
            if not self._ci(uw, correct):
                _expected = " / ".join(sorted(correct)) if any(correct) else "?"
                _msg = self.ui_label('noun_check_wrong', lang).format(value=uw, expected=_expected)
                errs.append(f'❌ [{_c} {_n}]: {_msg}')
            return not errs, errs

        def _collect(results):
            ok = all(r[0] for r in results)
            errs = [e for r in results for e in r[1]]
            return ok, '<br>'.join(errs)

        # 'full' mode is 'simple' with article/indefinite both forced True —
        # it predates those two params and always tested both halves
        # unconditionally, so it keeps its own hardcoded require_art=True
        # rather than reading `article`, and never reads `indefinite` at all.
        # noun_indef_cells already no-ops to [] without config.indef_articles,
        # so the only thing left to gate on here is 'simple' mode's own
        # indefinite opt-in — an empty indef_cells falls through harmlessly
        # (zip against it yields no pairs), no separate early-return needed.
        if mode == 'simple':
            def_res = [_chk(v, c[0], c[1], arts, require_art=article)
                       for v, c in zip(noun_form.value, ac)]
            indef_cells = self.noun_indef_cells(ac) if indefinite else []
        else:
            def_res = [_chk(v, c[0], c[1], arts, require_art=True)
                       for v, c in zip(noun_form.value, ac)]
            indef_cells = self.noun_indef_cells(ac)
        indef_res = [_chk(v, c[0], c[1], indef_arts)
                     for v, c in zip(noun_form.value[len(ac):], indef_cells)]
        return _collect(def_res + indef_res)

    def _noun_slot_check(self, noun, num, case, value, art_table, require_art) -> bool:
        """Shared form+article check for one (number, case) pair against one
        article table — the boolean-only sibling of check_noun_test's _chk
        (which additionally builds error messages, so isn't reused directly).
        Used by check_noun_slot for both its definite and indefinite slots.
        """
        parts = noun.split()
        nw = parts[1].strip() if len(parts) > 1 else noun.strip()
        val = (value or '').strip()
        if not val:
            return False
        ws = val.split()
        uw, ua = ws[-1].strip(), (ws[0].strip() if len(ws) > 1 else None)
        if not self._ci(uw, self._noun_correct_answer(parts, nw, num, case)):
            return False
        if not require_art or not art_table:
            return True
        if ua is None:
            return False
        detected = self._noun_gender_from_article(parts)
        genders = self._noun_genders_at(nw, num, case, detected)
        correct_arts = set()
        for g in genders:
            correct_arts.update(art_table.get(g, {}).get(num, {}).get(case, set()))
        return self._ci(ua, correct_arts)

    def check_noun_slot(self, noun, slot_index, value, *, article=False, active_cases=None, indefinite=False):
        """Check a single noun-form slot (index into *active_cases* or config.noun_cells).

        Same comparison rules as ``check_noun_test``'s per-slot logic (form +
        required article), for one slot only — for incremental per-field
        validation (e.g. on Enter) instead of a full-form check. Pass the same
        ``active_cases`` the form was built with (e.g. pluralia tantum uses a
        plural-only subset) so slot indices line up.

        ``indefinite=True`` extends the valid slot range past ``active_cases``:
        indices ``len(active_cases)`` onward index into its singular-only
        subset (indefinite articles don't inflect for plural), checked against
        ``config.indef_articles`` instead of ``config.articles`` — an
        indefinite slot always requires its article (that's the whole point
        of the slot), independent of ``article``, which only controls the
        definite slots. A ``False`` (or missing ``config.indef_articles``,
        e.g. Ancient Greek) leaves the valid range unchanged.
        """
        cells = active_cases if active_cases is not None else self._cfg.noun_cells
        if 0 <= slot_index < len(cells):
            num, case = cells[slot_index]
            return self._noun_slot_check(noun, num, case, value, self._cfg.articles, article)
        if indefinite:
            indef_cells = self.noun_indef_cells(cells)
            j = slot_index - len(cells)
            if 0 <= j < len(indef_cells):
                num, case = indef_cells[j]
                return self._noun_slot_check(noun, num, case, value, self._cfg.indef_articles, True)
        return False

    # ------------------------------------------------------------------ verbs

    def verb_slot_labels(self, active_slots: "list | None" = None) -> list:
        """Labels for the verb paradigm-drill's slots (``config.verb_labels``
        with trailing colons), in the same slot order ``check_verb_slot``
        indexes — what :meth:`create_verb_test_ui` renders.

        ``active_slots`` (from :meth:`verb_drill_meta`) restricts the labels
        to that subset, in that order — omit for the full, unfiltered list.
        """
        if active_slots is None:
            return [f"{lbl}:" for lbl in self._cfg.verb_labels]
        label_by_slot = dict(zip(self._cfg.verb_slots, self._cfg.verb_labels))
        return [f"{label_by_slot[s]}:" for s in active_slots]

    def verb_drill_meta(self, verb_base: str, tense: str) -> SimpleNamespace:
        """Active ``(number, person)`` slots for one verb+tense — slots the
        backend has no data for are excluded, the verb sibling of
        :meth:`noun_drill_meta`. A verb's defectiveness can vary by tense
        (e.g. missing a passive aorist), so this takes both, unlike nouns'
        purely per-word ``active_cases``.

        Falls back to the full ``config.verb_slots`` if every slot comes back
        blank (backend has no data at all for this verb+tense).
        """
        active_slots = [
            (n, per) for (n, per) in self._cfg.verb_slots
            if any(self._verb_forms(verb_base, tense, per, n))
        ] or self._cfg.verb_slots
        return SimpleNamespace(active_slots=active_slots)

    def create_verb_test_ui(self, title, words, words4test_val, current_verb, tense, lang: str = "ru"):
        mo = self._mo
        form = None
        _empty = self.ui_label('word_list_empty_for', lang).format(title=title)
        md_view = mo.md(f'**{_empty}**')
        if current_verb:
            word = current_verb['Word']
            translation = current_verb['Translation']
            active_slots = self.verb_drill_meta(word, tense).active_slots
            form = mo.ui.array([mo.ui.text(label=l) for l in self.verb_slot_labels(active_slots)])
            form.verb_word = word
            form.active_slots = active_slots
            if words4test_val:
                _tr_label = self.ui_label('translation_label', lang)
                md_view = mo.md(f"""
### {title}
(words: {len(words4test_val)}/{len(words)})
{_tr_label} **{translation}**
{form}
""")
        return form, md_view

    def _verb_slot_ok(self, verb_base, tense, per, n, value):
        """Check one verb-form slot; returns (ok, cv, correct, pref).

        ``cv`` is the prefix-stripped value (``None`` if a required prefix
        was missing entirely, distinct from an empty string after stripping);
        ``correct`` is the correct-forms set; ``pref`` is the tense's
        required prefix (empty if none). Shared by check_verb_test (full-form,
        builds formatted errors from these parts) and check_verb_slot
        (single-slot boolean check).
        """
        pref = self._cfg.verb_prefix.get(tense, '')
        uv = (value or '').strip()
        if not uv:
            return False, None, set(), pref
        cv = uv
        if pref:
            ws = uv.split(None, 1)
            if ws[0].lower() == pref.lower():
                cv = ws[1] if len(ws) > 1 else ''
            else:
                return False, None, set(), pref
        correct = self._verb_forms(verb_base, tense, per, n)
        ok = any(correct) and self._ci(cv, correct)
        return ok, cv, correct, pref

    def check_verb_test(self, verb_base, form_array, tense, lang: str = "ru"):
        """Check verb paradigm form against backend.

        Returns ``(ok, feedback_html)`` where ``feedback_html`` is a
        ``'<br>'``-joined string of error messages (empty when correct).

        Reads ``form_array.active_slots`` (from :meth:`verb_drill_meta`, set
        by :meth:`create_verb_test_ui`/:meth:`verb_paradigm_drill_form`) when
        present, else falls back to the full ``config.verb_slots``.
        """
        if form_array is None or not form_array.value:
            return False, ""
        if hasattr(form_array, 'verb_word') and form_array.verb_word != verb_base:
            return False, ""
        if tense not in self._cfg.tense_feats:
            return False, self.ui_label('unknown_tense_error', lang).format(tense=tense)
        active_slots = getattr(form_array, 'active_slots', None) or self._cfg.verb_slots
        labels = [label.rstrip(":") for label in self.verb_slot_labels(active_slots)]
        ok, errs = True, []
        for i, ((n, per), lbl) in enumerate(zip(active_slots, labels)):
            uv = form_array.value[i].strip()
            if not uv:
                ok = False
                continue
            slot_ok, cv, correct, pref = self._verb_slot_ok(verb_base, tense, per, n, uv)
            if not slot_ok:
                ok = False
                if cv is None and pref:
                    _msg = self.ui_label('verb_check_write_with', lang).format(prefix=pref)
                    errs.append(f'❌ [{lbl}]: {_msg}')
                else:
                    exp = '/'.join(sorted(correct)) if any(correct) else self.ui_label('unknown_label', lang)
                    if pref:
                        exp = f"{pref} {exp}"
                    _msg = self.ui_label('check_entered_must_be', lang).format(value=uv, expected=exp)
                    errs.append(f'❌ [{lbl}]: {_msg}')
        return ok, '<br>'.join(errs)

    def check_verb_slot(self, verb_base, tense, slot_index, value, active_slots=None):
        """Check a single verb-form slot (index into ``active_slots``, or
        ``config.verb_slots`` when not given).

        Same comparison rules as ``check_verb_test``'s per-slot logic (prefix +
        form), for one slot only — for incremental per-field validation (e.g.
        on Enter) instead of a full-form check.
        """
        slots = active_slots if active_slots is not None else self._cfg.verb_slots
        if tense not in self._cfg.tense_feats or not (0 <= slot_index < len(slots)):
            return False
        n, per = slots[slot_index]
        ok, _, _, _ = self._verb_slot_ok(verb_base, tense, per, n, value)
        return ok

    # --------------------------------------------- gendered-paradigm shared core
    #
    # adjective and pronoun (gendered lemmas only -- κανένας, ίδιος, αυτός,
    # ...) share the identical Case x Number x Gender test/drill shape, so
    # both are thin wrappers around this one implementation, parametrized by
    # pos name, forms-lookup function, and full-mode case list. Extracted
    # after a /simplify pass found the two POS clusters had been hand-copied
    # line-for-line (a correctness fix made during the pronoun test's own
    # first pass -- the "no fallback to input-as-correct" rule -- had to be
    # manually applied twice as a result). The two differences between the
    # POS are real and stay parametrized rather than papered over: adjective
    # tests every case in ``config.adj_cases`` (includes vocative) in 'full'
    # mode; pronoun is hardcoded to ('nom', 'gen', 'acc') -- no pronoun has a
    # vocative form at all (verified against every entry in
    # modern_greek_inflexion_eee/resources/pronouns.py).
    #
    # noun_drill_meta/verb_drill_meta are NOT part of this family -- nouns
    # have no Gender axis in their test (genders are unioned, not tested
    # separately) and verbs have a Tense/Person/Number shape with per-tense
    # defectiveness, both genuinely different problems, not copies of this one.

    def _gendered_slot_list(self, mode: str, full_cases) -> list:
        """(gender, number, case) tuples shared by the adjective/pronoun
        slot lists. ``'simple'`` tests nominative only (6 slots: 3 genders x
        2 numbers); anything else tests every case in *full_cases*.
        """
        if mode == 'simple':
            return ([(g, 'sg', 'nom') for g in ('masc', 'fem', 'neut')] +
                    [(g, 'pl', 'nom') for g in ('masc', 'fem', 'neut')])
        return [(g, n, c) for n in ('sg', 'pl')
                for g in ('masc', 'fem', 'neut') for c in full_cases]

    def _gendered_slot_names(self, pos: str, mode: str, lang: str, full_cases, *,
                              active_slots: "list | None" = None) -> list:
        """Human-readable name per ``_gendered_slot_list`` slot (no trailing
        colon), e.g. "Nom. Sg. m." — shared by the adjective/pronoun
        error-label and slot-label methods.

        ``lang`` (``"en"``/``"ru"``/``"el"``) selects the label language via
        ``get_slot_templates(..., terms_lang=lang)`` — see
        :meth:`noun_slot_labels` for the mechanism (same routing layer,
        backed by ``eee_project.data.labels/{pos}-{lang}.tsv``). Falls back
        to the ``_QUIZ_ADJ_GENDER``/``_QUIZ_ADJ_NUM``/``_QUIZ_CASE_LABEL``
        quiz-label dicts (also ``lang``-selected) for any slot the template
        doesn't cover. ``active_slots`` restricts the names to that subset,
        in that order — omit for the full, mode-derived list.

        When ``active_slots`` narrows to exactly one slot (e.g. an
        indeclinable word like κάτι/τίποτα, whose entire tested paradigm
        is a single neuter-singular cell), labeling it with that one
        specific case/gender/number implies a fuller paradigm exists just
        off-screen, which isn't true -- returns the localized
        ``all_forms_label`` instead in that case.
        """
        fk = active_slots if active_slots is not None else self._gendered_slot_list(mode, full_cases)
        if len(fk) == 1:
            return [self.ui_label("all_forms_label", lang)]
        _gender_lbl = _QUIZ_ADJ_GENDER.get(lang, _QUIZ_ADJ_GENDER["en"])
        _num_lbl = _QUIZ_ADJ_NUM.get(lang, _QUIZ_ADJ_NUM["en"])
        _case_lbl = _QUIZ_CASE_LABEL.get(lang, _QUIZ_CASE_LABEL["en"])
        by_feats = self._slot_label_index(pos, lang)
        names = []
        for g, n, c in fk:
            label = by_feats.get(frozenset({"Case": _CASE.get(c, c), "Number": _NUM.get(n, n), "Gender": _GENDER.get(g, g)}.items()))
            if label is None:
                label = (f"{_gender_lbl[g]} {_num_lbl[n]}" if mode == 'simple'
                          else f"{_gender_lbl[g]} {_num_lbl[n]} {_case_lbl.get(c, c)}")
            names.append(label)
        return names

    def _gendered_slot_ok(self, forms_fn, g, n, c, value) -> tuple:
        """Check one gendered-paradigm slot; returns (ok, correct_forms).

        No backend data means there is no correct answer to check
        against -- returns (False, set()) rather than accepting the bare
        input word as a free pass (that silently turned "we don't know
        the answer" into "anything you type is right" for every slot of
        a mis-tested word, e.g. an irregular pronoun wrongly listed as an
        adjective, per a real user report). ``any(correct)`` (not the
        container's own truthiness) correctly treats a ``{''}`` "no data"
        sentinel some backends return the same as a genuinely empty set.
        Matches ``_verb_slot_ok``'s own "any(correct) and _ci(...)" behavior,
        which never had this fallback to begin with.
        """
        correct = forms_fn(n, g, c)
        return any(correct) and self._ci(value, correct), correct

    def _gendered_drill_meta(self, static: list, forms_fn) -> SimpleNamespace:
        """Active (gender, number, case) slots from *static* -- slots
        *forms_fn* has no data for are excluded, same principle as
        :meth:`noun_drill_meta`/:meth:`verb_drill_meta` (never show a field
        with no possible correct answer, not even to reveal "?" once
        checked -- e.g. κανένας has no plural at all, so those 3 slots must
        not even be shown, a real, strongly-worded user complaint after the
        pronoun test's first version showed all 6 static fields regardless).

        Falls back to the full *static* list if every slot comes back
        blank (backend has no data at all for this word+mode).
        """
        active_slots = [(g, n, c) for g, n, c in static if any(forms_fn(n, g, c))] or static
        return SimpleNamespace(active_slots=active_slots)

    def _check_gendered_test(self, base, form_array, mode, *, word_attr: str, mode_attr: str,
                              slot_list_fn, slot_names_fn, slot_ok_fn, lang: str = "ru") -> tuple:
        """Check a full gendered-paradigm form against backend — shared body
        of check_adjective_test/check_pronoun_test.

        Returns ``(ok, feedback_html)`` where ``feedback_html`` is a
        ``'<br>'``-joined string of error messages (empty when correct).
        Reads ``form_array.active_slots`` (from adjective_drill_meta/
        pronoun_drill_meta, set by the matching create_*_test_ui/
        *_paradigm_drill_form) when present, else falls back to
        ``slot_list_fn(mode)`` — matches :meth:`check_verb_test`'s own
        fallback shape.
        """
        if form_array is None or not form_array.value:
            return False, ""
        if hasattr(form_array, word_attr) and getattr(form_array, word_attr) != base:
            return False, ""
        if hasattr(form_array, mode_attr):
            mode = getattr(form_array, mode_attr)
        fk = getattr(form_array, 'active_slots', None) or slot_list_fn(mode)
        fl = slot_names_fn(mode, lang, active_slots=fk)
        ok, has, errs = True, False, []
        for i, ((g, n, c), label) in enumerate(zip(fk, fl)):
            uv = form_array.value[i].strip()
            if not uv:
                ok = False
                continue
            has = True
            slot_ok, correct = slot_ok_fn(g, n, c, uv)
            if not slot_ok:
                ok = False
                expected = "/".join(sorted(correct)) if any(correct) else "?"
                _msg = self.ui_label('check_entered_must_be', lang).format(value=uv, expected=expected)
                errs.append(f'❌ [{label}]: {_msg}')
        if not has:
            return False, f"❌ {self.ui_label('gendered_check_empty', lang)}"
        return ok, '<br>'.join(errs)

    def _check_gendered_slot(self, mode, slot_index, value, active_slots, *, slot_list_fn, slot_ok_fn) -> bool:
        """Check a single gendered-paradigm slot (index into ``active_slots``,
        or the full mode-derived list when not given) — shared body of
        check_adjective_slot/check_pronoun_slot. Same comparison rule as
        _check_gendered_test (no backend data means no correct answer, never
        a free pass), for one slot only — for incremental per-field
        validation (e.g. on Enter) instead of a full-form check.
        """
        fk = active_slots if active_slots is not None else slot_list_fn(mode)
        if not (0 <= slot_index < len(fk)):
            return False
        g, n, c = fk[slot_index]
        ok, _ = slot_ok_fn(g, n, c, (value or '').strip())
        return ok

    def _create_gendered_test_ui(self, words, words4test_val, current, mode, *, word_attr: str,
                                  mode_attr: str, drill_meta_fn, slot_labels_fn, title: str, empty_msg: str,
                                  lang: str = "ru"):
        """Shared body of create_adjective_test_ui. ``title``/``empty_msg``
        are already-localized strings (the caller builds them via
        :meth:`ui_label`) -- this method itself only localizes the
        ``Translation:`` line and threads ``lang`` to ``slot_labels_fn``.
        """
        mo = self._mo
        form = None
        md_view = mo.md(f'**{empty_msg}**')
        if current:
            word = current['Word']
            translation = current['Translation']
            active_slots = drill_meta_fn(word, mode).active_slots
            labels = slot_labels_fn(mode, lang, active_slots=active_slots)
            form = mo.ui.array([mo.ui.text(label=l) for l in labels])
            setattr(form, word_attr, word)
            setattr(form, mode_attr, mode)
            form.active_slots = active_slots
            if words4test_val:
                _tr_label = self.ui_label('translation_label', lang)
                md_view = mo.md(f"""
### {title} ({len(words4test_val)}/{len(words)})
{_tr_label} **{translation}**
{form}
""")
        return form, md_view

    # --------------------------------------------------------------- adjectives

    def adjective_drill_meta(self, word: str, mode: str) -> SimpleNamespace:
        """Active (gender, number, case) slots for one adjective+mode.
        See :meth:`_gendered_drill_meta`.
        """
        return self._gendered_drill_meta(self._adj_slot_list(mode), lambda n, g, c: self._adj_forms(word, n, g, c))

    def create_adjective_test_ui(self, words, words4test_val, current_adj, mode='simple', lang: str = "ru"):
        return self._create_gendered_test_ui(
            words, words4test_val, current_adj, mode,
            word_attr='adj_word', mode_attr='adj_mode',
            drill_meta_fn=self.adjective_drill_meta, slot_labels_fn=self.adjective_slot_labels,
            title=self.ui_label('adjective_test_title', lang),
            empty_msg=self.ui_label('adjective_test_empty', lang), lang=lang)

    def _adj_slot_list(self, mode: str) -> list:
        """(gender, number, case) tuples for check_adjective_test/check_adjective_slot/
        adjective_slot_labels, shared so the three stay in sync. See
        :meth:`_gendered_slot_list` — 'full' mode tests every case in
        ``config.adj_cases``.
        """
        return self._gendered_slot_list(mode, self._cfg.adj_cases)

    def check_adjective_test(self, adj_base, form_array, mode='simple', lang: str = "ru"):
        """Check adjective paradigm form against backend. See
        :meth:`_check_gendered_test`.
        """
        return self._check_gendered_test(
            adj_base, form_array, mode, word_attr='adj_word', mode_attr='adj_mode',
            slot_list_fn=self._adj_slot_list, slot_names_fn=self._adj_slot_names,
            slot_ok_fn=lambda g, n, c, v: self._gendered_slot_ok(lambda n2, g2, c2: self._adj_forms(adj_base, n2, g2, c2), g, n, c, v),
            lang=lang)

    def check_adjective_slot(self, adj_base, mode, slot_index, value, active_slots=None):
        """Check a single adjective-form slot. See :meth:`_check_gendered_slot`."""
        return self._check_gendered_slot(
            mode, slot_index, value, active_slots, slot_list_fn=self._adj_slot_list,
            slot_ok_fn=lambda g, n, c, v: self._gendered_slot_ok(lambda n2, g2, c2: self._adj_forms(adj_base, n2, g2, c2), g, n, c, v))

    def _adj_slot_names(self, mode: str = 'simple', lang: str = "en", *, active_slots: "list | None" = None) -> list:
        """Names (no trailing colon) for the adjective paradigm-drill's slots."""
        return self._gendered_slot_names("adjective", mode, lang, self._cfg.adj_cases, active_slots=active_slots)

    def adjective_slot_labels(self, mode: str = 'simple', lang: str = "en", *, active_slots: "list | None" = None) -> list:
        """Labels for the adjective paradigm-drill's slots (trailing colon),
        matching the same order as check_adjective_slot's slot list for the
        same mode. ``lang`` (``"en"``/``"ru"``/``"el"``) selects the label
        language; ``active_slots`` (from :meth:`adjective_drill_meta`)
        restricts the labels to that subset — omit for the full,
        mode-derived list.
        """
        return [f"{name}:" for name in self._adj_slot_names(mode, lang, active_slots=active_slots)]

    # ------------------------------------------------------------- pronoun test
    #
    # Gendered pronouns only (κανένας, ίδιος, αυτός, ...) -- see the shared
    # core above. ``words`` passed to pronoun_paradigm_drill_form should be
    # pre-filtered to gendered pronoun lemmas (PRONOUN_LEMMAS_GENDERED in
    # modern_greek_inflexion_eee) -- see :meth:`_pronoun_forms`.

    def pronoun_drill_meta(self, word: str, mode: str) -> SimpleNamespace:
        """Active (gender, number, case) slots for one pronoun+mode.
        See :meth:`_gendered_drill_meta`.
        """
        return self._gendered_drill_meta(self._pronoun_slot_list(mode), lambda n, g, c: self._pronoun_forms(word, n, g, c))

    def _pronoun_slot_list(self, mode: str) -> list:
        """(gender, number, case) tuples for check_pronoun_test/check_pronoun_slot/
        pronoun_slot_labels, shared so the three stay in sync. See
        :meth:`_gendered_slot_list` — 'full' mode's case list is
        ('nom', 'gen', 'acc') -- no pronoun has a vocative form.
        """
        return self._gendered_slot_list(mode, ('nom', 'gen', 'acc'))

    def check_pronoun_test(self, pron_base, form_array, mode='simple', lang: str = "ru"):
        """Check pronoun paradigm form against backend. See
        :meth:`_check_gendered_test`.
        """
        return self._check_gendered_test(
            pron_base, form_array, mode, word_attr='pron_word', mode_attr='pron_mode',
            slot_list_fn=self._pronoun_slot_list, slot_names_fn=self._pronoun_slot_names,
            slot_ok_fn=lambda g, n, c, v: self._gendered_slot_ok(lambda n2, g2, c2: self._pronoun_forms(pron_base, n2, g2, c2), g, n, c, v),
            lang=lang)

    def check_pronoun_slot(self, pron_base, mode, slot_index, value, active_slots=None):
        """Check a single pronoun-form slot. See :meth:`_check_gendered_slot`."""
        return self._check_gendered_slot(
            mode, slot_index, value, active_slots, slot_list_fn=self._pronoun_slot_list,
            slot_ok_fn=lambda g, n, c, v: self._gendered_slot_ok(lambda n2, g2, c2: self._pronoun_forms(pron_base, n2, g2, c2), g, n, c, v))

    def _pronoun_slot_names(self, mode: str = 'simple', lang: str = "en", *, active_slots: "list | None" = None) -> list:
        """Names (no trailing colon) for the pronoun paradigm-drill's slots."""
        return self._gendered_slot_names("pronoun", mode, lang, ('nom', 'gen', 'acc'), active_slots=active_slots)

    def pronoun_slot_labels(self, mode: str = 'simple', lang: str = "en", *, active_slots: "list | None" = None) -> list:
        """Labels for the pronoun paradigm-drill's slots (trailing colon).
        See :meth:`adjective_slot_labels`.
        """
        return [f"{name}:" for name in self._pronoun_slot_names(mode, lang, active_slots=active_slots)]

    # --------------------------------------------------------------- item drills

    def make_item_drill_rows(
        self,
        items: "list[dict]",
        fields: "list[str]",
        *,
        meaning_key: str = "meaning",
        placeholders: "list[str] | None" = None,
        use_diacritics: bool = False,
        lang: "str | None" = None,
    ) -> "tuple[list[list], list]":
        """Create text inputs for a multi-row slot drill.

        Args:
            items:       List of dicts, each representing one drill item.
            fields:      Keys in each item dict whose values are the expected
                         answers (one text input per field).
            meaning_key: Key in each item dict used as the row prompt label.
            placeholders: Optional placeholder strings, one per field.
            use_diacritics: Give each field the diacritics bar, with the mark set of the config.
            lang: ``ru``/``en``/``el``: the text of the bar's «Diacritics buttons» switch.

        Returns ``(inputs_2d, rows)`` where ``inputs_2d[i][j]`` is the
        ``mo.ui.text`` for item *i* field *j*, and ``rows`` is a list of
        ``mo.hstack`` row widgets ready to spread into a ``mo.vstack``.

        Example cell (palaestra-style imperatives drill)::

            inputs_2d, _rows = gu.make_item_drill_rows(
                VERBS, ["verb", "sg", "pl"],
                meaning_key="meaning",
                placeholders=["verb…", "sg…", "pl…"],
            )
            mo.vstack([mo.md("## Exercise"), *_rows, submit_btn])
        """
        mo = self._mo
        phs = ((placeholders or []) + ["…"] * len(fields))[:len(fields)]
        def _input(ph):
            if use_diacritics:
                return self.diacritics_text(placeholder=ph, lang=lang)
            return mo.ui.text(placeholder=ph)
        inputs_2d = [
            [_input(phs[j]) for j in range(len(fields))]
            for _ in items
        ]
        rows = [
            mo.hstack(
                [mo.md(f"**{item[meaning_key]}**")] + inputs_2d[i],
                justify="start",
            )
            for i, item in enumerate(items)
        ]
        return inputs_2d, rows

    def check_item_drill(
        self,
        items: "list[dict]",
        inputs_2d: "list[list]",
        fields: "list[str]",
        *,
        meaning_key: str = "meaning",
        field_labels: "list[str] | None" = None,
        strict: "bool | None" = None,
    ) -> list:
        """Check student answers for a drill created by :meth:`make_item_drill_rows`.

        Args:
            items:        Same list passed to :meth:`make_item_drill_rows`.
            inputs_2d:    Return value from :meth:`make_item_drill_rows`.
            fields:       Same list passed to :meth:`make_item_drill_rows`.
            meaning_key:  Key used for the item label in feedback.
            field_labels: Human-readable label for each field (defaults to field key).
            strict:       ``True`` requires exact diacritics; ``False`` ignores
                          them; ``None`` (default) uses ``config.compare_diacritics``.

        Returns a list of ``mo.md(...)`` feedback elements — one per item that
        has at least one non-empty input.  Feed the list to ``mo.vstack``.

        Example result cell::

            _fb = gu.check_item_drill(
                VERBS, verb_inputs_v, ["verb", "sg", "pl"],
                field_labels=["verb", "sg.", "pl."],
            ) if submit_btn.value else []
            mo.vstack(_fb) if _fb else mo.md("")
        """
        _strict = self._cfg.compare_diacritics if strict is None else strict
        mo = self._mo
        lbls = ((field_labels or []) + list(fields))[:len(fields)]
        feedback = []
        for i, item in enumerate(items):
            parts = []
            for j, field in enumerate(fields):
                val = inputs_2d[i][j].value.strip()
                if not val:
                    continue
                expected = item.get(field, "")
                ok = greek_compare(val, expected, diacritics=_strict)
                lbl = lbls[j]
                parts.append(
                    f"{'✓' if ok else '✗'} {lbl} **{val}**" +
                    (f" ← *{expected}*" if not ok else "")
                )
            if parts:
                feedback.append(mo.md(f"*{item[meaning_key]}*: " + " · ".join(parts)))
        return feedback

    def _feedback_md(self, mo: Any, ok: bool, meaning: str, form: str) -> Any:
        """Return a colored ✓/✗ inline feedback span."""
        color = "#2d9e2d" if ok else "#d32f2f"
        mark = "✓" if ok else "✗"
        return mo.md(f'<span style="color:{color};font-weight:bold">{mark} {meaning} → {form}</span>')

    def _quiz_result_span(self, mo: Any, fb_ans: "str | None", correct: "str | None", lang: str) -> Any:
        """Colored ✓/✗ feedback span revealing the correct answer on a wrong
        pick, or an empty element before any answer is given.

        Shared by :meth:`stanza_match_form` and :meth:`translation_presence_form`,
        whose free-text/yes-no answer options can't reuse :meth:`_feedback_md`'s
        fixed "meaning → form" template.
        """
        if fb_ans is None:
            return mo.md("")
        ok = fb_ans == correct
        color = "#2d9e2d" if ok else "#d32f2f"
        # quiz_incorrect_label ("Incorrect") rather than quiz_wrong_mark's "No" --
        # needed wherever a quiz's own answer options could themselves be yes/no
        # (quiz_wrong_mark there would read as restating the answer rather than
        # judging it); used here since it reads better in general.
        mark = self.ui_label('quiz_right_mark', lang) if ok else f"{self.ui_label('quiz_incorrect_label', lang)} {correct}"
        return mo.md(f'<span style="color:{color};font-weight:bold">{mark}</span>')

    def _render_table_or_error(self, build_paradigm_table, word: dict, lang: str) -> tuple:
        """Call build_paradigm_table(word, lang=lang); returns (html_or_None, error_or_None).

        Shared by word_quiz_feedback and word_quiz_form, which each decide
        differently what to render when the table is empty/None (no error).
        """
        try:
            html = build_paradigm_table(word, lang=lang)
            return html, None
        except Exception as e:
            return None, str(e)

    def _icon_decorate(self, text: str, icon: str, *, before: bool) -> str:
        """Decorate *text* with *icon* on the given side.

        The one place the ◀/▶/↺ nav-icon convention is spelled out — shared
        by :meth:`_make_nav_buttons` (word-drill/word-quiz) and
        :meth:`paradigm_drill_widgets` (paradigm-drill), which otherwise
        each hand-wrote the identical f-string pattern.
        """
        return f"{icon} {text}" if before else f"{text} {icon}"

    def _make_nav_buttons(self, *, done: bool = False, history_len: int = 0, lang: str = "ru",
                          nav_icons: bool = False) -> tuple:
        """Return ``(next_btn, prev_btn)`` for word-drill / word-quiz exercises.

        ``nav_icons=True`` adds a ◀/▶ triangle to the localized Prev/Next
        text (``"◀ Prev"``, ``"Next ▶"`` — arrow pointing in the direction
        of travel) instead of text alone — opt-in, old text-only behavior
        stays the default since :meth:`stanza_match_widgets` and
        :meth:`translation_presence_widgets` don't pass it. Still
        distinguishes ``done`` from not: ``"Next ▶"`` normally, ``"↺ Again"``
        once done (icon *before* text there, matching the restart-icon
        convention :meth:`make_renew_button` already uses, e.g. "↺ New set")
        — never a bare ▶ that would visually contradict a "press «Again»"
        done-screen callout right next to it.
        """
        mo = self._mo
        _next_text = self.ui_label('nav_again_label', lang) if done else self.ui_label('nav_next_label', lang)
        _prev_text = self.ui_label('nav_prev_label', lang)
        if nav_icons:
            _next_lbl = (self._icon_decorate(_next_text, "↺", before=True) if done
                         else self._icon_decorate(_next_text, "▶", before=False))
            _prev_lbl = self._icon_decorate(_prev_text, "◀", before=True)
        else:
            _next_lbl = _next_text
            _prev_lbl = _prev_text
        return (
            mo.ui.button(label=_next_lbl, on_click=_INC),
            mo.ui.button(label=_prev_lbl, on_click=_INC, disabled=history_len == 0),
        )

    def _nav_row(self, *buttons: Any, justify: str = "start") -> Any:
        """``mo.hstack`` of *buttons*, dropping any that are ``None`` (e.g. an
        optional ``renew_btn`` a caller didn't pass). Shared by
        :meth:`word_quiz_form`, :meth:`stanza_match_form`, and
        :meth:`translation_presence_form`."""
        return self._mo.hstack([b for b in buttons if b is not None], justify=justify)

    def _icon_nav_row(self, prev_btn: Any, next_btn: Any, *middle: Any,
                      prev_disabled: bool) -> list:
        """Build a ``nav_icons=True`` button row as a plain widget list:
        ``prev_btn`` first (dropped, not greyed out, when *prev_disabled*),
        ``*middle`` unchanged in between (``check_btn`` for
        :meth:`word_drill_display`/:meth:`_paradigm_drill_form`,
        ``renew_btn`` for :meth:`word_quiz_form` — either or neither, any
        ``None`` among them is dropped the same way), ``next_btn`` last —
        matching ``eee_footer``'s own ◀/▶ convention. Returns the plain
        list rather than an already-built ``mo.hstack`` since callers wrap
        it with their own ``justify`` value (``"start"`` vs ``"end"``,
        differs per caller already).

        *prev_disabled* must be the same condition the caller used to
        *build* the button disabled in the first place — a real
        ``mo.ui.button`` has no readable ``.disabled`` after construction,
        so this never tries to read it back off the object. ``next_btn``
        is never conditionally hidden here — no caller's Next is ever
        disabled (word_drill/word_quiz never were; paradigm-drill's own
        ``nxt_btn`` no longer is either, see :meth:`paradigm_drill_widgets`).
        """
        _prev = None if prev_disabled else prev_btn
        return [b for b in (_prev, *middle, next_btn) if b is not None]

    def make_renew_button(self, lang: str = "ru") -> Any:
        """``↺`` button whose value counts clicks. Notebooks put it in its own
        cell and read ``.value`` elsewhere to force a fresh session sample."""
        return self._mo.ui.button(label=self.ui_label('renew_label', lang), on_click=_INC)

    def ictus_toggle_panel(self, show_ictus: Any, show_homer: Any, eee_note: str, *,
                            ictus_color: str, ictus_color_name: str, lang: str = "ru") -> Any:
        """SHOW_ICTUS/SHOW_HOMER toggle row + EEE-engine note accordion.

        *show_ictus*/*show_homer* are the caller's already-built
        ``mo.ui.switch`` elements; *eee_note* is the already-resolved note
        text (loaded from ``eee_note_<lang>.md`` or inline, caller's choice).
        *ictus_color*/*ictus_color_name* are the CSS color and its name (in
        *lang*) used in the ictus-highlighting sentence -- lessons vary this
        (e.g. red vs. green) to match their own ``ictus.html``.
        """
        _color_html = f"<b style='color:{ictus_color}'>{ictus_color_name}</b>"
        return self._mo.vstack(
            [
                self._mo.hstack(
                    [show_ictus, self._mo.md(
                        self.ui_label('ictus_note_label', lang).format(color_html=_color_html)
                    )],
                    justify="start", align="center", gap=1.5,
                ),
                self._mo.hstack(
                    [show_homer, self._mo.md(self.ui_label('homer_lexicon_note', lang))],
                    justify="start", align="center", gap=1.5,
                ),
                self._mo.accordion({self.ui_label('eee_engine_accordion_label', lang): eee_note}),
            ],
            align="stretch", gap=0.5,
        )

    def _resolve_gloss_word(self, quiz_words_raw: list, selected_word: str) -> "tuple[dict, str] | None":
        """Resolve *selected_word* against *quiz_words_raw* and build its
        gloss markdown line (``**form** — translation`` + grammar line, if
        any). Returns ``None`` when the word isn't found. Shared by
        :meth:`render_gloss_panel` and :meth:`render_gloss_selector`."""
        w = resolve_clicked_word(quiz_words_raw, selected_word)
        if w is None:
            return None
        w2 = dict(w)
        add_labels([w2])
        gloss = f"**{w2.get('form', selected_word)}** — {w2['_label']}"
        grammar = w2.get("grammar_label", "")
        if grammar:
            gloss += f"  \n_{grammar}_"
        return w2, gloss

    def render_gloss_panel(self, quiz_words_raw: list, selected_word: str,
                            build_lexicon_tabs: Any, lang: str = "ru") -> Any:
        """Word-click gloss panel: resolve *selected_word* against
        *quiz_words_raw*, show its translation/grammar label, and (if any
        curated lexicon attests the exact form) a per-lexicon paradigm-table
        caption via *build_lexicon_tabs*."""
        resolved = self._resolve_gloss_word(quiz_words_raw, selected_word)
        if resolved is None:
            return self._mo.md(self.ui_label('gloss_panel_empty', lang))
        w2, gloss = resolved
        tables = build_lexicon_tabs(w2) or ""
        if not tables:
            return self._mo.md(gloss)
        caption = self._mo.md(self.ui_label('gloss_panel_era_caption', lang))
        return self._mo.vstack([self._mo.md(gloss), caption, self._mo.Html(tables)])

    def render_gloss_selector(self, quiz_words_raw: list, selected_word: str,
                               build_period_tables: Any, lang: str = "ru",
                               keep: "dict | None" = None) -> "tuple[list | None, Any, Any]":
        """Cell 1 of the real-dropdown gloss panel (see
        :func:`build_grc_period_tables`): resolve *selected_word*, show
        its translation/grammar label, and (if 2+ periods attest the
        exact form) a real ``mo.ui.dropdown`` period picker.

        Returns ``(period_tables, period_selector, panel)``. Call from a
        cell shaped like this (matching this codebase's own
        ``bridge``/``lang_sel`` convention: a plain assignment displays
        nothing on its own, so *panel* needs its own bare-expression
        line to actually render)::

            period_tables, period_selector, panel = gu.render_gloss_selector(
                QUIZ_WORDS_RAW, text_widget.widget.selected_word, build_period_tables, lang=lang_sel.value,
            )
            panel
            return period_tables, period_selector

        Pass *period_tables*/*period_selector* straight to
        :meth:`render_gloss_table`, called from a SEPARATE cell. That
        cell must take *period_selector* as one of its own parameters
        (not just *period_tables*) for marimo to rerun it -- and only
        it -- the moment the dropdown's value changes; this cell never
        depends on its own dropdown's value, so it correctly does not
        rerun on a pick.

        *keep*: a plain dict of the notebook (made in a cell that reads no
        language) that keeps the picked period when the panel is built again
        for the same *selected_word*, e.g. after a change of the interface
        language. Another word starts with the first period, also when the
        reader comes back to a word. Each widget with ``keep`` needs a dict of
        its own, also two widgets made by one function."""
        if keep is not None and keep.get("word") != selected_word:
            keep.clear()
        resolved = self._resolve_gloss_word(quiz_words_raw, selected_word)
        if resolved is None:
            return None, None, self._mo.md(self.ui_label('gloss_panel_empty', lang))
        w2, gloss = resolved
        tables = build_period_tables(w2)

        period_selector = None
        if tables and len(tables) > 1:
            opts = grc_period_options(tables, lang)
            kept = keep.get("period") if keep else None
            period_selector = self._mo.ui.dropdown(
                options=opts, value=next((label for label, key in opts.items() if key == kept), next(iter(opts))),
                label=self.ui_label('period_selector_label', lang),
                **({} if keep is None else {"on_change": lambda key: keep.update(word=selected_word, period=key)}),
            )

        parts = [self._mo.md(gloss)]
        if tables:
            parts.append(self._mo.md(self.ui_label('gloss_panel_era_caption', lang)))
            if period_selector is not None:
                parts.append(period_selector)
        panel = self._mo.vstack(parts)
        return tables, period_selector, panel

    def render_gloss_table(self, period_tables: "list | None", period_selector: Any, lang: str = "en") -> Any:
        """Cell 2 of the real-dropdown gloss panel -- call as this cell's
        own bare last expression (no assignment needed, same as
        :meth:`render_gloss_panel`); see :meth:`render_gloss_selector`'s
        own docstring for why this must be a separate cell taking
        *period_selector* as a parameter. *lang* is the language of the
        period's name and description."""
        if not period_tables:
            return None
        return self._mo.Html(render_grc_period_table(
            period_tables, period_selector.value if period_selector is not None else None, lang,
        ))

    def render_gloss_sheet(self, gloss_panel: Any, period_tables: "list | None", period_selector: Any, *,
                            selected_word: str, click_seq: int = 0, lang: str = "ru",
                            sheet_below_px: int = 750, note: "dict | None" = None) -> Any:
        """The gloss panel and its period table as ONE sheet -- the cell that shows them.

        Call it from a cell that takes *period_selector* as a parameter (like
        :meth:`render_gloss_table`, so that only this cell reruns when the dropdown
        changes), with the three values of :meth:`render_gloss_selector`, whose own
        cell then shows nothing::

            gu.render_gloss_sheet(
                gloss_panel, period_tables, period_selector, lang=lang_sel.value,
                selected_word=text_widget.widget.selected_word, click_seq=text_widget.widget.click_seq,
            )

        On a wide page (viewport of *sheet_below_px* pixels or more) the sheet is an
        ordinary block under the text, as the two separate cells were. On a narrower
        one, once a word is chosen (*selected_word* is not empty), it is a sheet fixed
        to the bottom of the screen (at most 55% of its height, scrolling inside), so
        the table is in view without scrolling. A close button hides it with CSS only;
        choosing a word again, also the same word (*click_seq* changes on every
        click), shows it again.

        *note* is ``text_widget.widget.selected_note`` of an :func:`interactive_text`
        made with a translation and its margin notes: when a word with a note in the
        translation was tapped it holds ``{"word": ..., "meaning": ...}``, and the
        sheet then shows that note (the word, its meaning and the label
        ``margin_note_label``) in place of the gloss panel and the table. An empty
        dict or ``None`` shows the gloss panel as before.
        """
        # A checkbox keeps its state across reruns, so the root tag changes with every click: a new element starts open.
        tag = "section" if click_seq % 2 else "div"
        css = _GLOSS_SHEET_CSS.replace("__PX__", str(int(sheet_below_px) - 1))
        close = self.ui_label('gloss_sheet_close', lang)
        if note:
            word = _esc(note.get("word", ""))
            meaning = _esc(note.get("meaning", ""))
            label = _esc(self.ui_label("margin_note_label", lang))
            inner = (f'<div class="eee-note"><div class="eee-note-word"><b>{word}</b> — {meaning}</div>'
                     f'<div class="eee-note-src">{label}</div></div>')
        else:
            table = self.render_gloss_table(period_tables, period_selector, lang)
            body = f'<div class="eee-sheet-table">{table}</div>' if table is not None else ""
            # an f-string would print mo.md(...) as its markdown source, so take .text (a plain str has none)
            inner = f"{getattr(gloss_panel, 'text', gloss_panel)}{body}"
        return self._mo.Html(
            f'{css}<{tag} class="eee-sheet{" on" if (selected_word or note) else ""}">'
            f'<input type="checkbox" id="eee-sheet-x" class="eee-sheet-x" aria-label="{_html.escape(close)}">'
            f'<label for="eee-sheet-x" class="eee-sheet-close" aria-hidden="true">×</label>'
            f"{inner}</{tag}>"
        )

    @staticmethod
    def reset_quiz_state(renew_btn: Any, set_cv, set_remaining, set_score,
                          set_history, set_future, set_restore_entry) -> None:
        """Reset one exercise's cv/remaining/score/history/future/
        restore_entry state to a fresh session's starting values.

        *renew_btn* is only read (not otherwise used) so marimo's reactive
        graph re-runs the caller's cell when the button is clicked -- same
        role ``_ = renew_btn.value`` played inline before this was factored
        out. Shared by the session-sampling cells in
        :meth:`word_quiz_form`, :meth:`stanza_match_form`, and
        :meth:`translation_presence_form`'s notebook wiring.
        """
        _ = renew_btn.value
        set_cv(None)
        set_remaining(None)
        set_score({"correct": 0, "total": 0})
        set_history([])
        set_future([])
        set_restore_entry(None)

    def _make_future_entry(self, cv: dict, restore_entry: "dict | None") -> dict:
        """Build the future-stack entry for the word currently on screen."""
        return {
            "word": cv,
            "answer": restore_entry["answer"] if restore_entry else None,
            "correct": restore_entry["correct"] if restore_entry else None,
        }

    def sample_session_items(self, items: list, n: int = 10) -> list:
        """Randomly pick up to *n* items from *items* for one exercise session.

        Serving a lesson's full vocab/stanza/item pool every session — some
        lessons run past 100 words — makes a session either too long to
        finish or, worse, easy enough to game by memorizing raw position
        rather than the material. Returns *items* unchanged (not padded,
        never errors) when there are already *n* or fewer.

        Call this on the pool a notebook cell builds (e.g. ``QUIZ_WORDS`` or
        a lesson's stanza list) *before* handing it to a ``*_widgets``/
        ``*_form`` pair — :meth:`_shuffle_start` still shuffles whatever it's
        given, it just no longer sees the full pool.
        """
        return _random.sample(items, min(n, len(items)))

    def _shuffle(self, items: list) -> list:
        """A fresh random ordering of *items* — shared by every "start a
        session/drill in random order" call site, so the shuffle strategy
        only needs to change in one place.
        """
        return _random.sample(items, len(items))

    def _shuffle_start(self, vocab: list, set_cv, set_remaining) -> None:
        """Shuffle *vocab* and set the first word as current with the rest as remaining."""
        _shuf = self._shuffle(vocab)
        set_cv(_shuf[0])
        set_remaining(_shuf[1:])

    def _restart_quiz(self, vocab: list, set_cv, set_remaining,
                       set_score, set_history, set_future, set_restore) -> None:
        """Reset all state for starting over after 'done' (word_drill_form/word_quiz_form)."""
        self._shuffle_start(vocab, set_cv, set_remaining)
        set_score({"correct": 0, "total": 0})
        set_history([])
        set_future([])
        set_restore(None)

    def save_entry(self, entered: dict, cv: "dict | None", form, *, word_key: str = "form") -> dict:
        """Merge the current paradigm-form values into a per-word
        entered-values dict, keyed by ``cv[word_key]`` — a no-op (returns
        ``entered`` unchanged) when ``cv`` is ``None``.

        For notebooks built directly on ``make_paradigm_form`` rather than
        ``word_quiz_form``/``word_drill_form`` (a full multi-field paradigm
        per word, not one question at a time): call this from the
        correct-answer and prev/next handlers to persist the just-typed
        values before moving on, so ``make_paradigm_form(values=...)`` can
        restore them if the student navigates back. ``word_key`` names the
        current word's identifying field in the caller's vocab dict
        (``"form"`` for ``load_vocab_tsv``'s schema, e.g. ``word_key="Word"``
        for others) — pass ``cv=None`` when there's no current word.
        """
        if cv is None:
            return entered
        return {**entered, cv[word_key]: list(form.widget.values)}

    def make_paradigm_drill_state(self, initial_words: list) -> tuple:
        """Create the 10 ``mo.state()`` pairs a paradigm-drill exercise
        needs, as a flat 20-tuple in the same order
        :meth:`_pack_paradigm_state` takes them positionally — unpack
        directly in the notebook cell that owns these names::

            (words, set_words, hist, set_hist, msg, set_msg, cap, set_cap,
             entered, set_entered, sub_cnt, set_sub_cnt, prev_cnt, set_prev_cnt,
             nxt_cnt, set_nxt_cnt, entercnt, set_entercnt, restart_cnt,
             set_restart_cnt) = gu.make_paradigm_drill_state(initial_words)

        Safe to call directly from a notebook cell (unlike
        :meth:`_pack_paradigm_state`, which is internal-only) — the names
        above are literal assignment targets in the calling cell's own
        source, so marimo's static reactivity tracking sees them exactly
        as if the cell had called ``mo.state()`` ten times itself; nothing
        crosses a cell boundary through a dict/attribute lookup.

        ``initial_words`` seeds the word queue (e.g. already shuffled via
        ``random.sample`` for a randomized drill order); everything else
        starts empty/zero/``None``, matching what
        :meth:`reset_paradigm_drill_state` resets back to.
        """
        mo = self._mo
        words, set_words = mo.state(list(initial_words))
        hist, set_hist = mo.state([])
        msg, set_msg = mo.state("")
        cap, set_cap = mo.state(None)
        entered, set_entered = mo.state({})
        sub_cnt, set_sub_cnt = mo.state(0)
        prev_cnt, set_prev_cnt = mo.state(0)
        nxt_cnt, set_nxt_cnt = mo.state(0)
        entercnt, set_entercnt = mo.state(0)
        restart_cnt, set_restart_cnt = mo.state(0)
        return (
            words, set_words, hist, set_hist, msg, set_msg, cap, set_cap,
            entered, set_entered, sub_cnt, set_sub_cnt, prev_cnt, set_prev_cnt,
            nxt_cnt, set_nxt_cnt, entercnt, set_entercnt, restart_cnt, set_restart_cnt,
        )

    def reset_paradigm_drill_state(self, vocab: list, set_words, set_hist, set_msg, set_cap,
                                    set_entered, set_sub_cnt, set_prev_cnt, set_nxt_cnt,
                                    set_errors=None) -> None:
        """Reset a hand-rolled paradigm-drill exercise back to its initial state
        (a full multi-field paradigm per word via ``make_paradigm_form``, not
        the one-question-at-a-time ``word_quiz_form``/``word_drill_form``).

        Resets the word queue, history, message, check-snapshot, per-word
        entered values, and check/prev/next click-counter watermarks, for a
        "start over" button. (The per-Enter watermark resets itself, in the
        cell that recreates the paradigm-form widget, once the word queue
        changes.)

        Re-shuffles ``vocab`` via :meth:`_shuffle`, matching
        :meth:`make_paradigm_drill_state`'s initial order -- resetting to
        *vocab*'s raw order here was a real regression (see CHANGELOG 1.7.3).

        ``set_errors``: optional (from :meth:`make_error_tracking_state`) --
        pass it to also clear the per-word mistake counts. Both the "start
        over" path and the "retry mistakes" path (see
        :meth:`_paradigm_drill_form`) pass it, since both start a fresh
        round -- mistake counts are scoped to "this round", not the whole
        session; see :meth:`make_error_tracking_state` for why.
        """
        set_words(self._shuffle(vocab))
        set_hist([])
        set_msg("")
        set_cap(None)
        set_entered({})
        set_sub_cnt(0)
        set_prev_cnt(0)
        set_nxt_cnt(0)
        if set_errors is not None:
            set_errors({})

    def make_error_tracking_state(self) -> tuple:
        """Create the 2 ``mo.state()`` pairs a paradigm-drill's "retry
        mistakes" feature needs, as a flat 4-tuple -- unpack directly in the
        same notebook cell as :meth:`make_paradigm_drill_state`::

            (errors, set_errors, retry_cnt,
             set_retry_cnt) = gu.make_error_tracking_state()

        Separate from :meth:`make_paradigm_drill_state` rather than folded
        into it, so existing callers unpacking that function's fixed
        20-value tuple are unaffected -- this is purely opt-in. Safe to call
        directly from a notebook cell for the same reason
        :meth:`make_paradigm_drill_state` is: marimo's static reactivity
        tracking needs the ``mo.state()`` calls to appear in the cell that
        owns the resulting names, not routed through a dict/attribute
        lookup from a different cell.

        ``errors`` is a ``{word_key_value: count}`` dict, incremented once
        per wrong attempt on that word -- a wrong "Check" click (the whole
        form) or a wrong per-field Enter (that one field) both count, since
        per-field Enter-navigation is this drill's primary interaction, not
        a secondary path; an empty attempt (nothing typed in the field/form
        yet) never counts. Scoped to "this round", not the whole session:
        the whole dict is cleared whenever a fresh round starts (restart or
        retry -- see :meth:`reset_paradigm_drill_state`'s ``set_errors``),
        but nothing clears it *mid*-round, so a mistake later self-corrected
        within the same round still counts and stays retry-eligible until
        the next round starts. Two live reports shaped this: (1) without any
        clearing, a word fixed in an earlier retry round kept resurfacing in
        every later one; (2) clearing per-word the instant it's next
        answered correctly over-corrected (1) -- a mistake typed and
        immediately self-corrected within one attempt, before that same
        word's final correct submission, silently vanished from the tally
        the student expected to still see it in. Clearing only at round
        boundaries satisfies both. Pass ``errors``/``set_errors`` as
        ``get_errors``/``set_errors`` and ``retry_cnt``/``set_retry_cnt`` as
        ``get_retry_cnt``/``set_retry_cnt`` to a ``*_paradigm_drill_form``
        call, and build its ``retry_btn`` with :meth:`retry_mistakes_button`.
        """
        mo = self._mo
        errors, set_errors = mo.state({})
        retry_cnt, set_retry_cnt = mo.state(0)
        return errors, set_errors, retry_cnt, set_retry_cnt

    def retry_mistakes_button(self, errors: "dict | list", *, label: "str | None" = None, lang: str = "ru") -> Any:
        """Button for retrying only the words with a recorded mistake this
        session (``errors`` from :meth:`make_error_tracking_state`) -- pass
        its result as ``retry_btn`` to a ``*_paradigm_drill_form`` call.
        Disabled when ``errors`` is empty (nothing to retry yet), the same
        way :meth:`paradigm_drill_widgets` disables prev/next at the ends
        of the word list.
        """
        if label is None:
            label = self.ui_label('retry_label', lang)
        return self._mo.ui.button(label=label, on_click=_INC, disabled=not errors)

    def word_retry_button(self, history: list, *, label: "str | None" = None, lang: str = "ru") -> Any:
        """The "Errors" button of :meth:`word_drill_form`, :meth:`word_quiz_form`, :meth:`stanza_match_form` and
        :meth:`translation_presence_form` (pass it as ``retry_btn``).

        Build it in its own cell from the history state, e.g. ``word_retry_button(history(), lang=lang)``:
        it is disabled while no answer in ``history`` was wrong. With it, a word is not passed after any wrong
        pick, «Check» or Enter, also when the right answer follows.
        """
        return self.retry_mistakes_button(self._wrong_words(history), label=label, lang=lang)

    @staticmethod
    def _has_input(values: list) -> bool:
        """Whether any field in a paradigm-form's current values has real
        (non-whitespace) content -- shared by :meth:`dirty_check_button`
        and the "retry mistakes" error counter in
        :meth:`_paradigm_drill_form`, both of which need to tell an
        accidental empty submission apart from an actual attempt."""
        return any(v.strip() for v in values)

    @staticmethod
    def _record_mistake(get_errors, set_errors, word: str) -> None:
        """Increment *word*'s wrong-attempt count by one -- shared by
        :meth:`_paradigm_drill_form`'s two attempt paths (a wrong "Check"
        click and a wrong per-field Enter), which otherwise had identical
        bodies."""
        errs = get_errors()
        set_errors({**errs, word: errs.get(word, 0) + 1})

    @staticmethod
    def _is_new_click(clicks, get_cnt, set_cnt) -> bool:
        """Whether *clicks* is beyond the count already handled; a widget made again starts at 0, so that count restarts too."""
        if not clicks and get_cnt():  # every set_cnt call re-runs the cells that read the count: call it only on a change
            set_cnt(0)
        return (clicks or 0) > get_cnt()

    @staticmethod
    def _wrong_words(history: list) -> list:
        """The words of a word quiz/drill *history* (answered-words stack) that were answered wrong."""
        return [h["word"] for h in history if not h["correct"]]

    @staticmethod
    def _round_size(cv: "dict | None", remaining: list, history: list, future: list) -> int:
        """Words in this round: answered + current + reviewed ahead + still to come.

        Prev on the done screen leaves a word-less "done position" in *future*; it is not a word.
        """
        return len(history) + (cv is not None) + sum(f["word"] is not None for f in future) + len(remaining)

    def dirty_check_button(self, form, cap, cv: "dict | None", attr_name: str, *,
                            word_key: str = "form", label: str = "Check"):
        """Build the "check answer" button for a hand-rolled paradigm-drill
        exercise (full multi-field paradigm per word via
        ``make_paradigm_form``), colored orange ("warn") when the form has unsaved
        changes since the last check.

        ``cv`` is the current word's vocab dict (``None`` when there's no
        current word); ``word_key`` names its identifying field (``"form"``
        for ``load_vocab_tsv``'s schema, e.g. ``word_key="Word"`` for others).
        ``attr_name`` is the snapshot attribute holding the checked word
        ("verb_word" for verbs, "test_word" for nouns, "adj_word" for
        adjectives) — ``cap()``'s snapshot
        must expose that attribute plus a matching ``.value`` list. ``label``
        defaults to English "Check"; pass ``label=gu.ui_label("check_label",
        lang)`` for a localized button.
        """
        live = list(form.widget.values)
        c = cap()
        word = cv[word_key] if cv is not None else None
        has_input = self._has_input(live)
        match = (
            c is not None
            and word is not None
            and getattr(c, attr_name, None) == word
            and c.value == live
        )
        dirty = has_input and not match
        return self._mo.ui.button(label=label, on_click=_INC, kind="warn" if dirty else "neutral")

    def paradigm_drill_widgets(
        self, *, labels: list, values: "list | None" = None,
        history_len: int = 0, remaining_len: int = 1,
        next_label: "str | None" = None, prev_label: "str | None" = None,
        restart_label: "str | None" = None, lang: str = "ru",
        nav_icons: "bool | None" = None, keep: "dict | None" = None,
        word: "str | None" = None,
    ) -> tuple:
        """Create the form + nav/restart-button widgets for a hand-rolled
        paradigm-drill exercise (a full multi-field paradigm per word via
        ``make_paradigm_form`` — not the one-question-at-a-time
        ``word_quiz_form``/``word_drill_form``).

        Returns ``(form, prev_btn, nxt_btn, restart_btn)``. Unpack in a
        single cell so marimo tracks ``form`` and re-runs the companion
        ``verb_paradigm_drill_form``/``noun_paradigm_drill_form``/
        ``adjective_paradigm_drill_form`` cell on Enter — that same
        function also handles the restart button's click, so nothing else
        needs to reference ``restart_btn`` except passing it straight
        through. ``labels`` is computed by the caller — static from config
        for verbs, dynamic per-word (pluralia tantum) for nouns via
        ``create_noun_test_ui``.

        ``lang`` (``ru``/``en``/``el``) sets the Next/Prev/Restart button
        text defaults — pass explicit ``next_label``/``prev_label``/
        ``restart_label`` strings only to override those defaults.

        ``nav_icons=True`` decorates whichever Next/Prev/Restart text ends
        up in effect (default or explicit override) with a ◀/▶/↺ — same
        convention as :meth:`word_drill_widgets`: arrow after Next's text
        (points in the direction of travel), before Prev's and Restart's
        (matching :meth:`make_renew_button`'s own icon-before-text
        convention). Pair with the same flag on :meth:`_paradigm_drill_form`
        (via the public ``*_paradigm_drill_form`` wrapper) so Prev/Next also
        hide — rather than grey out — when disabled, and stay first/last in
        the button row. Opt-in, default unchanged.

        ``keep``: a plain dict of the notebook (made in a cell that reads no
        language) that keeps the text typed in the form across a change of the
        interface language. Pass it with ``word``, the identity of the current
        word (``None`` when there is none): a new form takes the text of the
        form before it when the word and the number of fields are the same and
        ``lang`` changed, and ``values`` otherwise. So a new word, «Again»,
        «Errors» or a new list starts as before. Each widget with ``keep`` needs
        a dict of its own, also two widgets made by one function. Opt-in,
        default unchanged.

        Deliberately does *not* build the check button — call
        :meth:`dirty_check_button` separately, in its own cell. It needs
        ``cap`` (the check snapshot) to color itself, and ``cap`` updates
        on every click/Enter; bundling it here would make *this* cell
        depend on ``cap`` too, rebuilding the form from scratch — losing
        whatever the student just typed and any Enter-triggered
        ``focus_request`` — on every check instead of only when the word
        actually changes. The restart button doesn't have this problem
        (nothing about its own creation depends on ``cap``), so it stays
        bundled here.
        """
        if nav_icons is None:
            nav_icons = self._cfg.nav_icons
        if next_label is None:
            next_label = self.ui_label('next_label', lang)
        if prev_label is None:
            prev_label = self.ui_label('prev_label', lang)
        if restart_label is None:
            # Reuses nav_again_label (the same "Again" text word_drill_form/
            # word_quiz_form's own restart button shows) rather than the
            # since-retired restart_label key -- the two used to diverge
            # ("Start over" vs "Again"), confirmed at the user's request to
            # be an unintentional wording gap, not a deliberate distinction.
            restart_label = self.ui_label('nav_again_label', lang)
        if nav_icons:
            next_label = self._icon_decorate(next_label, "▶", before=False)
            prev_label = self._icon_decorate(prev_label, "◀", before=True)
            restart_label = self._icon_decorate(restart_label, "↺", before=True)
        if keep is not None and word is not None:
            old = keep.get("form")
            # only a new language carries the typed text over; Check reads it at once, so it goes into the new form here
            if old is not None and keep["word"] == word and keep["lang"] != lang and len(old.labels) == len(labels):
                values = list(old.values)
        form = make_paradigm_form(self._mo, labels, values=values, polytonic=self._cfg.polytonic, lang=lang)
        if keep is not None:
            keep.update(form=form.widget, word=word, lang=lang)
        prev_btn = self._mo.ui.button(label=prev_label, on_click=_INC, disabled=history_len == 0)
        # remaining_len < 1 (not <= 1): Next moving the sole remaining word
        # to done works fine unscored (this family has no per-word score to
        # get wrong, unlike word_drill/word_quiz's Next) -- matches
        # word_drill_widgets' own next_btn, which was never disabled by
        # remaining count at all.
        nxt_btn = self._mo.ui.button(label=next_label, on_click=_INC, disabled=remaining_len < 1)
        restart_btn = self._mo.ui.button(label=restart_label, on_click=_INC)
        return form, prev_btn, nxt_btn, restart_btn

    @staticmethod
    def _pack_paradigm_state(
        get_words, set_words, get_hist, set_hist, get_msg, set_msg,
        get_cap, set_cap, get_entered, set_entered,
        get_sub_cnt, set_sub_cnt, get_prev_cnt, set_prev_cnt,
        get_nxt_cnt, set_nxt_cnt, get_entercnt, set_entercnt,
        get_restart_cnt, set_restart_cnt,
        get_errors=None, set_errors=None, get_retry_cnt=None, set_retry_cnt=None,
    ) -> dict:
        """Bundle the ``mo.state()`` pairs a paradigm-drill exercise needs
        into one dict, for :meth:`_paradigm_drill_form`'s internal use only.

        Internal-only: never do this bundling in a notebook cell and pass
        the *result* to a different cell — marimo's reactivity is wired by
        statically parsing which names a cell's own source references, so a
        getter read via a dict/attribute lookup in a cell that didn't create
        it directly never triggers a re-run, even though the underlying
        state updates correctly (verified empirically, not assumed — see
        this project's ``CLAUDE.md``). Safe here specifically because both
        the packing and the unpacking happen inside one already-triggered
        cell's call chain (the notebook cell → ``verb_paradigm_drill_form``
        → this → :meth:`_paradigm_drill_form`), never crossing back out to
        a different cell.

        ``get_errors``/``set_errors``/``get_retry_cnt``/``set_retry_cnt``
        (from :meth:`make_error_tracking_state`) are optional -- the
        "errors" key is only added to the returned dict when all four are
        given, so a caller that doesn't want "retry mistakes" support
        (most existing ones) is unaffected.
        """
        state = {
            "words": (get_words, set_words), "hist": (get_hist, set_hist),
            "msg": (get_msg, set_msg), "cap": (get_cap, set_cap),
            "entered": (get_entered, set_entered), "sub_cnt": (get_sub_cnt, set_sub_cnt),
            "prev_cnt": (get_prev_cnt, set_prev_cnt), "nxt_cnt": (get_nxt_cnt, set_nxt_cnt),
            "entercnt": (get_entercnt, set_entercnt), "restart_cnt": (get_restart_cnt, set_restart_cnt),
        }
        if None not in (get_errors, set_errors, get_retry_cnt, set_retry_cnt):
            state["errors"] = (get_errors, set_errors, get_retry_cnt, set_retry_cnt)
        return state

    @staticmethod
    def _field_note(make_cap, full_check, live, i) -> list:
        """The wrong-answer lines of field *i* alone, as plain text: the full check of a copy
        of the form with every other field blank (a blank field adds no line). Only the lines that
        name a slot («❌ [») belong to a field; the others stay below the form."""
        snap = make_cap([v if j == i else "" for j, v in enumerate(live)])
        if snap is None:
            return []
        _, fb = full_check(snap)
        return [line.replace("**", "") for line in fb.split("<br>") if line.startswith("❌ [")]

    def _paradigm_drill_form(
        self,
        state: dict,
        cv: "dict | None", form: Any, check_btn: Any, prev_btn: Any, nxt_btn: Any, restart_btn: Any,
        *,
        vocab: list,
        word_key: str,
        meaning_key: str,
        meaning_label: str,
        title: str,
        done_message: str,
        cap_word_attr: str,
        make_cap: Any,
        slot_ok: Any,
        full_check: Any,
        retry_btn: Any = None,
        nav_icons: bool = False,
        show_prev_when_done: bool = False,
        lang: str = "ru",
    ) -> Any:
        """Shared engine behind the public ``*_paradigm_drill_form``
        siblings (noun/verb/adjective/pronoun), which differ only in their
        POS-specific hooks:
        ``make_cap(live)`` builds the dirty-check snapshot (or returns None
        to skip capturing — each sibling embeds its own capture guard),
        ``cap_word_attr`` names the snapshot attribute holding the checked
        word, ``slot_ok(i, value)`` validates one slot on Enter, and
        ``full_check(cap)`` returns ``(ok, feedback)`` for the whole form.
        Everything else — restart, done-callout, Enter focus-advance,
        save/restore across back/next, and display — is identical across
        parts of speech and lives here.

        ``nav_icons``: pass the same flag given to the companion
        :meth:`paradigm_drill_widgets` call. Reorders the check/prev/next
        row so Prev/Next stay first/last (``check_btn`` alone flanked
        between them) and hides — rather than greys out — ``prev_btn``
        when there's no history yet, matching :meth:`word_drill_display`'s
        own convention. ``nxt_btn`` is never hidden (or disabled) here at
        all — :meth:`paradigm_drill_widgets` builds it clickable
        unconditionally, same as :meth:`word_drill_widgets`' own
        ``next_btn``: moving the sole remaining word straight to "done"
        via Next works fine unscored (this family has no per-word score to
        get wrong on skip, unlike ``word_drill_form``'s own Next). Prev's
        hide condition is computed from ``hist`` itself (not read back off
        the button object — a real ``mo.ui.button`` has no readable
        ``.disabled`` after construction), matching the exact condition
        :meth:`paradigm_drill_widgets` used to build it disabled in the
        first place. Default ``False`` leaves every existing caller's row
        (``[check_btn, prev_btn, nxt_btn]``, ``justify="end"``)
        byte-for-byte unchanged.

        An empty ``vocab`` gives a "list is empty" text in the language *lang*,
        in place of the exercise and of its done screen.

        ``state`` is the dict built by :meth:`_pack_paradigm_state` — see
        its docstring for why this bundling is only safe internally, never
        across a marimo cell boundary.

        ``retry_btn``: optional (from :meth:`retry_mistakes_button`) --
        only meaningful when ``state`` carries an "errors" entry (i.e. the
        caller passed ``get_errors``/``set_errors``/``get_retry_cnt``/
        ``set_retry_cnt`` through to :meth:`_pack_paradigm_state`). Starts a
        fresh round over just the words with a recorded mistake, reading the
        mistake list first and then clearing it the same way ``restart_btn``
        does -- see :meth:`make_error_tracking_state` for why mistake counts
        are scoped to "this round" rather than kept forever.

        ``show_prev_when_done``: lets a finished round still be reviewed
        via Prev instead of only restart/retry — same convention and
        parameter name as :meth:`word_drill_display`'s own opt-in. Prev's
        click-handling itself is unconditional (it only ever depended on
        ``hist``, never on whether ``words`` is empty), so this flag
        controls only whether ``prev_btn`` is *rendered* on the done
        screen; a caller that leaves it ``False`` (the default, every
        existing caller) sees today's restart-only (or restart+retry)
        done screen, unchanged.
        """
        mo = self._mo
        if not vocab:
            return self._empty_list(title, lang)
        get_words, set_words = state["words"]
        get_hist, set_hist = state["hist"]
        get_msg, set_msg = state["msg"]
        get_cap, set_cap = state["cap"]
        get_entered, set_entered = state["entered"]
        get_sub_cnt, set_sub_cnt = state["sub_cnt"]
        get_prev_cnt, set_prev_cnt = state["prev_cnt"]
        get_nxt_cnt, set_nxt_cnt = state["nxt_cnt"]
        get_entercnt, set_entercnt = state["entercnt"]
        get_restart_cnt, set_restart_cnt = state["restart_cnt"]
        get_errors, set_errors, get_retry_cnt, set_retry_cnt = state.get(
            "errors", (None, None, None, None))
        words = get_words()
        hist = get_hist()

        if self._is_new_click(restart_btn.value, get_restart_cnt, set_restart_cnt):
            set_restart_cnt(restart_btn.value)
            self.reset_paradigm_drill_state(
                vocab, set_words, set_hist, set_msg, set_cap,
                set_entered, set_sub_cnt, set_prev_cnt, set_nxt_cnt,
                set_errors=set_errors,
            )
            return mo.md("*...*")

        if (retry_btn is not None and get_errors is not None
                and self._is_new_click(retry_btn.value, get_retry_cnt, set_retry_cnt)):
            set_retry_cnt(retry_btn.value)
            mistakes = [w for w in vocab if w[word_key] in get_errors()]
            self.reset_paradigm_drill_state(
                mistakes, set_words, set_hist, set_msg, set_cap,
                set_entered, set_sub_cnt, set_prev_cnt, set_nxt_cnt,
                set_errors=set_errors,
            )
            return mo.md("*...*")

        # Checked before the done-screen early-return below so Prev also
        # works *from* done (via show_prev_when_done) -- this handler only
        # ever depended on hist, never on cv/form/whether words is empty,
        # so moving it earlier changes nothing about what it does, only
        # when it's reachable.
        if self._is_new_click(prev_btn.value, get_prev_cnt, set_prev_cnt):
            set_prev_cnt(prev_btn.value)
            set_entered(self.save_entry(get_entered(), cv, form, word_key=word_key))
            set_cap(None)
            set_sub_cnt(0)
            if hist:
                prev_word = hist[-1]
                set_hist(hist[:-1])
                set_words([prev_word] + [w for w in words if w[word_key] != prev_word[word_key]])
            return mo.md("*...*")

        if not words:
            _score_line = None
            _retry = None
            if retry_btn is not None and get_errors is not None and get_errors():
                # hist alone is this round's total (same round-relative fix
                # as the mid-session progress line below -- len(vocab) would
                # show the *original* round's size during a retry round
                # over a smaller subset).
                _score_line = f"❌ {len(get_errors())} / {len(hist)}"
                _retry = retry_btn
            _prev = prev_btn if (show_prev_when_done and hist) else None
            _screen = self._drill_done_content(done_message, score_line=_score_line, buttons=[_prev, restart_btn, _retry])
            return self._under_title(title, _screen)

        _w = form.widget
        _live = list(_w.values)
        _sub_req = _w.submit_request or {}
        _req_id = _sub_req.get("request_id", 0)
        _click = self._is_new_click(check_btn.value, get_sub_cnt, set_sub_cnt)
        _enter = self._is_new_click(_req_id, get_entercnt, set_entercnt)
        if _click or _enter:
            set_sub_cnt(check_btn.value or 0)
            set_entercnt(_req_id)
            snap = make_cap(_live)
            if snap is not None:
                set_cap(snap)
            # each wrong field's lines go under that field, on «Check» and on Enter alike
            notes = [self._field_note(make_cap, full_check, _live, j) if self._has_input([v]) else []
                     for j, v in enumerate(_live)]
            said = {"values": _live, "notes": notes} if any(notes) else {}
            if _click:
                # replaces older lines even when there are none now; the counter makes a repeated check a new value
                _w.focus_request = {"check": (_w.focus_request or {}).get("check", 0) + 1, "values": _live, "notes": notes}
            if _enter and not _click:
                i = _sub_req.get("field_index", -1)
                advance_to = None
                in_range = 0 <= i < len(_live)
                field_ok = in_range and slot_ok(i, _live[i])
                wrong_answer = in_range and not field_ok and self._has_input([_live[i]])
                if field_ok and i + 1 < len(_live):
                    advance_to = i + 1
                if wrong_answer and get_errors is not None and cv:
                    self._record_mistake(get_errors, set_errors, cv[word_key])
                # Always reply, even on a wrong answer or the last field --
                # the JS side locks the origin field the instant Enter
                # fires and only releases it once this exact request_id
                # comes back, so a dropped reply would leave it stuck.
                _w.focus_request = {"request_id": _req_id, "advance_to": advance_to, **said}

        cap = get_cap()
        ok = False
        fb = ""
        if cv and cap and getattr(cap, cap_word_attr, None) == cv[word_key]:
            ok, fb = full_check(cap)

        if ok:
            set_entered(self.save_entry(get_entered(), cv, form, word_key=word_key))
            set_hist(hist + [cv])
            set_words([w for w in words if w[word_key] != cv[word_key]])
            set_msg(f"✓ {cv[word_key]} — {cv[meaning_key]}")
            set_cap(None)
            return mo.md("*...*")

        if _click and get_errors is not None and cv and self._has_input(_live):
            self._record_mistake(get_errors, set_errors, cv[word_key])

        if self._is_new_click(nxt_btn.value, get_nxt_cnt, set_nxt_cnt):
            set_nxt_cnt(nxt_btn.value)
            set_entered(self.save_entry(get_entered(), cv, form, word_key=word_key))
            set_cap(None)
            set_sub_cnt(0)
            if words and cv:
                set_hist(hist + [cv])
                set_words([w for w in words if w[word_key] != cv[word_key]])
            return mo.md("*...*")

        # len(words)+len(hist) is this ROUND's total, not len(vocab) -- the
        # two only ever move a word between each other (see the ok/nxt/prev
        # branches above), and both reset at every round boundary
        # (reset_paradigm_drill_state), so their sum stays constant across
        # a round regardless of whether it's the original pass or a
        # "retry mistakes" round over a smaller subset of vocab.
        _round_total = len(words) + len(hist)
        _pfx = f"{title}\n\n" if title else ""
        _progress = f"{_pfx}**{len(hist) + 1}** / {_round_total}"
        if get_errors is not None and get_errors():  # words with a mistake, as on the done screen, not wrong tries
            _progress += f" · ❌ {len(get_errors())}"
        items = [mo.md(_progress)]
        _msg = get_msg()
        if _msg:
            items.append(mo.md(_msg))
        items.append(mo.md(f"{meaning_label}: **{cv[meaning_key]}**") if cv else mo.md(""))
        items.append(form)
        if nav_icons:
            # nxt_btn is never hidden here -- paradigm_drill_widgets no
            # longer disables it at 1 word remaining (Next moving the sole
            # word to done works fine unscored), matching word_drill's own
            # next_btn, which was never conditionally disabled either.
            _row = self._icon_nav_row(prev_btn, nxt_btn, check_btn, prev_disabled=len(hist) == 0)
        else:
            _row = [check_btn, prev_btn, nxt_btn]
        items.append(mo.hstack(_row, justify="end"))
        # lines that the form shows under its fields are not written again; a rebuilt form has none and gets them here
        if any((_w.focus_request or {}).get("notes", [])):
            fb = ""
        items.append(mo.md(fb) if fb else mo.md(""))
        return mo.vstack(items)

    def verb_paradigm_drill_form(
        self,
        get_words, set_words,
        get_hist, set_hist,
        get_msg, set_msg,
        get_cap, set_cap,
        get_entered, set_entered,
        get_sub_cnt, set_sub_cnt,
        get_prev_cnt, set_prev_cnt,
        get_nxt_cnt, set_nxt_cnt,
        get_entercnt, set_entercnt,
        get_restart_cnt, set_restart_cnt,
        cv: "dict | None", form: Any, check_btn: Any, prev_btn: Any, nxt_btn: Any, restart_btn: Any,
        *,
        vocab: list,
        verb_meta: Any = None,
        tense: str = "present",
        word_key: str = "form",
        meaning_key: str = "meaning",
        meaning_label: str = "Meaning",
        title: str = "",
        done_message: str = "Done — every verb drilled!",
        get_errors: Any = None, set_errors: Any = None,
        get_retry_cnt: Any = None, set_retry_cnt: Any = None,
        retry_btn: Any = None,
        lang: str = "ru",
        nav_icons: "bool | None" = None,
        show_prev_when_done: "bool | None" = None,
    ) -> Any:
        """Unified verb-paradigm drill: per-field Enter-navigation, dirty-check
        snapshot, save/restore across back/next, restart, and full display,
        in one call.

        Companion to :meth:`paradigm_drill_widgets`. Place in the cell after
        the state and widgets cells — replaces the snapshot, full-check,
        correct-handler, next/prev-handler, restart-handler, and display
        cells a hand-rolled version of this exercise would otherwise need.

        ``verb_meta`` (from :meth:`verb_drill_meta`, also set on the form
        :meth:`create_verb_test_ui` returns) supplies ``active_slots`` — a
        verb's testable slots vary by verb *and* tense, unlike a noun's
        purely per-word ``active_cases``. Optional: omitting it (or a
        caller passing an object without a real ``active_slots``) falls
        back to ``config.verb_slots`` (every slot shown, unfiltered) rather
        than raising — a caller that forgets to compute it gets a working,
        just less-precise, drill instead of a crash.

        ``get_errors``/``set_errors``/``get_retry_cnt``/``set_retry_cnt``
        (from :meth:`make_error_tracking_state`) plus ``retry_btn`` (from
        :meth:`retry_mistakes_button`) are optional and all-or-nothing --
        opt in to "retry mistakes" by passing all five; omit all five
        (the default) for the previous behavior, unchanged.

        ``lang`` (``ru``/``en``/``el``) only affects the wrong-answer
        feedback text built by :meth:`check_verb_test` ("entered ..., must
        be ..."); it doesn't touch ``meaning_label``/``title``/
        ``done_message`` (those are already caller-supplied per-call, same
        as elsewhere in this file).
        """
        if nav_icons is None:
            nav_icons = self._cfg.nav_icons
        if show_prev_when_done is None:
            show_prev_when_done = self._cfg.show_prev_when_done
        active_slots = getattr(verb_meta, "active_slots", None) or self._cfg.verb_slots
        state = self._pack_paradigm_state(
            get_words, set_words, get_hist, set_hist, get_msg, set_msg,
            get_cap, set_cap, get_entered, set_entered,
            get_sub_cnt, set_sub_cnt, get_prev_cnt, set_prev_cnt,
            get_nxt_cnt, set_nxt_cnt, get_entercnt, set_entercnt,
            get_restart_cnt, set_restart_cnt,
            get_errors=get_errors, set_errors=set_errors,
            get_retry_cnt=get_retry_cnt, set_retry_cnt=set_retry_cnt,
        )
        return self._paradigm_drill_form(
            state, cv, form, check_btn, prev_btn, nxt_btn, restart_btn,
            vocab=vocab, word_key=word_key, meaning_key=meaning_key,
            meaning_label=meaning_label, title=title, done_message=done_message,
            cap_word_attr="verb_word",
            make_cap=lambda live: (
                SimpleNamespace(verb_word=cv[word_key], tense=tense, active_slots=active_slots, value=live)
                if cv else None),
            slot_ok=lambda i, v: bool(cv) and self.check_verb_slot(cv[word_key], tense, i, v, active_slots=active_slots),
            full_check=lambda cap: self.check_verb_test(cv[word_key], cap, tense, lang=lang),
            retry_btn=retry_btn,
            nav_icons=nav_icons,
            show_prev_when_done=show_prev_when_done,
            lang=lang,
        )

    def noun_paradigm_drill_form(
        self,
        get_words, set_words,
        get_hist, set_hist,
        get_msg, set_msg,
        get_cap, set_cap,
        get_entered, set_entered,
        get_sub_cnt, set_sub_cnt,
        get_prev_cnt, set_prev_cnt,
        get_nxt_cnt, set_nxt_cnt,
        get_entercnt, set_entercnt,
        get_restart_cnt, set_restart_cnt,
        cv: "dict | None", form: Any, check_btn: Any, prev_btn: Any, nxt_btn: Any, restart_btn: Any,
        *,
        vocab: list,
        noun_meta: Any = None,
        article: bool = True,
        indefinite: bool = False,
        word_key: str = "form",
        meaning_key: str = "meaning",
        meaning_label: str = "Meaning",
        title: str = "",
        done_message: str = "Done — every noun drilled!",
        get_errors: Any = None, set_errors: Any = None,
        get_retry_cnt: Any = None, set_retry_cnt: Any = None,
        retry_btn: Any = None,
        lang: str = "ru",
        nav_icons: "bool | None" = None,
        show_prev_when_done: "bool | None" = None,
    ) -> Any:
        """Unified noun-paradigm drill — sibling of :meth:`verb_paradigm_drill_form`
        (see its docstring for the shared design, including the "meta is
        optional" fallback behavior and the "retry mistakes" params). Uses
        ``check_noun_slot``/``check_noun_test`` instead, and takes
        ``noun_meta`` (from :meth:`noun_drill_meta`, also the 3rd return
        value of :meth:`create_noun_test_ui`) for its ``active_cases``/
        ``is_pluralia_tantum`` — nouns' active cases vary per word (pluralia
        tantum), unlike a verb's fixed slot list. Omitting it falls back to
        ``config.noun_cells`` (every case shown, not pluralia-tantum-aware).

        ``article``: ``True`` (default) requires the definite article in
        each slot's answer (e.g. Ancient Greek drills always want this).
        ``False`` checks the bare noun form only — pass ``mode_selector.value
        == 'article'`` (or equivalent) to let a notebook toggle between the
        two, e.g. for a Modern Greek course offering both a "simple" and an
        "article" noun-test mode.

        ``indefinite``: ``False`` (default). ``True`` expects ``form`` to
        carry extra slots after the definite ones — one per singular case
        (indefinite articles don't inflect for plural) — each always
        requiring the indefinite article, independent of ``article``. Build
        the matching label list as ``gu.noun_slot_labels(active_cases) +
        [f"Ind. {l}" for l in gu.noun_slot_labels(gu.noun_indef_cells(active_cases))]``
        before constructing ``form``. No-ops (no extra slots expected) when
        ``config.indef_articles`` is unset (e.g. Ancient Greek) — safe to
        pass unconditionally from a notebook that doesn't check the config
        itself.
        """
        if nav_icons is None:
            nav_icons = self._cfg.nav_icons
        if show_prev_when_done is None:
            show_prev_when_done = self._cfg.show_prev_when_done
        active_cases = getattr(noun_meta, "active_cases", None) or self._cfg.noun_cells
        state = self._pack_paradigm_state(
            get_words, set_words, get_hist, set_hist, get_msg, set_msg,
            get_cap, set_cap, get_entered, set_entered,
            get_sub_cnt, set_sub_cnt, get_prev_cnt, set_prev_cnt,
            get_nxt_cnt, set_nxt_cnt, get_entercnt, set_entercnt,
            get_restart_cnt, set_restart_cnt,
            get_errors=get_errors, set_errors=set_errors,
            get_retry_cnt=get_retry_cnt, set_retry_cnt=set_retry_cnt,
        )
        return self._paradigm_drill_form(
            state, cv, form, check_btn, prev_btn, nxt_btn, restart_btn,
            vocab=vocab, word_key=word_key, meaning_key=meaning_key,
            meaning_label=meaning_label, title=title, done_message=done_message,
            cap_word_attr="test_word",
            make_cap=lambda live: (
                SimpleNamespace(
                    test_word=cv[word_key],
                    is_pluralia_tantum=getattr(noun_meta, "is_pluralia_tantum", False),
                    active_cases=active_cases,
                    value=live,
                )
                if cv is not None and live else None),
            slot_ok=lambda i, v: (
                cv is not None
                and self.check_noun_slot(cv[word_key], i, v, article=article,
                                          active_cases=active_cases, indefinite=indefinite)),
            full_check=lambda cap: self.check_noun_test(cv[word_key], cap, article=article, indefinite=indefinite, lang=lang),
            retry_btn=retry_btn,
            nav_icons=nav_icons,
            show_prev_when_done=show_prev_when_done,
            lang=lang,
        )

    def adjective_paradigm_drill_form(
        self,
        get_words, set_words,
        get_hist, set_hist,
        get_msg, set_msg,
        get_cap, set_cap,
        get_entered, set_entered,
        get_sub_cnt, set_sub_cnt,
        get_prev_cnt, set_prev_cnt,
        get_nxt_cnt, set_nxt_cnt,
        get_entercnt, set_entercnt,
        get_restart_cnt, set_restart_cnt,
        cv: "dict | None", form: Any, check_btn: Any, prev_btn: Any, nxt_btn: Any, restart_btn: Any,
        *,
        vocab: list,
        adj_meta: Any = None,
        mode: str = "simple",
        word_key: str = "form",
        meaning_key: str = "meaning",
        meaning_label: str = "Meaning",
        title: str = "",
        done_message: str = "Done — every adjective drilled!",
        get_errors: Any = None, set_errors: Any = None,
        get_retry_cnt: Any = None, set_retry_cnt: Any = None,
        retry_btn: Any = None,
        lang: str = "ru",
        nav_icons: "bool | None" = None,
        show_prev_when_done: "bool | None" = None,
    ) -> Any:
        """Unified adjective-paradigm drill — sibling of :meth:`verb_paradigm_drill_form`
        (see its docstring for the shared design, including the "meta is
        optional" fallback behavior and the "retry mistakes" params). Uses
        ``check_adjective_slot``/``check_adjective_test`` instead; ``mode``
        picks the slot set (``"simple"`` = nominative only, 6 slots;
        anything else = every case in ``config.adj_cases``), matching
        :meth:`adjective_slot_labels`'s labels for the same mode.

        ``adj_meta`` (from :meth:`adjective_drill_meta`, also set on the form
        :meth:`create_adjective_test_ui` returns) supplies ``active_slots`` --
        a word tested here can be genuinely defective the same way a noun or
        verb can (e.g. a singular-only or plural-only word), so the fields
        actually shown must be filtered the same way, not just the full
        static per-mode list. Omitting it falls back to the unfiltered
        per-mode list from :meth:`adjective_slot_labels` (every slot shown,
        including any defective for this word).
        """
        if nav_icons is None:
            nav_icons = self._cfg.nav_icons
        if show_prev_when_done is None:
            show_prev_when_done = self._cfg.show_prev_when_done
        active_slots = getattr(adj_meta, "active_slots", None) or self._adj_slot_list(mode)
        state = self._pack_paradigm_state(
            get_words, set_words, get_hist, set_hist, get_msg, set_msg,
            get_cap, set_cap, get_entered, set_entered,
            get_sub_cnt, set_sub_cnt, get_prev_cnt, set_prev_cnt,
            get_nxt_cnt, set_nxt_cnt, get_entercnt, set_entercnt,
            get_restart_cnt, set_restart_cnt,
            get_errors=get_errors, set_errors=set_errors,
            get_retry_cnt=get_retry_cnt, set_retry_cnt=set_retry_cnt,
        )
        return self._paradigm_drill_form(
            state, cv, form, check_btn, prev_btn, nxt_btn, restart_btn,
            vocab=vocab, word_key=word_key, meaning_key=meaning_key,
            meaning_label=meaning_label, title=title, done_message=done_message,
            cap_word_attr="adj_word",
            make_cap=lambda live: (
                SimpleNamespace(adj_word=cv[word_key], adj_mode=mode, active_slots=active_slots, value=live)
                if cv else None),
            slot_ok=lambda i, v: bool(cv) and self.check_adjective_slot(cv[word_key], mode, i, v, active_slots=active_slots),
            full_check=lambda cap: self.check_adjective_test(cv[word_key], cap, mode, lang=lang),
            retry_btn=retry_btn,
            nav_icons=nav_icons,
            show_prev_when_done=show_prev_when_done,
            lang=lang,
        )

    def pronoun_paradigm_drill_form(
        self,
        get_words, set_words,
        get_hist, set_hist,
        get_msg, set_msg,
        get_cap, set_cap,
        get_entered, set_entered,
        get_sub_cnt, set_sub_cnt,
        get_prev_cnt, set_prev_cnt,
        get_nxt_cnt, set_nxt_cnt,
        get_entercnt, set_entercnt,
        get_restart_cnt, set_restart_cnt,
        cv: "dict | None", form: Any, check_btn: Any, prev_btn: Any, nxt_btn: Any, restart_btn: Any,
        *,
        vocab: list,
        pron_meta: Any = None,
        mode: str = "simple",
        word_key: str = "form",
        meaning_key: str = "meaning",
        meaning_label: str = "Meaning",
        title: str = "",
        done_message: str = "Done — every pronoun drilled!",
        get_errors: Any = None, set_errors: Any = None,
        get_retry_cnt: Any = None, set_retry_cnt: Any = None,
        retry_btn: Any = None,
        lang: str = "ru",
        nav_icons: "bool | None" = None,
        show_prev_when_done: "bool | None" = None,
    ) -> Any:
        """Unified pronoun-paradigm drill — sibling of :meth:`adjective_paradigm_drill_form`
        (see its docstring for the shared design, including the "meta is
        optional" fallback behavior and the "retry mistakes" params). Uses
        ``check_pronoun_slot``/``check_pronoun_test`` instead. Gendered
        pronouns only -- ``vocab`` should already be filtered to
        PRONOUN_LEMMAS_GENDERED lemmas (see :meth:`_pronoun_forms`).

        ``pron_meta`` (from :meth:`pronoun_drill_meta`) supplies
        ``active_slots`` -- e.g. κανένας has no plural at all, so those 3
        fields must not be shown, not just fail with "?" once checked.
        Omitting it falls back to the unfiltered per-mode list (every slot
        shown).
        """
        if nav_icons is None:
            nav_icons = self._cfg.nav_icons
        if show_prev_when_done is None:
            show_prev_when_done = self._cfg.show_prev_when_done
        active_slots = getattr(pron_meta, "active_slots", None) or self._pronoun_slot_list(mode)
        state = self._pack_paradigm_state(
            get_words, set_words, get_hist, set_hist, get_msg, set_msg,
            get_cap, set_cap, get_entered, set_entered,
            get_sub_cnt, set_sub_cnt, get_prev_cnt, set_prev_cnt,
            get_nxt_cnt, set_nxt_cnt, get_entercnt, set_entercnt,
            get_restart_cnt, set_restart_cnt,
            get_errors=get_errors, set_errors=set_errors,
            get_retry_cnt=get_retry_cnt, set_retry_cnt=set_retry_cnt,
        )
        return self._paradigm_drill_form(
            state, cv, form, check_btn, prev_btn, nxt_btn, restart_btn,
            vocab=vocab, word_key=word_key, meaning_key=meaning_key,
            meaning_label=meaning_label, title=title, done_message=done_message,
            cap_word_attr="pron_word",
            make_cap=lambda live: (
                SimpleNamespace(pron_word=cv[word_key], pron_mode=mode, active_slots=active_slots, value=live)
                if cv else None),
            slot_ok=lambda i, v: bool(cv) and self.check_pronoun_slot(cv[word_key], mode, i, v, active_slots=active_slots),
            full_check=lambda cap: self.check_pronoun_test(cv[word_key], cap, mode, lang=lang),
            retry_btn=retry_btn,
            nav_icons=nav_icons,
            show_prev_when_done=show_prev_when_done,
            lang=lang,
        )

    def _handle_prev(self, cv, restore_entry, history, future, score,
                     set_cv, set_history, set_future, set_score, set_restore, mo) -> Any:
        """Shared Prev-button handler for word-drill and word-quiz forms."""
        if history:
            *rest, last = history
            set_future([self._make_future_entry(cv, restore_entry)] + future)
            set_cv(last["word"])
            set_score(self._moved_score(score, last["correct"], -1))
            set_history(rest)
            set_restore({"answer": last["answer"], "correct": last["correct"]})
        return mo.md("*...*")

    def _handle_quiz_next(self, all_items, cv, ans, correct, remaining, restore_entry,
                          history, future, score,
                          set_cv, set_remaining, set_history, set_future, set_score, set_restore,
                          mo) -> Any:
        """Next-button handler of :meth:`_text_quiz_form`.

        Handles restart-after-done, forward-through-history, and normal-advance.
        Always returns the "please wait" placeholder; with no selection yet nothing advances.
        """
        if cv is None:  # restart after done
            self._restart_quiz(all_items, set_cv, set_remaining,
                                set_score, set_history, set_future, set_restore)
            return mo.md("*...*")
        if future:  # forward through history
            _next = future[0]
            _a = ans if ans is not None else (restore_entry.get("answer") if restore_entry else None)
            _ok = (_a == correct) if _a is not None else False
            self._record_answer(cv, _a, _ok, history, score, set_history, set_score)
            set_future(future[1:])
            set_cv(_next["word"])
            set_restore(
                {"answer": _next["answer"], "correct": _next["correct"]}
                if _next["correct"] is not None else None
            )
            return mo.md("*...*")
        if ans is not None:  # normal advance
            self._record_answer(cv, ans, ans == correct, history, score, set_history, set_score)
            set_cv(remaining[0] if remaining else None)
            set_remaining(remaining[1:] if remaining else [])
            set_restore(None)
            return mo.md("*...*")
        set_cv(cv)  # no selection: only rebuilds the buttons, so the old Next click is not read again at the next answer
        return mo.md("*...*")

    def _errors_round(self, history: list, retry_btn: Any, done: bool, set_cv, set_remaining,
                      set_score, set_history, set_future, set_restore) -> "tuple[Any, bool]":
        """The «Errors» button of a quiz (see :meth:`word_retry_button`): the button its done screen shows, or None,
        and True when a click started a new round over the words not passed.
        """
        wrong = self._wrong_words(history) if retry_btn is not None else []  # only looked up with a retry button
        if wrong and retry_btn.value and done:
            self._restart_quiz(wrong, set_cv, set_remaining, set_score, set_history, set_future, set_restore)
            return None, True
        return (retry_btn if wrong else None), False

    def _text_quiz_form(self, get_cv, set_cv, get_remaining, set_remaining, get_score, set_score, get_restore, set_restore,
                        get_history, set_history, get_future, set_future, choice_radio, next_btn, prev_btn, *,
                        items: list, correct_of, empty_key: str, title: str, lang: str, retry_btn: Any, layout) -> Any:
        """The turn that :meth:`stanza_match_form` and :meth:`translation_presence_form` share.

        *correct_of(item)* is the right answer for an item of *items*, *layout(cv, progress, feedback)* builds the
        question screen, and *empty_key* is the label for empty *items*.
        """
        mo = self._mo
        state = self._exercise_state_init(get_cv, get_remaining, get_score, get_restore, get_history, get_future,
                                          set_cv, set_remaining, items, set_score, set_history, set_future, set_restore)
        if state is None:
            return mo.md("*...*") if items else self._empty_list(title, lang, empty_key)
        cv, remaining, score, restore_entry, history, future = state
        done = self.word_drill_done(cv, remaining)
        ans = choice_radio.value
        correct = correct_of(cv) if cv else None

        if next_btn.value:
            return self._handle_quiz_next(items, cv, ans, correct, remaining, restore_entry, history, future, score,
                                          set_cv, set_remaining, set_history, set_future, set_score, set_restore, mo)
        retry, restarted = self._errors_round(history, retry_btn, done, set_cv, set_remaining,
                                              set_score, set_history, set_future, set_restore)
        if restarted:
            return mo.md("*...*")
        if prev_btn.value:
            return self._handle_prev(cv, restore_entry, history, future, score,
                                     set_cv, set_history, set_future, set_score, set_restore, mo)

        if retry_btn is not None and cv is not None and ans is not None and ans != correct:
            self._note_try(score, set_score, cv)
        if done:
            self._quiz_done_stop(score, lang, next_btn=next_btn, retry_btn=retry, title=title)

        shown = ans if ans is not None else (restore_entry["answer"] if restore_entry else None)
        total = self._round_size(cv, remaining, history, future) if retry_btn is not None else len(items)
        head = f"{title}\n\n" if title else ""
        progress = mo.md(f"{head}**{score['total'] + 1}** / {total} — "
                         f"{self.ui_label('quiz_progress_correct', lang)}: {score['correct']}")
        return layout(cv, progress, self._quiz_result_span(mo, shown, correct, lang))

    @staticmethod
    def word_drill_done(cv: "dict | None", remaining: "list | None") -> bool:
        """True once a drill/quiz is exhausted: no current word, queue empty.

        Used internally by :meth:`word_drill_widgets`, :meth:`word_quiz_widgets`,
        :meth:`stanza_match_widgets`, and :meth:`translation_presence_widgets`
        (each already takes ``cv``/``remaining`` and derives ``done`` itself) —
        callers don't need to call this directly for that purpose. Pass the
        already-called state values, not getters, if calling it directly for
        some other reason.
        """
        return cv is None and remaining is not None and len(remaining) == 0

    def word_drill_check_button(self, dia_reactive, checked: "str | None", *, label: str = "Check") -> Any:
        """Build the "check answer" button for a word-drill exercise (single
        free-text field via :meth:`diacritics_text` — not the multi-field
        ``make_paradigm_form``), colored orange ("warn") when the input has
        unsaved changes since the last check attempt — the single-field
        analogue of :meth:`dirty_check_button`, same "warn"/"neutral" logic.

        Call in its own cell, alongside :meth:`word_drill_widgets` rather
        than folded into it — same reason :meth:`dirty_check_button` is
        kept separate from :meth:`paradigm_drill_widgets`: this needs
        ``dia_reactive`` for live-as-you-type reactivity (referencing it
        directly is what makes the calling cell — and this button's color —
        re-run on every keystroke, not just Enter/Check), and bundling it
        into :meth:`word_drill_widgets` would make *that* cell depend on it
        too, rebuilding ``write_input`` from scratch on every keystroke and
        erasing whatever's typed so far.

        ``dia_reactive`` is ``write_input._ui`` (see :meth:`word_drill_widgets`).
        ``checked`` is the exact text most recently submitted via Check/Enter
        for the CURRENT word, or ``None``/``""`` if nothing's been checked
        yet for it — pass a state getter's current value (e.g.
        ``checked_state()``); :meth:`word_drill_form` keeps it in sync via
        its own ``get_checked``/``set_checked`` parameters.
        """
        live = (dia_reactive.value.get("value") or "").strip()
        dirty = bool(live) and live != (checked or "")
        return self._mo.ui.button(label=label, on_click=_INC, kind="warn" if dirty else "neutral")

    def word_drill_widgets(
        self,
        *,
        cv: "dict | None",
        remaining: "list | None",
        restore_entry: "dict | None" = None,
        history_len: int = 0,
        placeholder: "str | None" = None,
        label: "str | None" = None,
        lang: str = "ru",
        nav_icons: "bool | None" = None,
    ) -> tuple:
        """Create all widgets for a word-drill exercise.

        Returns ``(write_input, dia_reactive, check_btn, prev_btn, next_btn)``.
        Unpack in a single cell so marimo tracks ``dia_reactive`` and re-runs
        the display cell when Enter is pressed. ``lang`` (``ru``/``en``/``el``)
        sets the Next/Prev button text and the defaults for ``placeholder``
        and ``label`` (the Check button's text) — pass explicit strings only
        to override those defaults. ``cv``/``remaining`` are the already-called
        state values (see :meth:`word_drill_done`) — used only to derive
        whether the drill is finished, for the Next/Prev button labels. Use
        the same ``lang`` as the companion :meth:`word_drill_form` call.

        The returned ``check_btn`` is a plain (never "warn"-colored) button —
        pass ``nav_icons=True`` for ◀/▶ Prev/Next (opt-in, default unchanged
        for existing callers); for a "warn"-on-dirty Check button too, ignore
        this ``check_btn`` and build one via :meth:`word_drill_check_button`
        in its own cell instead, then pass that to :meth:`word_drill_form`.
        """
        if nav_icons is None:
            nav_icons = self._cfg.nav_icons
        mo = self._mo
        if placeholder is None:
            placeholder = self.ui_label('write_placeholder', lang)
        if label is None:
            label = self.ui_label('check_label', lang)
        _ans = (restore_entry.get("answer") or "") if restore_entry else ""
        write_input = self.diacritics_text(placeholder=placeholder, value=_ans, lang=lang)
        dia = write_input._ui
        check_btn = mo.ui.button(label=label, on_click=_INC)
        _done = self.word_drill_done(cv, remaining)
        next_btn, prev_btn = self._make_nav_buttons(done=_done, history_len=history_len, lang=lang,
                                                     nav_icons=nav_icons)
        return write_input, dia, check_btn, prev_btn, next_btn

    def word_drill_display(
        self,
        cv: "dict | None",
        remaining: "list | None",
        score: dict,
        restore_entry: "dict | None",
        write_input: Any,
        dia_reactive: Any,
        check_btn: Any,
        prev_btn: Any,
        next_btn: Any,
        *,
        vocab: list,
        title: str = "",
        comment: str = "",
        meaning_key: str = "meaning",
        form_key: str = "form",
        lang: str = "ru",
        nav_icons: bool = False,
        checked: "str | None" = None,
        prev_disabled: bool = False,
        show_prev_when_done: bool = False,
        retry_btn: Any = None,
        total: "int | None" = None,
    ) -> Any:
        """Render the write-the-word drill UI with history navigation.

        The calling cell must reference ``dia_reactive`` directly so marimo
        re-runs it when ``enter_pressed`` changes.

        Args:
            cv:            Current word dict (``None`` = not started or done).
            remaining:     Remaining word list from state.
            score:         ``{"correct": int, "total": int}`` from state.
            restore_entry: ``{"answer": str, "correct": bool}`` when browsing
                           history, else ``None``.
            write_input:   Diacritics-text widget (from :meth:`diacritics_text`).
            dia_reactive:  ``write_input._ui`` — the underlying
                           ``mo.ui.anywidget`` that triggers cell re-runs.
            check_btn:     "Check" button.
            prev_btn:      "Prev" button.
            next_btn:      "Next" / "Again" button.
            vocab:         Full word list (for total-count display).
            title:         Markdown heading rendered above the comment.
            comment:       Optional note (use ``<br>`` for tight line breaks).
            meaning_key:   Key in each word dict used as the prompt.
            form_key:      Key in each word dict for the expected answer.
            lang:          UI language for the done-screen and progress line's
                           "correct" label (``ru``/``en``/``el``).
            nav_icons:     ``True`` renders ``[prev_btn, check_btn, next_btn]``
                           (Prev/Next flanking Check) instead of the default
                           ``[check_btn, prev_btn, next_btn]``, and hides
                           (rather than greys out) ``prev_btn`` when
                           ``prev_disabled`` marks it — matching
                           ``eee_footer``'s own ◀/▶ convention. A real
                           ``mo.ui.button`` has no readable ``.disabled``
                           after construction (only an internal frontend
                           arg), so the caller must say whether it was
                           actually built disabled — same boolean passed to
                           :meth:`word_drill_widgets`/``_make_nav_buttons``.
                           Opt-in, pair with the same ``nav_icons`` flag on
                           :meth:`word_drill_widgets`.
            prev_disabled: Whether ``prev_btn`` was built with
                           ``disabled=True`` — only affects rendering when
                           ``nav_icons`` is also ``True``.
            show_prev_when_done: ``True`` lets a finished drill still be
                           reviewed via Prev on the done screen, instead of
                           only offering restart — passes ``prev_btn``
                           through to the done-screen's own nav row (already
                           handles ``cv=None`` correctly: :meth:`_handle_prev`
                           and :meth:`_make_future_entry` don't assume a
                           current word). Opt-in; every existing caller keeps
                           today's restart-only done screen.
            checked:       The text the ✓/✗ feedback is for: the last Check or Enter on this word, else the
                           answer that Prev or Next restored. It shows only while the field holds that text.
                           :meth:`word_drill_form` always passes it.
                           ``None`` (a caller that does not track it): after any Enter or «Check» on this field,
                           the feedback follows the text.
            retry_btn:     "Errors" button to show on the done screen
                           (see :meth:`word_retry_button`); the caller passes
                           it only when a word was not passed.
            total:         Words in this round, for the progress line; ``None``
                           (default) shows ``len(vocab)``.
        """
        mo = self._mo
        _done = self.word_drill_done(cv, remaining)
        if _done:
            self._quiz_done_stop(score, lang, next_btn=next_btn,
                                 prev_btn=prev_btn if show_prev_when_done else None,
                                 retry_btn=retry_btn, title=title)
        _meaning = cv.get(meaning_key, "") if cv is not None else ""
        _typed = write_input.value.strip()
        _enter = dia_reactive.value.get("enter_pressed", 0)
        # the Enter count and the click count stay after their try, so only *checked* can say what was tried
        _just_checked = bool(check_btn.value or _enter) if checked is None else checked == _typed
        _check = _just_checked and _typed and cv is not None
        if _check:
            fb = self._feedback_md(mo, self._ci(_typed, {cv[form_key]}), _meaning, cv[form_key])
        elif restore_entry is not None and (checked is None or checked == _typed):
            fb = self._feedback_md(mo, restore_entry["correct"], _meaning, cv[form_key])
        else:
            fb = mo.md(f"*{_meaning}*") if _meaning else mo.md("")
        parts: list = []
        if title:
            parts.append(mo.md(title))
        if comment:
            parts.append(mo.md(comment))
        _corr = self.ui_label('quiz_progress_correct', lang)
        parts.append(mo.md(f"**{score['total'] + 1}** / {len(vocab) if total is None else total} — {_corr}: {score['correct']}"))
        if nav_icons:
            _row = self._icon_nav_row(prev_btn, next_btn, check_btn, prev_disabled=prev_disabled)
        else:
            _row = [check_btn, prev_btn, next_btn]
        return mo.vstack(parts + [
            fb,
            write_input,
            mo.hstack(_row, justify="start"),
        ])

    def _exercise_state_init(self, get_cv, get_remaining, get_score, get_restore,
                             get_history, get_future, set_cv, set_remaining, vocab: list,
                             set_score, set_history, set_future, set_restore):
        """Shared first-run/state-unpack step for :meth:`word_drill_form`,
        :meth:`word_quiz_form` and :meth:`_text_quiz_form`. On first run, or when a notebook has set
        ``remaining`` to ``None`` to start over (a new selection),
        shuffle-starts ``vocab`` and returns ``None`` -- the caller must
        return at once: the placeholder (``mo.md("*...*")``), or the "list is
        empty" text when ``vocab`` has no words. Otherwise
        returns the unpacked ``(cv, remaining, score, restore_entry,
        history, future)`` 6-tuple.

        A start also empties the score, answers and Prev history an earlier round left behind
        (a setter runs only for a state that holds something: each call re-runs the cells that read it).
        """
        remaining = get_remaining()
        if remaining is None:
            if vocab:
                self._shuffle_start(vocab, set_cv, set_remaining)
            self._clear_round_state(get_score, get_history, get_future, get_restore,
                                    set_score, set_history, set_future, set_restore)
            return None
        return get_cv(), remaining, get_score(), get_restore(), get_history(), get_future()

    @staticmethod
    def _clear_round_state(get_score, get_history, get_future, get_restore,
                           set_score, set_history, set_future, set_restore) -> None:
        """Empty what an earlier round left behind; a setter runs only for a state that holds something."""
        if get_score() != {"correct": 0, "total": 0}:  # also a miss noted before the first «Next»
            set_score({"correct": 0, "total": 0})
        if get_history():
            set_history([])
        if get_future():
            set_future([])
        if get_restore() is not None:
            set_restore(None)

    @staticmethod
    def _note_try(score: dict, set_score, cv: "dict | None", **marks) -> None:
        """Store *marks* and *cv* as a word with a miss (``None``: no miss); the score is set only on a change."""
        changes = {key: value for key, value in marks.items() if value != score.get(key)}
        if cv is not None and cv not in score.get("missed", ()):
            changes["missed"] = [*score.get("missed", ()), cv]
        if changes:
            set_score({**score, **changes})

    def _under_title(self, title: str, widget: Any) -> Any:
        """*widget* under the exercise title, for a screen that shows no question."""
        return self._mo.vstack([self._mo.md(title), widget]) if title else widget

    def _empty_list(self, title: str, lang: str, key: str = "list_empty_label") -> Any:
        """The screen of an exercise without items: the *key* label under the title."""
        return self._under_title(title, self._mo.md(self.ui_label(key, lang)))

    @staticmethod
    def _moved_score(score: dict, correct: bool, step: int) -> dict:
        """*score* one word on (``step`` 1) or back (-1), without the marks of the field that is left."""
        kept = {key: value for key, value in score.items() if key not in ("seen", "tried")}
        return {**kept, "correct": score["correct"] + step * int(correct), "total": score["total"] + step}

    def _record_answer(self, cv: dict, answer: Any, is_correct: bool, history: list, score: dict,
                       set_history, set_score) -> None:
        """Append one answered word to history and bump score -- the one
        bookkeeping step every advance path of the word, typed, stanza and presence
        quizzes shares (normal advance or replaying through future).
        """
        is_correct = is_correct and cv not in score.get("missed", ())
        set_history(history + [{"word": cv, "answer": answer, "correct": is_correct}])
        set_score(self._moved_score(score, is_correct, 1))

    def word_drill_form(
        self,
        get_cv, set_cv,
        get_remaining, set_remaining,
        get_score, set_score,
        get_restore, set_restore,
        get_history, set_history,
        get_future, set_future,
        write_input: Any,
        dia_reactive: Any,
        check_btn: Any,
        prev_btn: Any,
        next_btn: Any,
        *,
        vocab: list,
        title: str = "",
        comment: str = "",
        meaning_key: str = "meaning",
        form_key: str = "form",
        lang: str = "ru",
        get_checked=None, set_checked=None,
        nav_icons: "bool | None" = None,
        show_prev_when_done: "bool | None" = None,
        retry_btn: Any = None,
    ) -> Any:
        """Unified word-drill: initialization, navigation, and display in one call.

        Replaces the separate init cell, handler cell, and display cell with a
        single function call. Place after the state cell and widget cell.

        Pass ``mo.state`` getter/setter pairs directly — getters are called
        internally so marimo tracks the reactive dependencies.

        Args:
            get_cv / set_cv: state pair for the current word dict.
            get_remaining / set_remaining: state pair for remaining word list.
                  A notebook starts the quiz again (a new selection) by setting it
                  to ``None``: the form then also clears the score, the answers and
                  the Prev history of the earlier round.
            get_score / set_score: state pair for ``{"correct": int, "total": int}``.
            get_restore / set_restore: state pair for history-review entry.
            get_history / set_history: state pair for the answered-words stack.
            get_future / set_future: state pair for forward-navigation stack.
            write_input: Diacritics-text widget (from :meth:`word_drill_widgets`).
            dia_reactive: ``write_input._ui`` — tracks Enter key presses.
            check_btn: "Check" button — pass a :meth:`word_drill_check_button`
                       result (built in its own cell) for "warn"-on-dirty
                       coloring, or :meth:`word_drill_widgets`'s plain one.
            prev_btn: "Prev" button.
            next_btn: "Next" / "Again" button.
            vocab: Full word list; used for restart shuffle and total count.
                  An empty list gives a "list is empty" text in place of the exercise.
            title: Markdown heading rendered above the exercise.
            comment: Optional note (use ``<br>`` for tight line breaks).
            meaning_key: Key in each word dict used as the prompt.
            form_key: Key in each word dict for the expected answer.
            lang: UI language for the done-screen and progress line's "correct"
                  label (``ru``/``en``/``el``).
            get_checked / set_checked: optional state pair tracking the exact
                  text most recently submitted via Check/Enter for the current
                  word — pass alongside a :meth:`word_drill_check_button` as
                  ``check_btn`` so its "warn" color has something to compare
                  the live input against. Kept in sync with ``restore_entry``
                  at every word transition (reset together, restored
                  together) so it always reflects "what was checked for the
                  word currently on screen." Both default ``None`` (no-op)
                  for existing callers that only use the plain check button.
            nav_icons: ``True`` renders ◀/▶ triangles flanking Check instead
                  of the default Check/Prev/Next text-labeled row — pass the
                  same flag to :meth:`word_drill_widgets`. Opt-in, default
                  unchanged.
            show_prev_when_done: ``True`` lets Prev keep working on the done
                  screen (review past answers instead of only restarting).
                  Opt-in — see :meth:`word_drill_display`'s own parameter of
                  the same name for what it does and why it's safe.
            retry_btn: optional "Errors" button from :meth:`word_retry_button`
                  (built in its own cell). On the done screen it appears when a
                  word was not passed (a wrong «Check» or Enter, or a skip), and a
                  click starts a round over just those words; the progress line
                  then counts that round's words.
        """
        if nav_icons is None:
            nav_icons = self._cfg.nav_icons
        if show_prev_when_done is None:
            show_prev_when_done = self._cfg.show_prev_when_done
        mo = self._mo
        _state = self._exercise_state_init(get_cv, get_remaining, get_score, get_restore,
                                           get_history, get_future, set_cv, set_remaining, vocab,
                                           set_score, set_history, set_future, set_restore)
        if _state is None:
            return mo.md("*...*") if vocab else self._empty_list(title, lang)
        cv, remaining, score, restore_entry, history, future = _state

        def _set_checked(value: "str | None") -> None:
            if set_checked is not None:
                set_checked(value)

        def _advance(typed: str, ok: bool) -> None:
            """Record this answer and move to the next word."""
            self._record_answer(cv, typed, ok, history, score, set_history, set_score)
            set_cv(remaining[0] if remaining else None)
            set_remaining(remaining[1:] if remaining else [])
            set_restore(None)
            _set_checked(None)

        # A try is a higher Enter or «Check» count: both stay on later runs; a lower one means a widget made again.
        _counts = (dia_reactive.value.get("enter_pressed", 0), check_btn.value or 0)
        _seen = score.get("seen", (0, 0))
        # the ✓/✗ feedback is for one text: the last try, else the answer that Prev or Next restored
        _tried = score.get("tried", (restore_entry or {}).get("answer") or "")
        if cv is not None and (_counts[0] > _seen[0] or _counts[1] > _seen[1]):
            _typed = _tried = write_input.value.strip()
            if not future:  # browsing forward: feedback only, as the «Next» path records the answer
                if get_checked is None or get_checked() != _typed:  # a set re-runs the cells that read it
                    _set_checked(_typed)
                if _typed and self._ci(_typed, {cv[form_key]}):
                    _advance(_typed, True)
                    return mo.md("*...*")
            _miss = cv if _typed and retry_btn is not None and not future else None
            self._note_try(score, set_score, _miss, seen=_counts, tried=_typed)
        elif _counts != _seen:
            set_score({**score, "seen": _counts})

        # Handle Next button
        if next_btn.value:
            if cv is None:  # restart after done
                self._restart_quiz(vocab, set_cv, set_remaining,
                                    set_score, set_history, set_future, set_restore)
                _set_checked(None)
            elif future:  # forward through history
                _re = restore_entry
                _next = future[0]
                _ans = (write_input.value.strip() or (_re.get("answer") or "")) if _re else write_input.value.strip()
                _ok = self._ci(_ans, {cv[form_key]}) if _ans else False
                self._record_answer(cv, _ans, _ok, history, score, set_history, set_score)
                set_future(future[1:])
                set_cv(_next["word"])
                set_restore(
                    {"answer": _next["answer"], "correct": _next["correct"]}
                    if _next["correct"] is not None else None
                )
                _set_checked(_next["answer"] if _next["correct"] is not None else None)
            else:  # normal advance
                _typed = write_input.value.strip()
                _advance(_typed, self._ci(_typed, {cv[form_key]}))
            return mo.md("*...*")

        # Handle Errors button -- done screen only: a new round over the words answered wrong
        _retry, _restarted = self._errors_round(history, retry_btn, self.word_drill_done(cv, remaining), set_cv,
                                                set_remaining, set_score, set_history, set_future, set_restore)
        if _restarted:
            _set_checked(None)
            return mo.md("*...*")

        # Handle Prev button
        if prev_btn.value:
            _result = self._handle_prev(cv, restore_entry, history, future, score,
                                        set_cv, set_history, set_future, set_score, set_restore, mo)
            if set_checked is not None:
                _restored = get_restore()
                _set_checked(_restored["answer"] if _restored else None)
            return _result

        return self.word_drill_display(
            cv, remaining, score, restore_entry,
            write_input, dia_reactive, check_btn, prev_btn, next_btn,
            vocab=vocab, title=title, comment=comment,
            meaning_key=meaning_key, form_key=form_key, lang=lang,
            nav_icons=nav_icons,
            checked=_tried,
            prev_disabled=len(history) == 0,
            show_prev_when_done=show_prev_when_done,
            retry_btn=_retry,
            total=self._round_size(cv, remaining, history, future) if retry_btn is not None else None,
        )

    # ------------------------------------------------------- word-form quiz

    def _get_meaning(self, word: dict, lang: str) -> str:
        """Extract the right-language meaning from a word dict."""
        return word.get(
            "meaning" if lang == "ru" else f"meaning_{lang}",
            word.get("meaning", ""),
        )

    def _drill_done_content(self, message: str, *, score_line: "str | None" = None,
                            buttons: "list | None" = None) -> Any:
        """Build the standard done-screen: a success callout with
        ``message``, an optional ``score_line``, and a button row built
        from ``buttons`` — pass exactly the widgets that should render,
        already filtered by the caller (e.g. ``None`` in place of a
        button that shouldn't appear this time, such as a hidden Prev
        with no history — same convention as :meth:`_icon_nav_row`).
        Rendered bare if exactly one button survives filtering, hstacked
        (``justify="start"``) if more than one, omitted entirely if none.

        Shared by every quiz/drill family's done-screen:
        :meth:`_quiz_done_stop` wraps this in ``mo.stop`` for
        word_drill_display/word_quiz_form/stanza_match_form/
        translation_presence_form (a "Correct: X/Y" ``score_line``);
        :meth:`_paradigm_drill_form` returns it directly instead (an
        optional "❌ N/M" mistake-count ``score_line``) since its own
        done-check is already the function's first early-return, not a
        mid-function halt — no ``mo.stop`` needed there.
        """
        mo = self._mo
        content = [mo.callout(mo.md(message), kind="success")]
        if score_line:
            content.append(mo.md(score_line))
        _btns = [b for b in (buttons or []) if b is not None]
        if len(_btns) == 1:
            content.append(_btns[0])
        elif _btns:
            content.append(mo.hstack(_btns, justify="start"))
        return mo.vstack(content)

    def _quiz_done_stop(self, score_dict: dict, lang: str, *, next_btn: Any = None,
                        prev_btn: Any = None, retry_btn: Any = None, title: str = "") -> None:
        """Call mo.stop with the standard done-screen (shared by all quiz/drill types).

        next_btn: optional restart button embedded in the done-screen vstack
        (word_drill_display/word_quiz_form pass their own; word_quiz_feedback's
        caller renders next_btn separately, so it stays out of the callout there).
        prev_btn: optional — lets a finished quiz still be reviewed via Prev
        instead of only restart. Omitted by every existing caller (``None``),
        so the done-screen shape is unchanged unless a caller opts in (see
        word_drill_display's ``show_prev_when_done``). Only rendered — and
        only as an hstack alongside next_btn — when *both* are given (a lone
        prev_btn with no next_btn renders neither, via
        :meth:`_drill_done_content`'s own None-filtering) — a caller passing
        just next_btn (everyone today) keeps the exact same single-bare-widget
        shape as before this parameter existed.
        retry_btn: optional "Errors" button (see :meth:`word_retry_button`),
        shown after next_btn; callers pass it only when something was wrong.
        """
        _done_msg = self.ui_label('quiz_done_message', lang).format(btn=self.ui_label('nav_again_label', lang))
        _score_line = f"{self.ui_label('quiz_correct_label', lang)} **{score_dict['correct']}** / **{score_dict['total']}**"
        _prev = prev_btn if next_btn is not None else None
        _screen = self._drill_done_content(_done_msg, score_line=_score_line, buttons=[_prev, next_btn, retry_btn])
        self._mo.stop(True, self._under_title(title, _screen))

    def word_quiz_question(
        self,
        word: "dict | None",
        all_words: "list[dict]",
        lang: str,
        rng: Any,
        *,
        initial_value: "str | None" = None,
    ) -> "tuple":
        """Build a radio-button question for a word-form quiz (Odyssey-style).

        Args:
            word:      Current word dict from state (cv()); None when quiz not started.
            all_words: Word list the wrong answers come from: up to 3 forms, drawn
                       per word and the same on every call. A form that the typed
                       check accepts for the word, or that has the same meaning and
                       context, is left out.
            lang:      UI language (``"ru"``, ``"en"``, or ``"el"``).
            rng:       The ``random`` module from the calling cell; orders the options.

        Returns ``(answer_radio, word)``.  Calls ``mo.stop`` when *word* is None
        so the cell halts cleanly.

        Required word dict key: ``"form"``. Optional: ``"context"`` (shown
        alongside the meaning when present — absent for flat vocab from
        :meth:`load_vocab_tsv`), ``"meaning"``/``"meaning_en"``/``"meaning_el"``.
        """
        mo = self._mo
        if word is None:
            mo.stop(True, mo.md(""))

        _meaning = self._get_meaning(word, lang)
        _ctx = word.get("context", "")
        # Never a second right answer: no form the typed check accepts, and none shown with the same meaning and context.
        _right = {q["form"] for q in all_words
                  if self._ci(q["form"], {word["form"]}) or (self._get_meaning(q, lang), q.get("context", "")) == (_meaning, _ctx)}
        _pool = sorted({q["form"] for q in all_words} - _right - {word["form"]})
        # Seeded by the word, not drawn with rng: Prev builds the radio again, and the old answer must still be an option.
        _wrong = _random.Random(word["form"]).sample(_pool, min(3, len(_pool)))
        choices = sorted([word["form"], *_wrong], key=lambda x: rng.random())
        _ctx_part = f" — _{_ctx}_" if _ctx else ""
        _kw = {"value": initial_value} if initial_value is not None and initial_value in choices else {}
        radio = mo.ui.radio(
            options=choices,
            label=f"«{_meaning}»{_ctx_part}\n\n{self.ui_label('quiz_form_label', lang)}",
            **_kw,
        )
        return radio, word

    def word_quiz_feedback(
        self,
        w: "dict | None",
        answer_value: "str | None",
        score_dict: dict,
        lang: str,
        *,
        build_paradigm_table: "Any | None" = None,
    ) -> Any:
        """Build feedback for a word-form quiz answer.

        Args:
            w:                     Current word dict; None when all words exhausted.
            answer_value:          Selected radio value; None if not yet answered.
            score_dict:            ``{"correct": int, "total": int}`` from score state.
            lang:                  UI language (``"ru"``, ``"en"``, or ``"el"``).
            build_paradigm_table:  Optional ``(word_dict, lang=lang) -> str | None``
                                   returning an HTML paradigm table string.

        Returns a marimo element.  Calls ``mo.stop`` with a done-screen when *w*
        is None and at least one card has been answered.

        ``w["form"]`` is the surface form being tested; ``w["lemma"]`` is the
        dictionary/citation form used for lookup and paradigm generation. For
        flat vocab (:meth:`load_vocab_tsv`), ``lemma`` is absent and falls back
        to ``form`` here. For inflected-text vocab, ``lemma`` may legitimately
        differ (e.g. surface form ``ἔγνω`` from lemma ``γιγνώσκω``) — that's
        when the "form → lemma" feedback line is shown instead of just "form".
        """
        mo = self._mo

        if w is None:
            if score_dict.get("total", 0) > 0:
                self._quiz_done_stop(score_dict, lang)
            return mo.md("")

        if answer_value is None:
            return mo.md("")

        _pos = w.get("pos", "")
        pos_lbl = self.ui_label(f"quiz_pos_{_pos}", lang) if _pos in ("noun", "verb", "adj", "adv") else _pos
        gram_lbl  = w.get("grammar_label") or fmt_ud_feats(w.get("grammar", ""), lang)
        gram_line = " · ".join(filter(None, [pos_lbl, gram_lbl]))

        form = w["form"]
        lemma = _lemma_of(w, form)
        word_info = f"**{form}**" if form == lemma else f"**{form}** → **{lemma}**"
        correct = answer_value == form

        if correct:
            tbl = mo.md("")
            if build_paradigm_table is not None:
                html, err = self._render_table_or_error(build_paradigm_table, w, lang)
                tbl = mo.md(f"_{err}_") if err else (mo.Html(html) if html else mo.md(""))
            return mo.callout(
                mo.vstack([
                    mo.md(self.ui_label('quiz_right_mark', lang)),
                    mo.md(f"{word_info} · {gram_line}"),
                    tbl,
                ]),
                kind="success",
            )
        return mo.callout(
            mo.vstack([
                mo.md(f"{self.ui_label('quiz_wrong_mark', lang)} **{form}**"),
                mo.md(f"{word_info} · {gram_line}"),
            ]),
            kind="danger",
        )

    def word_quiz_widgets(
        self,
        *,
        cv: "dict | None",
        remaining: "list | None",
        vocab: list,
        restore_entry: "dict | None" = None,
        history_len: int = 0,
        lang: str = "ru",
        nav_icons: "bool | None" = None,
    ) -> tuple:
        """Create widgets for a multiple-choice word-quiz exercise.

        Returns ``(answer_radio, next_btn, prev_btn)``.
        Unpack in a single cell so marimo tracks ``answer_radio`` and re-runs
        the form cell when the user selects an option. ``lang`` sets the
        radio's own label text (``ru``/``en``/``el``) — pass the same value
        given to the companion :meth:`word_quiz_form` call. ``remaining`` is
        the already-called state value (see :meth:`word_drill_done`) — used
        only alongside ``cv`` to derive whether the quiz is finished, for the
        Next/Prev button labels. ``nav_icons=True`` renders bare ◀/▶ (and
        "↺" once done) instead of localized text — same flag as
        :meth:`word_drill_widgets`, pass the same value to the companion
        :meth:`word_quiz_form` call so Prev also hides (rather than greys
        out) at the start of history. Opt-in, default unchanged.
        """
        if nav_icons is None:
            nav_icons = self._cfg.nav_icons
        if cv is None:
            answer_radio = self._mo.ui.radio(options=[""])
        else:
            _restore = restore_entry.get("answer") if restore_entry else None
            answer_radio, _ = self.word_quiz_question(cv, vocab, lang, _random, initial_value=_restore)
        _done = self.word_drill_done(cv, remaining)
        next_btn, prev_btn = self._make_nav_buttons(done=_done, history_len=history_len, lang=lang,
                                                     nav_icons=nav_icons)
        return answer_radio, next_btn, prev_btn

    def word_quiz_form(
        self,
        get_cv, set_cv,
        get_remaining, set_remaining,
        get_score, set_score,
        get_restore, set_restore,
        get_history, set_history,
        get_future, set_future,
        answer_radio: Any,
        next_btn: Any,
        prev_btn: Any,
        *,
        vocab: list,
        title: str = "",
        meaning_key: str = "meaning",
        form_key: str = "form",
        lang: str = "ru",
        build_paradigm_table: "Any | None" = None,
        renew_btn: "Any | None" = None,
        nav_icons: "bool | None" = None,
        show_prev_when_done: "bool | None" = None,
        retry_btn: "Any | None" = None,
    ) -> Any:
        """Unified multiple-choice quiz: initialization, navigation, and display.

        Companion to :meth:`word_quiz_widgets`.  Place in the cell after the
        state and widget cells.

        Feedback appears immediately when the user selects a radio option;
        clicking "Next" always advances to the next word, whether or not a
        selection was made -- an unanswered question just scores wrong
        (``answer_radio.value is None`` never equals ``cv[form_key]``),
        matching :meth:`word_drill_form`'s own blank-submit skip.

        Args:
            get_cv / set_cv: state pair for the current word dict.
            get_remaining / set_remaining: state pair for remaining word list.
                  A notebook starts the quiz again (a new selection) by setting it
                  to ``None``: the form then also clears the score, the answers and
                  the Prev history of the earlier round.
            get_score / set_score: state pair for ``{"correct": int, "total": int}``.
            get_restore / set_restore: state pair for history-review entry.
            get_history / set_history: state pair for the answered-words stack.
            get_future / set_future: state pair for forward-navigation stack.
            answer_radio: ``mo.ui.radio`` from :meth:`word_quiz_widgets`.
            next_btn: "Next" / "Again" button.
            prev_btn: "Prev" button.
            vocab: Full word list; used for restart shuffle and total count.
                  An empty list gives a "list is empty" text in place of the exercise.
            title: Markdown heading with optional progress line.
            meaning_key: Key in each word dict used as the radio label prompt.
            form_key: Key in each word dict for the correct answer form.
            lang: UI language — passed to ``build_paradigm_table`` and used for
                  the progress line's "correct" label (``ru``/``en``/``el``).
            build_paradigm_table: Optional ``(word_dict, lang=lang) -> str | None``
                                   returning an HTML paradigm table. Shown under
                                   the feedback line, only on a correct answer.
            renew_btn: Optional extra button (e.g. "draw a new random set")
                       shown alongside prev/next — this function only renders
                       it, the caller's own cell wires what it does on click.
            nav_icons: Same flag as :meth:`word_drill_form` — pass the same
                       value given to the companion :meth:`word_quiz_widgets`
                       call. Hides (not just greys out) Prev at the start of
                       history, matching ``eee_footer``'s own ◀/▶ convention;
                       Next's "▶"-vs-"↺" (done) distinction already comes
                       from ``next_btn`` itself (built by
                       :meth:`word_quiz_widgets`), nothing extra needed here
                       for that part. Opt-in, default unchanged.
            show_prev_when_done: ``True`` lets a finished quiz still be
                       reviewed via Prev instead of only restarting —
                       see :meth:`word_drill_form`'s own parameter of the
                       same name for what it does and why it's safe.
            retry_btn: optional "Errors" button from :meth:`word_retry_button`
                       (built in its own cell). On the done screen it appears
                       when a word was not passed (a wrong pick, or none), and a click
                       starts a round over just those words; the progress line then
                       counts that round's words.
        """
        if nav_icons is None:
            nav_icons = self._cfg.nav_icons
        if show_prev_when_done is None:
            show_prev_when_done = self._cfg.show_prev_when_done
        mo = self._mo
        _state = self._exercise_state_init(get_cv, get_remaining, get_score, get_restore,
                                           get_history, get_future, set_cv, set_remaining, vocab,
                                           set_score, set_history, set_future, set_restore)
        if _state is None:
            return mo.md("*...*") if vocab else self._empty_list(title, lang)
        cv, remaining, score, restore_entry, history, future = _state

        _done = self.word_drill_done(cv, remaining)
        _ans = answer_radio.value

        # Handle Next button
        if next_btn.value:
            if cv is None:  # restart after done
                self._restart_quiz(vocab, set_cv, set_remaining,
                                    set_score, set_history, set_future, set_restore)
                return mo.md("*...*")
            elif future:  # forward through history
                _re = restore_entry
                _next = future[0]
                _a = _ans if _ans is not None else (_re.get("answer") if _re else None)
                _ok = (_a == cv[form_key]) if _a is not None else False
                self._record_answer(cv, _a, _ok, history, score, set_history, set_score)
                set_future(future[1:])
                set_cv(_next["word"])
                set_restore(
                    {"answer": _next["answer"], "correct": _next["correct"]}
                    if _next["correct"] is not None else None
                )
                return mo.md("*...*")
            else:
                # Normal advance -- no selection scores wrong and still
                # advances, matching word_drill_form's own blank-submit skip
                # (`_ans == cv[form_key]` is already correctly False when
                # _ans is None, nothing else needed).
                _ok = _ans == cv[form_key]
                self._record_answer(cv, _ans, _ok, history, score, set_history, set_score)
                set_cv(remaining[0] if remaining else None)
                set_remaining(remaining[1:] if remaining else [])
                set_restore(None)
                return mo.md("*...*")

        # Handle Errors button -- done screen only: a new round over the words answered wrong
        _retry, _restarted = self._errors_round(history, retry_btn, _done, set_cv, set_remaining,
                                                set_score, set_history, set_future, set_restore)
        if _restarted:
            return mo.md("*...*")

        # Handle Prev button
        if prev_btn.value:
            return self._handle_prev(cv, restore_entry, history, future, score,
                                     set_cv, set_history, set_future, set_score, set_restore, mo)

        # a wrong pick fails the word, also when the right one is picked before «Next»
        if retry_btn is not None and cv is not None and _ans is not None and _ans != cv[form_key]:
            self._note_try(score, set_score, cv)

        # Display
        if _done:
            self._quiz_done_stop(score, lang, next_btn=next_btn,
                                 prev_btn=prev_btn if show_prev_when_done else None,
                                 retry_btn=_retry, title=title)

        _fb_ans = _ans if _ans is not None else (restore_entry["answer"] if restore_entry else None)
        if _fb_ans is not None:
            _ok = _fb_ans == cv[form_key]
            fb = self._feedback_md(mo, _ok, cv[meaning_key], cv[form_key])
            if _ok and build_paradigm_table is not None:
                html, err = self._render_table_or_error(build_paradigm_table, cv, lang)
                if err:
                    fb = mo.vstack([fb, mo.md(f"_{err}_")])
                elif html:
                    fb = mo.vstack([fb, mo.Html(html)])
                else:
                    _lemma = _lemma_of(cv, cv[form_key])
                    _missing = self.ui_label('word_missing_in_paradigm', lang).format(word=cv[form_key], lemma=_lemma)
                    fb = mo.vstack([fb, mo.md(f"_{_missing}_")])
        else:
            fb = mo.md("")
        _pfx = f"{title}\n\n" if title else ""
        _corr = self.ui_label('quiz_progress_correct', lang)
        _total = self._round_size(cv, remaining, history, future) if retry_btn is not None else len(vocab)
        progress = mo.md(f"{_pfx}**{score['total'] + 1}** / {_total} — {_corr}: {score['correct']}")
        if nav_icons:
            # In icon mode Prev/Next must stay first/last even with
            # renew_btn present -- reorder only here; the default
            # (text-label) row below keeps its original order unchanged.
            _row = self._icon_nav_row(prev_btn, next_btn, renew_btn, prev_disabled=len(history) == 0)
            _nav_widgets = mo.hstack(_row, justify="start")
        else:
            _nav_widgets = self._nav_row(prev_btn, next_btn, renew_btn)
        return mo.vstack([progress, answer_radio, fb, _nav_widgets])

    # ------------------------------------------------------- stanza-match quiz (5a)

    @staticmethod
    def _translator_allowed(translator: str, valid_translators: "set[str] | None") -> bool:
        """True if *translator* passes an optional allow-list (``None`` = allow all).

        Shared by every ``valid_translators``-filtering call site in this
        class. Callers should pass *valid_translators* as a ``set`` (or
        ``None``), converted once up front rather than on each call, so
        repeated membership tests here stay O(1).
        """
        return valid_translators is None or translator in valid_translators

    def translator_multiselect(self, translators: "list[str]", lang: str, full_width: bool = False) -> Any:
        """Multi-select of *translators* for the two translation exercises, every one selected at the start.

        ``.value`` is the list of the chosen translator keys: pass it as *valid_translators* to
        :meth:`stanza_match_widgets` and :meth:`stanza_match_form` (with ``translator_choice=True``),
        to :meth:`build_translation_presence_items` and to :meth:`translation_presence_form`.
        A crib key (``interlinear_<lang>``) shows as its label; the label of the selector is
        in *lang*. *full_width* puts the label above the selector, for a narrow screen.
        """
        shown = {_translator_display_name(t): t for t in translators}
        return self._mo.ui.multiselect(options=shown, value=list(shown),
                                       label=self.ui_label('translators_selector_label', lang),
                                       full_width=full_width)

    def _stanza_match_pick_translation(self, stanza: dict,
                                        valid_translators: "list[str] | set[str] | None" = None
                                        ) -> "tuple[str, str] | None":
        """One non-placeholder ``(translator, text)`` pair for this stanza.

        Picked via a ref-seeded ``random.Random`` instance rather than always
        taking dict order's first entry, so across a set of stanzas attribution
        is a balanced mix of every translator available for each stanza,
        instead of always the same one (e.g. always "подстрочник", the
        translator that happens to sort first in every stanza's dict).

        *valid_translators*, when given, restricts candidates to that set
        (e.g. a caller may only want translators matching the current UI
        language). ``None`` allows every translator the stanza has.

        Still a pure function of *stanza* alone -- deterministic, so
        :meth:`stanza_match_widgets` and :meth:`stanza_match_form` agree
        without sharing state.
        """
        _valid = valid_translators if valid_translators is None else set(valid_translators)
        candidates = [(tr, txt) for tr, txt in stanza.get("translations", {}).items()
                      if txt and txt != "—" and self._translator_allowed(tr, _valid)]
        if not candidates:
            return None
        return _random.Random(stanza["ref"]).choice(candidates)

    @staticmethod
    def _blockquote_cite(text: str, attribution: str) -> str:
        """"> text\\n> — attribution" Markdown blockquote citation, shared by
        :meth:`_stanza_match_attribute_prompt` and :meth:`_presence_passage_md`.
        The text shows without margin-note stars and a crib key shows as its label."""
        return f"> {_without_note_stars(text)}\n> — {_translator_display_name(attribution)}"

    def _stanza_match_attribute_prompt(self, text: str, translator: "str | None") -> str:
        """Blockquote-cite a translation shown as the stanza-match prompt."""
        if not translator:
            return text
        return self._blockquote_cite(text, translator)

    @staticmethod
    def _stanza_match_attribute_option(text: str, translator: "str | None") -> str:
        """Inline-suffix a translation shown as a stanza-match answer option.
        Applied to every option (correct and distractors alike) so no
        option is singled out by having, or lacking, attribution. Like
        :meth:`_blockquote_cite`, it drops margin-note stars and shows a crib key as its label."""
        if not translator:
            return text
        return f"{_without_note_stars(text)} — {_translator_display_name(translator)}"

    def _stanza_match_prompt_and_correct(self, stanza: dict, direction: str,
                                          *, _picked: "tuple[str, str] | None" = ...,
                                          valid_translators: "list[str] | set[str] | None" = None
                                          ) -> "tuple[str, str]":
        """Pure ``(prompt, correct_answer)`` pair for one stanza + direction.

        No randomness: the same ``(stanza, direction, valid_translators)``
        always yields the same pair, so :meth:`stanza_match_widgets`
        (building the option list) and :meth:`stanza_match_form` (grading)
        independently agree on the correct answer without sharing any state
        — grading only ever needs this pair, never the distractor set.

        Whichever side is a translation is attributed to its translator:
        the prompt (blockquote-cited) in ``"tr_to_grc"``, the correct answer
        (inline-suffixed, matching :meth:`_stanza_match_round`'s distractor
        formatting) in ``"grc_to_tr"``.

        *valid_translators*: see :meth:`_stanza_match_pick_translation`.

        *_picked*: internal escape hatch for :meth:`_stanza_match_round`,
        which already needs :meth:`_stanza_match_pick_translation`'s raw
        result for its own veto logic and passes it here to avoid picking
        twice. Leave unset to have it computed here as usual.
        """
        grc_text = "\n".join(stanza["lines"])
        picked = (self._stanza_match_pick_translation(stanza, valid_translators)
                  if _picked is ... else _picked)
        translator, tr_text = picked if picked else (None, "")
        if direction == "grc_to_tr":
            return grc_text, self._stanza_match_attribute_option(tr_text, translator)
        return self._stanza_match_attribute_prompt(tr_text, translator), grc_text

    def _stanza_match_distractor_pool(self, stanza: dict, all_stanzas: "list[dict]",
                                       direction: str,
                                       valid_translators: "list[str] | set[str] | None" = None
                                       ) -> "list[tuple[str, str | None, str]]":
        """``(ref, translator, candidate_text)`` triples from OTHER stanzas,
        answer-side of *direction* (their translations for ``grc_to_tr`` --
        *translator* is that candidate's own, since distractors are pooled
        across every translator, not just each stanza's picked one; their
        Greek text for ``tr_to_grc``, *translator* always ``None``).

        *valid_translators* filters the ``grc_to_tr`` pool the same way as
        :meth:`_stanza_match_pick_translation`; irrelevant to ``tr_to_grc``,
        whose candidates are translator-agnostic Greek text."""
        others = [s for s in all_stanzas if s["ref"] != stanza["ref"]]
        if direction == "grc_to_tr":
            _valid = valid_translators if valid_translators is None else set(valid_translators)
            return [(s["ref"], tr, txt) for s in others
                    for tr, txt in s.get("translations", {}).items()
                    if txt and txt != "—" and self._translator_allowed(tr, _valid)]
        return [(s["ref"], None, "\n".join(s["lines"])) for s in others]

    def _stanza_match_round(self, stanza: dict, all_stanzas: "list[dict]", direction: str,
                             rng: Any, *, n_options: int = 3,
                             valid_translators: "list[str] | set[str] | None" = None) -> dict:
        """Build one stanza-match round for display: a prompt + n_options
        candidate texts (1 correct + distractors from OTHER stanzas).

        In ``"grc_to_tr"``, each distractor is drawn from a different
        translator than the correct answer's (and than each other), so a
        round with as many options as live translators shows every
        translator exactly once instead of favoring whichever translator
        happens to be listed first across the other stanzas.

        *valid_translators*: see :meth:`_stanza_match_pick_translation`.

        Returns ``{"prompt": str, "options": list[str], "correct": str}``.
        Used by :meth:`stanza_match_question` only — grading in
        :meth:`stanza_match_form` uses :meth:`_stanza_match_prompt_and_correct`
        directly and never needs the distractor set.
        """
        picked = self._stanza_match_pick_translation(stanza, valid_translators)
        prompt, correct = self._stanza_match_prompt_and_correct(stanza, direction, _picked=picked)
        pool = self._stanza_match_distractor_pool(stanza, all_stanzas, direction, valid_translators)

        def _norm(t: str) -> str:
            return " ".join(t.split()).strip().lower()

        if direction == "grc_to_tr":
            # correct is already translator-attributed; dedup and length-
            # bucketing below compare against the pool's still-unattributed
            # candidates, so they need the raw text, not the display form.
            _raw_correct, _correct_translator = (picked[1], picked[0]) if picked else ("", None)
            _correct_norm = _norm(_raw_correct)
            _lo, _hi = len(_raw_correct) * 0.5, len(_raw_correct) * 1.8

            # One distractor per OTHER translator (never the correct answer's
            # own), so every option in the round is attributed to a
            # different translator instead of collapsing onto whichever
            # translator happens to dominate the other stanzas.
            by_translator: "dict[str, list[str]]" = {}
            for _ref, translator, txt in pool:
                if translator == _correct_translator or _norm(txt) == _correct_norm:
                    continue
                by_translator.setdefault(translator, []).append(txt)

            other_translators = list(by_translator)
            rng.shuffle(other_translators)
            distractors = []
            for translator in other_translators[:n_options - 1]:
                cands = by_translator[translator]
                # Length-normalize within this translator's own candidates;
                # fall back to the untrimmed set only if none are comparable.
                bucketed = [c for c in cands if _lo <= len(c) <= _hi] or cands
                distractors.append(self._stanza_match_attribute_option(rng.choice(bucketed), translator))
        else:
            # Options are plain Greek text (translator-agnostic) -- dedup by
            # stanza ref so no two options are drawn from the same stanza.
            _correct_norm = _norm(correct)
            _lo, _hi = len(correct) * 0.5, len(correct) * 1.8
            seen_refs, candidates = set(), []
            for ref, _translator, txt in pool:
                if ref in seen_refs or _norm(txt) == _correct_norm:
                    continue
                seen_refs.add(ref)
                candidates.append(txt)
            bucketed = [c for c in candidates if _lo <= len(c) <= _hi] or candidates
            distractors = rng.sample(bucketed, min(n_options - 1, len(bucketed)))

        options = [correct] + distractors
        rng.shuffle(options)
        return {"prompt": prompt, "options": options, "correct": correct}

    def stanza_match_question(self, stanza: "dict | None", all_stanzas: "list[dict]",
                               direction: str, lang: str, rng: Any, *, n_options: int = 3,
                               initial_value: "str | None" = None,
                               valid_translators: "list[str] | set[str] | None" = None) -> tuple:
        """Build a radio-button question for one stanza-match round.

        *valid_translators*: see :meth:`_stanza_match_pick_translation`.

        Returns ``(radio, stanza)``. Calls ``mo.stop`` when *stanza* is
        None so the cell halts cleanly without raising.
        """
        mo = self._mo
        if stanza is None:
            mo.stop(True, mo.md(""))
        round_ = self._stanza_match_round(stanza, all_stanzas, direction, rng, n_options=n_options,
                                           valid_translators=valid_translators)
        _kw = {"value": initial_value} if initial_value is not None and initial_value in round_["options"] else {}
        radio = mo.ui.radio(
            options=round_["options"],
            label=f"{round_['prompt']}\n\n{self.ui_label(f'stanza_match_{direction}', lang) if direction in ('grc_to_tr', 'tr_to_grc') else ''}",
            **_kw,
        )
        return radio, stanza

    def stanza_match_widgets(self, *, cv: "dict | None", remaining: "list | None",
                              stanzas: "list[dict]",
                              direction: str = "grc_to_tr", n_options: int = 3,
                              restore_entry: "dict | None" = None,
                              history_len: int = 0, lang: str = "ru",
                              valid_translators: "list[str] | set[str] | None" = None) -> tuple:
        """Create widgets for a stanza↔translation matching exercise.

        *valid_translators*: see :meth:`_stanza_match_pick_translation`.

        Returns ``(choice_radio, next_btn, prev_btn)``. Unpack in a single
        cell so marimo tracks ``choice_radio`` and re-runs the companion
        :meth:`stanza_match_form` cell on selection. ``remaining`` is the
        already-called state value (see :meth:`word_drill_done`) — used only
        alongside ``cv`` to derive whether the exercise is finished, for the
        Next/Prev button labels.
        """
        if cv is None:
            choice_radio = self._mo.ui.radio(options=[""])
        else:
            _restore = restore_entry.get("answer") if restore_entry else None
            choice_radio, _ = self.stanza_match_question(
                cv, stanzas, direction, lang, _random, n_options=n_options, initial_value=_restore,
                valid_translators=valid_translators,
            )
        _done = self.word_drill_done(cv, remaining)
        next_btn, prev_btn = self._make_nav_buttons(done=_done, history_len=history_len, lang=lang)
        return choice_radio, next_btn, prev_btn

    def stanza_match_form(
        self,
        get_cv, set_cv,
        get_remaining, set_remaining,
        get_score, set_score,
        get_restore, set_restore,
        get_history, set_history,
        get_future, set_future,
        choice_radio: Any,
        next_btn: Any,
        prev_btn: Any,
        *,
        stanzas: "list[dict]",
        direction: str = "grc_to_tr",
        title: str = "",
        lang: str = "ru",
        renew_btn: "Any | None" = None,
        valid_translators: "list[str] | set[str] | None" = None,
        retry_btn: "Any | None" = None,
        translator_choice: bool = False,
    ) -> Any:
        """Standalone stanza↔translation matcher: initialization, navigation, display.

        Companion to :meth:`stanza_match_widgets`. Place in the cell after the
        state and widget cells — mirrors :meth:`word_quiz_form`'s shape, with
        ``stanzas`` standing in for ``vocab`` and a stanza dict standing in
        for a word dict. ``direction`` picks the prompt/answer side:
        ``"grc_to_tr"`` shows the Greek stanza and asks for the matching
        translation; ``"tr_to_grc"`` shows a translation and asks for the
        matching Greek stanza. An empty ``stanzas`` list gives a "list is empty"
        text in place of the exercise. Grading uses
        :meth:`_stanza_match_prompt_and_correct` — a pure function of the
        current stanza, so it always agrees with the options
        :meth:`stanza_match_widgets` built, without recomputing them.
        ``renew_btn``, if given, renders alongside prev/next (see
        :meth:`word_quiz_form`). *valid_translators* must match whatever
        :meth:`stanza_match_widgets` was called with, so grading agrees with
        the options actually shown — see :meth:`_stanza_match_pick_translation`.
        ``retry_btn``: see :meth:`word_retry_button`. With ``title=``, the done
        screen, the empty list and the warning keep that heading.

        ``translator_choice=True``: *valid_translators* is what a learner chose
        (see :meth:`translator_multiselect`), and fewer than 2 translators give
        a warning in place of the exercise, with no state started or changed.
        """
        mo = self._mo
        if translator_choice and valid_translators is not None and len(valid_translators) < 2:
            return self._under_title(title, mo.callout(mo.md(self.ui_label('stanza_match_min_translators', lang)), kind="warn"))

        def _correct_of(item: dict) -> str:
            return self._stanza_match_prompt_and_correct(item, direction, valid_translators=valid_translators)[1]

        return self._text_quiz_form(
            get_cv, set_cv, get_remaining, set_remaining, get_score, set_score, get_restore, set_restore,
            get_history, set_history, get_future, set_future, choice_radio, next_btn, prev_btn,
            items=stanzas, correct_of=_correct_of, empty_key="list_empty_label", title=title, lang=lang, retry_btn=retry_btn,
            layout=lambda cv, progress, fb: mo.vstack([progress, choice_radio, fb, self._nav_row(prev_btn, next_btn, renew_btn)]),
        )

    # ------------------------------------------------------- translation-presence quiz (5b)

    def _read_presence_rows(self, tsv_path: Any) -> "list[list[str]]":
        """Raw ``[lemma, form, stanza_ref, translator, reflected]`` rows from
        *tsv_path*.

        A "#"-prefixed lemma (commented-out / removed-word row) is returned as-is,
        prefix included — callers decide whether to keep or drop it. Missing file
        returns an empty list.
        """
        from pathlib import Path
        path = Path(tsv_path)
        if not path.exists():
            return []
        rows = []
        for line in path.read_text(encoding="utf-8").splitlines()[1:]:  # skip header
            if not line.strip():
                continue
            parts = line.split("\t")
            if len(parts) < 5:
                continue
            rows.append(parts[:5])
        return rows

    def stanza_word_occurrences(self, form: str, stanzas: "list[dict]") -> "list[str]":
        """Refs of every stanza in *stanzas* where *form* actually occurs as a
        whole word token.

        Ground truth from the poem text itself — word-boundary-safe via
        :func:`norm_grc_surface` (the same normalization the clickable-text
        widget's tokenizer uses), not a substring check. A form used in several
        different stanzas is found in all of them; a form that's merely a
        textual prefix of a longer word (e.g. ``"θεά"`` vs ``"θεάων"``) is not
        mistaken for an occurrence, since both sides are normalized *whole
        tokens*, never compared as substrings.
        """
        key = norm_grc_surface(form)
        refs = []
        for s in stanzas:
            tokens = " ".join(s["lines"]).split()
            if any(norm_grc_surface(t) == key for t in tokens):
                refs.append(s["ref"])
        return refs

    def sync_translation_presence_tsv(self, vocab: "list[dict]", translators: "list[str]",
                                       stanzas: "list[dict]", tsv_path: Any) -> None:
        """UPSERT the per-lesson translation-presence answer key at *tsv_path*.

        One row per (word, stanza it actually occurs in, translator) — a word
        used in several stanzas gets one independently-reviewable row per
        occurrence (see :meth:`stanza_word_occurrences`), not a single row
        covering only wherever a hand-authored position label happened to
        point.

        Never overwrites a teacher's ``reflected`` edit. On (re)run:

        - Existing ``(lemma, form, stanza_ref, translator)`` rows are kept
          exactly as read — same ``reflected`` value, same position.
        - New rows for occurrences not already present are appended with
          ``reflected=""`` (unreviewed starter row).
        - Rows whose word no longer exists in ``vocab``, or whose recorded
          occurrence no longer matches the current poem text, are
          comment-prefixed (``"#lemma"``) rather than deleted, preserving any
          teacher edit; a previously-commented row is un-commented if its
          occurrence reappears.
        - A missing file degenerates to "emit every starter row" — safe to call
          unconditionally when scaffolding a new lesson.
        """
        from pathlib import Path

        rows = self._read_presence_rows(tsv_path)

        def _bare(lemma):
            return lemma[1:] if lemma.startswith("#") else lemma

        # Computed once per distinct form and reused below — stanza_word_occurrences
        # is a pure function of (form, stanzas), so the two vocab passes below would
        # otherwise re-tokenize and re-normalize every stanza twice per word.
        occurrences = {w.get("form", ""): self.stanza_word_occurrences(w.get("form", ""), stanzas)
                       for w in vocab}

        valid_keys = set()
        for w in vocab:
            lemma = w.get("lemma") or w.get("form", "")
            form = w.get("form", "")
            for ref in occurrences[form]:
                valid_keys.add((lemma, form, ref))

        seen, out = set(), []
        for lemma, form, ref, translator, reflected in rows:
            bare = _bare(lemma)
            key = (bare, form, ref, translator)
            seen.add(key)
            in_valid = (bare, form, ref) in valid_keys
            commented = lemma.startswith("#")
            if in_valid and commented:
                out.append([bare, form, ref, translator, reflected])
            elif not in_valid and not commented:
                out.append([f"#{lemma}", form, ref, translator, reflected])
            else:
                out.append([lemma, form, ref, translator, reflected])

        for w in vocab:
            lemma = w.get("lemma") or w.get("form", "")
            form = w.get("form", "")
            for ref in occurrences[form]:
                for translator in translators:
                    key = (lemma, form, ref, translator)
                    if key not in seen:
                        out.append([lemma, form, ref, translator, ""])
                        seen.add(key)

        text = "\t".join(["lemma", "form", "stanza_ref", "translator", "reflected"]) + "\n"
        text += "".join("\t".join(r) + "\n" for r in out)
        path = Path(tsv_path)
        if path.exists() and path.read_text(encoding="utf-8") == text:
            return
        # write_text truncates first: a second page reading in that moment sees an empty file, takes it for a missing one and writes starter rows over the reviewed values
        tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)

    def read_translation_presence_tsv(self, tsv_path: Any) -> "list[dict]":
        """Load translation_presence.tsv, dropping comment-prefixed (removed-word) rows.

        Returns ``{lemma, form, stanza_ref, translator, reflected}`` dicts,
        unreviewed rows included (``reflected == ""``) — pass through
        :meth:`build_translation_presence_items` to get gradable quiz items.
        """
        rows = self._read_presence_rows(tsv_path)
        return [
            {"lemma": lemma, "form": form, "stanza_ref": ref, "translator": translator,
             "reflected": reflected}
            for lemma, form, ref, translator, reflected in rows
            if not lemma.startswith("#")
        ]

    def build_translation_presence_items(self, presence_rows: "list[dict]", vocab: "list[dict]",
                                          stanzas: "list[dict]",
                                          valid_translators: "list[str] | set[str] | None" = None
                                          ) -> "list[dict]":
        """Cross-reference *presence_rows* against *vocab* (for meaning) and
        *stanzas* (the translator's passage text, keyed by each row's own
        ``stanza_ref``) into ready-to-grade items for
        :meth:`translation_presence_form`.

        A row is silently skipped — not an error — if its ``reflected`` hasn't
        been reviewed yet (not ``"yes"``/``"no"``), its word isn't in *vocab*,
        its ``stanza_ref`` doesn't match any stanza, that translator has no
        real text for that stanza, or its translator isn't in
        *valid_translators* (when given). Mirrors this exercise's existing
        "missing row is tolerated" contract — an unreviewed row has no
        confident ground truth, so it's treated the same as a missing one
        rather than silently graded as "no".
        """
        vocab_by_key = {(w.get("lemma") or w.get("form", ""), w.get("form", "")): w for w in vocab}
        stanzas_by_ref = {s["ref"]: s for s in stanzas}
        _valid = valid_translators if valid_translators is None else set(valid_translators)
        items = []
        for row in presence_rows:
            if row.get("reflected") not in ("yes", "no"):
                continue
            if not self._translator_allowed(row["translator"], _valid):
                continue
            w = vocab_by_key.get((row["lemma"], row["form"]))
            if w is None:
                continue
            stanza = stanzas_by_ref.get(row.get("stanza_ref"))
            if stanza is None:
                continue
            passage = stanza.get("translations", {}).get(row["translator"])
            if not passage or passage == "—":
                continue
            items.append({
                "lemma": row["lemma"],
                "form": row["form"],
                "meaning": w.get("meaning", ""),
                "translator": row["translator"],
                "passage": passage,
                "source": "\n".join(stanza["lines"]),
                "reflected": row["reflected"],
            })
        return items

    def balance_presence_items(self, items: "list[dict]", *, no_ratio: float = 0.5,
                                n: "int | None" = 10, by_translator: bool = False) -> "list[dict]":
        """Subsample *items* (from :meth:`build_translation_presence_items`) so
        answering "yes" to everything stops being a winning strategy.

        Real translation omissions are rare, so reviewed ``"no"`` items are
        always a small minority of the full set — serving every item every
        session lets a student score ~166/176 (94%) by never reading the
        passage. Keeps *no_ratio* of the session as ``"no"`` items (default
        even split) and randomly samples the rest as ``"yes"``, so the
        session's class split stays close to *no_ratio* instead of whatever
        ratio the reviewed data happens to have.

        *n* caps the total session size (default 10, matching every other
        Odyssey exercise's session cap — see :meth:`sample_session_items`).
        Pass ``n=None`` for the pre-cap behavior: keep *every* ``"no"`` item
        and match it with an equal-or-larger ``"yes"`` sample, size
        determined purely by *no_ratio* and however many ``"no"`` items
        exist. With a numeric *n*, the ``"no"`` side is itself sampled down
        to ``round(n * no_ratio)`` first (via :meth:`sample_session_items`)
        so a small cap can't quietly serve every "no" item while dropping
        the ratio guarantee.

        With ``by_translator=True`` the session is also split evenly between
        the translators in *items*. By class alone a translator whose
        rendering omits many words (a free, abridged one) supplies most of
        the ``"no"`` half and so most of the session. Each pick, ``"no"``
        items first, goes to the translator with the fewest items so far
        (ties random), so the totals differ by at most one whenever each
        translator has enough rows of the class. Needs a numeric *n*.

        Returns *items* unchanged if there are no reviewed items of either
        class — nothing to balance against. Order is NOT shuffled here —
        :meth:`translation_presence_form` already shuffles via
        :meth:`_shuffle_start` when a session starts.
        """
        no_items: list[dict] = []
        yes_items: list[dict] = []
        for it in items:
            reflected = it["reflected"]
            if reflected == "no":
                no_items.append(it)
            elif reflected == "yes":
                yes_items.append(it)
        if by_translator and n is None:
            raise ValueError("by_translator needs a numeric n")
        if not no_items or not yes_items:
            return items
        sample = self.sample_session_items
        if by_translator:
            order = self._shuffle(list(dict.fromkeys(it["translator"] for it in no_items + yes_items)))
            sample = functools.partial(self._draw_balanced, counts=dict.fromkeys(order, 0), order=order)
        if n is not None:
            no_items = sample(no_items, round(n * no_ratio))
        target_yes = round(len(no_items) * (1 - no_ratio) / no_ratio)
        if n is not None:
            target_yes = min(target_yes, n - len(no_items))
        return no_items + sample(yes_items, target_yes)

    def _draw_balanced(self, items: "list[dict]", count: int, counts: dict,
                       order: "list[str]") -> "list[dict]":
        """Pick up to *count* of *items*, each time from the translator with the fewest picks in *counts* (updated here; ties by *order*)."""
        pools = {t: self._shuffle([it for it in items if it["translator"] == t]) for t in order}
        picked: list[dict] = []
        while len(picked) < count:
            ready = [t for t in order if pools[t]]
            if not ready:
                break
            t = min(ready, key=counts.__getitem__)
            picked.append(pools[t].pop())
            counts[t] += 1
        return picked

    def _presence_passage_md(self, item: dict, show_source: bool, lang: str) -> str:
        """Blockquote + word markdown for one translation-presence round.

        ``show_source`` picks the original Greek stanza (``item["source"]``,
        attributed to a generic "original" label) instead of the translator's
        rendering (``item["passage"]``, attributed to ``item["translator"]``) —
        student toggles this to peek at the source without affecting the
        yes/no answer, which is tracked by a separate widget.
        """
        _meaning = self._get_meaning(item, lang)
        if show_source:
            text = item["source"]
            attribution = self.ui_label('presence_source_label', lang)
        else:
            text = item["passage"]
            attribution = item["translator"]
        return f"{self._blockquote_cite(text, attribution)}\n\n**{item['form']}** ({_meaning})"

    def translation_presence_question(self, item: "dict | None", lang: str, *,
                                       initial_value: "str | None" = None) -> tuple:
        """Build a yes/no radio for one translation-presence round.

        Returns ``(radio, item)``. Calls ``mo.stop`` when *item* is None so the cell
        halts cleanly without raising. The radio's own label is just the yes/no
        prompt — the passage/word text is rendered separately (see
        :meth:`_presence_passage_md`) so toggling the source/translation switch
        never has to rebuild (and so never risks resetting) this radio.
        """
        mo = self._mo
        if item is None:
            mo.stop(True, mo.md(""))
        yes, no = self.ui_label('yes_label', lang), self.ui_label('no_label', lang)
        _kw = {"value": initial_value} if initial_value in (yes, no) else {}
        radio = mo.ui.radio(
            options=[yes, no], label=self.ui_label('presence_label', lang), **_kw,
        )
        return radio, item

    def translation_presence_widgets(self, *, cv: "dict | None", remaining: "list | None",
                                      items: "list[dict]",
                                      restore_entry: "dict | None" = None,
                                      history_len: int = 0, lang: str = "ru") -> tuple:
        """Create widgets for the yes/no translation-presence exercise.

        Returns ``(choice_radio, next_btn, prev_btn, source_switch)``. Unpack in
        a single cell so marimo tracks ``choice_radio``/``source_switch`` and
        re-runs the companion :meth:`translation_presence_form` cell on either
        changing. ``source_switch`` is a fresh ``mo.ui.switch(value=False)``
        every round — always starts showing the translation, never the
        original, per this exercise's own design (the student is being asked
        about the *translation*; the source is an optional check). ``remaining``
        is the already-called state value (see :meth:`word_drill_done`) — used
        only alongside ``cv`` to derive whether the exercise is finished, for
        the Next/Prev button labels.
        """
        if cv is None:
            choice_radio = self._mo.ui.radio(options=[""])
        else:
            _restore = restore_entry.get("answer") if restore_entry else None
            choice_radio, _ = self.translation_presence_question(cv, lang, initial_value=_restore)
        _done = self.word_drill_done(cv, remaining)
        next_btn, prev_btn = self._make_nav_buttons(done=_done, history_len=history_len, lang=lang)
        source_switch = self._mo.ui.switch(value=False)
        return choice_radio, next_btn, prev_btn, source_switch

    def translation_presence_form(
        self,
        get_cv, set_cv,
        get_remaining, set_remaining,
        get_score, set_score,
        get_restore, set_restore,
        get_history, set_history,
        get_future, set_future,
        choice_radio: Any,
        next_btn: Any,
        prev_btn: Any,
        source_switch: Any,
        *,
        items: "list[dict]",
        title: str = "",
        lang: str = "ru",
        renew_btn: "Any | None" = None,
        valid_translators: "list[str] | set[str] | None" = None,
        retry_btn: "Any | None" = None,
    ) -> Any:
        """Standalone yes/no translation-presence quiz: initialization, navigation, display.

        Companion to :meth:`translation_presence_widgets`. Place in the cell after the
        state and widget cells — mirrors :meth:`stanza_match_form`'s shape, with
        ``items`` (from :meth:`build_translation_presence_items`) standing in for
        ``stanzas``. Grades against each item's own ``reflected`` field ("yes"/"no")
        — the teacher-authored answer key, never the vocab gloss or an automatic
        alignment heuristic. ``source_switch`` toggles the passage display between
        the translation and the original Greek (see :meth:`_presence_passage_md`)
        without affecting grading or the yes/no selection. ``renew_btn``, if
        given, renders alongside prev/next (see :meth:`word_quiz_form`).
        ``retry_btn``: see :meth:`word_retry_button`. With ``title=``, the done
        screen, the empty list and the warning keep that heading.

        *valid_translators*, when given, is what a learner chose (see
        :meth:`translator_multiselect`) and *items* were built from; an empty
        choice gives a warning in place of the exercise, with no state started
        or changed.
        """
        mo = self._mo
        if valid_translators is not None and not valid_translators:
            return self._under_title(title, mo.callout(mo.md(self.ui_label('presence_min_translators', lang)), kind="warn"))

        def _correct_of(item: dict) -> str:
            return self.ui_label("yes_label" if item["reflected"] == "yes" else "no_label", lang)

        def _layout(cv: dict, progress: Any, fb: Any) -> Any:
            switch_row = mo.hstack(
                [source_switch, mo.md(self.ui_label('presence_switch_label', lang))],
                justify="start", align="center", gap=1.0,
            )
            passage_md = mo.md(self._presence_passage_md(cv, source_switch.value, lang))
            return mo.vstack([
                progress, switch_row, passage_md, choice_radio, fb,
                self._nav_row(prev_btn, next_btn, renew_btn),
            ])

        return self._text_quiz_form(
            get_cv, set_cv, get_remaining, set_remaining, get_score, set_score, get_restore, set_restore,
            get_history, set_history, get_future, set_future, choice_radio, next_btn, prev_btn,
            items=items, correct_of=_correct_of, empty_key="presence_empty_label", title=title, lang=lang,
            retry_btn=retry_btn, layout=_layout,
        )

    # ------------------------------------------------------- write-word quiz

    @staticmethod
    def ensure_file(filename: str, *, nb_dir: Any, remote_base: str, timeout: int = 30) -> Any:
        """Return path to *filename* inside *nb_dir*, downloading from *remote_base* if absent.

        Returns the local path if the file exists or was downloaded successfully.
        Returns None and prints a warning if the file is missing and the remote fetch fails.
        On a static WASM page a missing PDF is not fetched at all: returns None, no warning
        (see :func:`eee_project.content._not_fetched_by_page`).
        """
        from pathlib import Path

        local = Path(nb_dir) / filename
        if not local.exists():
            if _not_fetched_by_page(filename):
                return None
            url = _remote_file_url(remote_base, filename)
            try:
                local.write_bytes(_fetch_url_bytes(url, timeout))
            except Exception as exc:
                print(
                    f"ensure_file: could not fetch {filename!r} — {exc}\n"
                    f"  local path checked: {local.resolve()}\n"
                    f"  remote URL tried:   {url}"
                )
                return None
        return local

    @staticmethod
    async def ensure_files(*filenames: str, nb_dir: Any, remote_base: str, timeout: int = 30) -> "dict[str, Any]":
        """Concurrent :meth:`ensure_file` for each of *filenames* — must be called from an ``async def`` cell.

        Missing files are fetched concurrently via ``asyncio.gather`` instead
        of one-at-a-time, so this only beats calling :meth:`ensure_file` in a
        loop when more than one of *filenames* is actually absent locally —
        each already-local file resolves immediately either way. Returns a
        ``{filename: path_or_None}`` dict with the same per-file contract as
        :meth:`ensure_file` (``None`` on fetch failure, with a diagnostic
        already printed for that file).
        """
        import asyncio
        from pathlib import Path

        async def _one(filename: str) -> Any:
            local = Path(nb_dir) / filename
            if local.exists():
                return local
            if _not_fetched_by_page(filename):
                return None
            url = _remote_file_url(remote_base, filename)
            try:
                local.write_bytes(await _fetch_url_bytes_async(url, timeout))
            except Exception as exc:
                print(
                    f"ensure_files: could not fetch {filename!r} — {exc}\n"
                    f"  local path checked: {local.resolve()}\n"
                    f"  remote URL tried:   {url}"
                )
                return None
            return local

        results = await asyncio.gather(*(_one(f) for f in filenames))
        return dict(zip(filenames, results))

    def _resolve_tsv_path(self, filename: str, *, nb_dir: Any, remote_base: "str | None") -> Any:
        """Return a local path for *filename*, fetching from *remote_base* if given.

        Shared by :meth:`load_vocab_tsv` and :meth:`load_inflected_vocab_tsv`
        — both need the identical local-then-remote resolution, differing
        only in how they parse the resolved file.
        """
        if remote_base is None:
            local = _find_local(nb_dir, filename)
            if local is None:
                raise FileNotFoundError(f"{filename} not found locally and no remote_base provided")
        else:
            # ensure_file does its own local-then-remote check in one pass —
            # pre-checking here first would stat the same path twice.
            local = self.ensure_file(filename, nb_dir=nb_dir, remote_base=remote_base)
            if local is None:
                raise FileNotFoundError(f"{filename}: required TSV could not be fetched from remote")
        return local

    def load_vocab_tsv(self, *filenames: str, nb_dir: Any, remote_base: "str | None" = None) -> "list[dict]":
        """Load one or more Word/Translation TSVs and return vocab word dicts.

        Each dict contains ``form`` and ``meaning``. Flat vocabulary has no
        inflection concept, so ``lemma``/``context`` are intentionally omitted
        rather than duplicated from ``form``/``meaning`` — consumers that read
        ``lemma``/``context`` (e.g. :meth:`word_quiz_feedback`,
        ``build_grc_paradigm_table``) fall back to ``form``/``meaning`` when
        absent. See the "form vs. lemma" note on those methods for why the two
        can legitimately differ for inflected-text vocab sources.

        Missing files are downloaded from *remote_base* when provided.
        """
        import pandas as _pd

        dfs = []
        for filename in filenames:
            local = self._resolve_tsv_path(filename, nb_dir=nb_dir, remote_base=remote_base)
            dfs.append(_pd.read_csv(local, sep="\t"))

        _df = _pd.concat(dfs, ignore_index=True) if len(dfs) > 1 else dfs[0]
        result = []
        for _, r in _df.iterrows():
            word = str(r.get("Word", "")).strip()
            if not word:
                continue
            meaning = str(r.get("Translation", "")).strip()
            result.append({"form": word, "meaning": meaning})
        return result

    def load_vocab_table(
        self, filename: str, *, nb_dir: Any, remote_base: "str | None" = None,
        file_upload: Any = None, ru_variant: bool = False, language: "str | None" = None,
    ) -> "Any | None":
        """Load *filename* (a Word/Translation TSV) as a DataFrame for
        :meth:`vocab_table`/``mo.ui.table`` selection — the sibling of
        :meth:`load_vocab_tsv` for callers that need a raw DataFrame (table
        display) rather than ``form``/``meaning`` word dicts (quiz
        consumption); the two return shapes aren't interchangeable, hence
        the separate method rather than a shared one.

        Returns ``None`` (never raises) if no candidate file can be found
        locally or fetched from *remote_base* — the contract every call site
        already expected before this existed, so callers can show a
        friendly "not found" message instead of crashing.

        ``file_upload``: an optional ``mo.ui.file()`` widget — when its
        ``.value`` is set, the uploaded file wins over the bundled one
        entirely.

        ``ru_variant``: when ``True`` and ``language == 'ru'``, try
        ``"<stem>_ru.<ext>"`` first, falling back to *filename* if that
        variant doesn't exist. When *filename* is not local, the page
        downloads its lists, and the variant is downloaded too, in any
        language. When *filename* is local, no request is made for the
        variant: a page or checkout that holds *filename* holds every file
        of the lesson.
        """
        if file_upload is not None and file_upload.value:
            return self.load_data(file_upload)

        from pathlib import Path

        import pandas as _pd

        candidates = [filename]
        stem, _, ext = filename.rpartition('.')
        if ru_variant and stem:
            variant = f'{stem}_ru.{ext}'
            if language == 'ru':
                candidates.insert(0, variant)
            elif remote_base is not None and _find_local(nb_dir, filename) is None and _find_local(nb_dir, variant) is None:
                # a page that downloads its lists gets both now: after a later switch to Russian the base file is local
                try:
                    url = _remote_file_url(remote_base, variant)
                    (Path(nb_dir) / variant).write_bytes(_fetch_url_bytes(url, 30))
                except Exception:
                    pass  # a list without a Russian file is normal: no warning

        for candidate in candidates:
            remote = None if candidate != filename and _find_local(nb_dir, filename) is not None else remote_base
            try:
                path = self._resolve_tsv_path(candidate, nb_dir=nb_dir, remote_base=remote)
            except FileNotFoundError:
                continue
            return _pd.read_csv(path, sep='\t')
        return None

    def load_inflected_vocab_tsv(self, *filenames: str, nb_dir: Any, remote_base: "str | None" = None) -> "list[dict]":
        """Load one or more inflected-text vocab TSVs and return word dicts.

        Unlike :meth:`load_vocab_tsv`'s flat ``Word``/``Translation`` columns
        (which need remapping to ``form``/``meaning``), inflected-text vocab
        already provides ``form``, ``lemma``, ``pos``, ``context``, ``meaning``
        directly as its own TSV columns — a word's surface ``form`` can
        genuinely differ from its dictionary ``lemma`` here, so nothing is
        collapsed or synthesized; each row is returned as-is.

        Missing files are downloaded from *remote_base* when provided.
        """
        result = []
        for filename in filenames:
            local = self._resolve_tsv_path(filename, nb_dir=nb_dir, remote_base=remote_base)
            with open(local, encoding="utf-8") as f:
                result.extend(csv.DictReader(f, delimiter="\t"))
        return result

    def load_language_notes(self, *, nb_dir: Any, remote_base: "str | None" = None) -> "list[dict]":
        """Load ``language_notes.tsv`` -- one row per commented place of a poem --
        for :func:`mixed_language_notes`.

        Columns: ``fragments`` (the poem's own words the comment is about,
        separated by `` | ``) and the comment in one column per UI language
        (``ru``/``el``/``en``). Each row is returned as-is, read the way
        :meth:`load_inflected_vocab_tsv` reads any header-carrying TSV. Missing
        files are downloaded from *remote_base* when provided.
        """
        return self.load_inflected_vocab_tsv("language_notes.tsv", nb_dir=nb_dir, remote_base=remote_base)

    def word_write_question(self, word: "dict | None", lang: str) -> Any:
        """Return the diacritics_text widget for a write-the-word exercise.

        Calls ``mo.stop`` when *word* is ``None`` so the cell halts cleanly.
        Use a ``None`` guard in the calling cell (like ``word_quiz_question``).
        Falls back to ``mo.ui.text`` when ``anywidget`` is not installed.

        The returned element's ``.enter_pressed`` counter only re-triggers a
        *different* cell if that cell also references the underlying
        anywidget — marimo tracks frontend-driven reactivity through a real
        ``mo.ui.UIElement``, and this wrapper isn't one. If hand-rolling
        (rather than using ``word_drill_widgets``/``word_drill_display``,
        which already expose this as ``dia_reactive``), unpack a second name
        for it — e.g. ``dia = getattr(write_input, "_ui", write_input)`` —
        and reference ``dia`` in whichever cell must react to Enter.
        """
        mo = self._mo
        if word is None:
            mo.stop(True, mo.md(""))
        return self.diacritics_text(placeholder=self.ui_label('write_placeholder', lang), lang=lang)

    def diacritics_text(self, *, placeholder: str = "", label: str = "", value: str = "",
                         polytonic: "bool | None" = None, lang: "str | None" = None) -> Any:
        """Combined diacritics bar + text input; wraps :func:`diacritics_text`.

        ``polytonic`` defaults to ``self._cfg.polytonic`` (from
        :class:`GreekConfig`) when not given explicitly — same convention as
        :meth:`make_paradigm_form`'s own ``config.polytonic`` default.
        """
        if polytonic is None:
            polytonic = self._cfg.polytonic
        return diacritics_text(self._mo, placeholder=placeholder, label=label, value=value,
                                polytonic=polytonic, lang=lang)


