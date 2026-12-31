# API Usage Patterns

The `eee` package exposes several layers of API. Choosing the right layer
depends on how much control the notebook needs over morphology routing and
how the results will be displayed.

For formal function signatures, see [api-reference.md](api-reference.md); for
backend chains and hooks, see [chains.md](chains.md).

---

## Setup (every notebook)

Every notebook that uses `eee` must register at least one backend and, when
multiple backends serve the same language, define an ordering between them.

```python
import eee_project as eee
from modern_greek_backend_eee import ModernGreekBackend

mg = ModernGreekBackend()
eee.register_backend("el", mg)               # single backend — no chain needed
```

```python
# grc — teaching notebook (single backend, limited vocabulary)
from eee_project import setup_ancient_greek
from ancient_greek_backend_eee import AncientGreekBackend

ag = AncientGreekBackend(lexicons=["pratt", "ltrg"])   # 20–54 teaching verbs
# AncientGreekBackend(lexicons=["pratt", "ltrg", "homer", "lxx", "morphgnt"])  # full
setup_ancient_greek(ag)   # registers ag as default + named "ancient-greek" backend and sets chain
```

```python
# grc — reading/display notebook (two backends, broad coverage)
import eee_project as eee
from ancient_greek_backend_eee import AncientGreekBackend
from unimorph_backend_eee import UniMorphBackend

eee.register_backend("grc", AncientGreekBackend(lexicons=["homer", "lxx", "morphgnt"]),
                     backend="ancient-greek")   # verbs (~5055) + Pratt nouns/adjectives
eee.register_backend("grc", UniMorphBackend(language="grc"), backend="unimorph")
eee.set_chain("grc", ["ancient-greek", "unimorph"])   # ag first; unimorph fills noun gaps
```

`set_chain` controls which backend `inflect()` and `inflect_traced()` try first.
It does not affect calls that pass `backend=` explicitly. Register the same
backend under its name even when it is the only one — callers that use
`backend="ancient-greek"` need the named registration.

---

## Pattern A — `GreekUtils` (exercise notebooks)

**Use when:** The notebook presents a standard verb/noun checking exercise with
Marimo UI elements (table selection, answer input, progress tracking).

```python
from eee_project import GreekUtils, MODERN_GREEK, ANCIENT_GREEK

# Modern Greek (default) — all positional args
gu = GreekUtils(mg, mo, pd, eee_module=eee)

# Ancient Greek — pd_module omitted (load_data/get_words not used for grc)
gu = GreekUtils(ag, mo, eee_module=eee, config=ANCIENT_GREEK)

# Word-form quiz only (no backend, no pandas — Odyssey-style)
gu = GreekUtils(mo_module=mo)

# All args have defaults — keyword form works in any case:
# gu = GreekUtils(backend=ag, mo_module=mo, eee_module=eee, config=ANCIENT_GREEK)

# Then in exercise cells:
result = gu.check_verb(word, tense, person, number, answer)
result = gu.check_noun(word, case, number, answer)
```

`GreekUtils` encapsulates the full routing chain:

- calls `eee.inflect_slot()` internally when `eee_module=` is provided
- constructs `SlotTemplate` objects from UD feature maps it knows
- returns structured results for Marimo feedback UI

The notebook sees only domain-level calls (`check_verb`, `check_noun`);
`eee` is not visible in exercise cells.

**`config=`** accepts a `GreekConfig` instance (`MODERN_GREEK` or
`ANCIENT_GREEK`) which controls:

| Config field | `MODERN_GREEK` | `ANCIENT_GREEK` |
|---|---|---|
| `language` | `"el"` | `"grc"` |
| noun cases | nom / acc / gen | + dative |
| verb labels | εγώ / εσύ / … | 1 sg / 2 sg / … |
| `indef_articles` | ένας / μια / ένα | `None` |
| `verb_prefix` | `{'future': 'θα'}` | `{}` |
| `compare_diacritics` | `True` (keep accents) | `True` (keep polytonic) |
| `polytonic` | `False` (acute + diaeresis only) | `True` (full mark set) |
| `nav_icons` (1.10.0+) | `False` | `False` |
| `show_prev_when_done` (1.10.0+) | `False` | `False` |

`MODERN_GREEK` is the default — existing notebooks require no change. `polytonic` also drives `make_paradigm_form`'s diacritics bar automatically via `paradigm_drill_widgets`, and (1.9.1+) `GreekUtils.diacritics_text()`'s (and therefore `word_drill_widgets`'s) diacritics bar the same way — no separate setting needed either way.

`nav_icons`/`show_prev_when_done` (1.10.0+) are course-wide defaults for the same-named keyword arguments on all nine quiz/drill functions below — see "Opt-in: ◀/▶/↺ nav icons" further down. A course that wants both everywhere can set them once via its own config instead of repeating the kwargs at every call site: `config=dataclasses.replace(MODERN_GREEK, nav_icons=True, show_prev_when_done=True)` (works the same on `ANCIENT_GREEK`). An explicit `nav_icons=`/`show_prev_when_done=` at a call site still always overrides the config default.

`indef_articles` is data the config carries, not something any Pattern A method reads on its own — pass `noun_paradigm_drill_form(..., indefinite=True)` to actually test it: appends one indefinite-article slot per singular case (indefinite articles don't inflect for plural) after the definite ones, each requiring its article regardless of the separate `article` param. Build the matching label list as `noun_slot_labels(active_cases) + [f"Ind. {l}" for l in noun_slot_labels(noun_indef_cells(active_cases))]`. `noun_indef_cells` no-ops safely (returns `[]`) when `config.indef_articles` is `None` (Ancient Greek) — fine to pass unconditionally from a notebook that doesn't branch on config itself.

**When `eee_module` is omitted**, `GreekUtils` falls back to calling the
backend's `.paradigm()` method directly — same results, bypasses the eee
routing layer. Avoid this for new notebooks: it couples the notebook to the
backend implementation and doesn't benefit from chain resolution or hooks.

---

## Pattern B — Direct API (paradigm display notebooks)

**Use when:** The notebook builds a paradigm table for display, uses two
backends for the same language, or targets Ancient Greek where there is no
`GreekUtils` equivalent.

The pattern has two steps: load the slot structure once, then inflect per slot.

### Step 1 — load slot templates

```python
slots = eee.get_slot_templates("grc", "noun", lang, backend="ancient-greek") or []
```

`get_slot_templates` returns a list of `SlotTemplate` objects, one per
paradigm cell. Each carries:

| Field | Purpose |
|-------|---------|
| `label` | tag string (e.g. `".NSM"`, `"PAI.1S"`) — backends no longer generate language-specific labels |
| `tag`   | same as `label`; used as the dict key when building a `slot_map` |
| `tag_type` | `"ud"` for all regular slots; `"ag-paradigm"` for the adjective `ADV` slot |
| `features` | UD feature dict, or `None` for `ag-paradigm` slots |

Returns `None` if the backend has no template data for that language/pos
combination. Always guard with `or []`.

Pass `backend=` when multiple backends are registered for the same language
and you want a specific one's slot structure. Omit it to use the default.

### Step 2 — inflect per slot

```python
for slot in slots:
    forms = eee.inflect_slot(lemma, slot, "noun", language="grc",
                              backend="ancient-greek")
```

`inflect_slot` reads `slot.tag_type` and dispatches accordingly:
- `"ud"` → calls `backend.inflect(lemma, slot.features, pos)`
- `"ag-paradigm"` → calls the backend's paradigm dispatch (used for the adjective `ADV` slot)
- `"unimorph"` → calls `backend.inflect(lemma, slot.tag, pos)` (raw tag lookup, legacy)

The `backend=` argument to `inflect_slot` must match the backend whose slot
structure was loaded in step 1. Mixing backends between the two calls
(e.g. loading unimorph slots then inflecting with ancient-greek) will
silently return empty sets or wrong forms.

### Caching verb forms

For verb paradigms the same slot may be needed in multiple table rows. Cache
by tag:

```python
slot_map = {s.tag: s for s in eee.get_slot_templates("grc", "verb", lang,
                                                       backend="ancient-greek") or []}
_vcache = {}
def _vf(tag):
    if tag not in _vcache:
        slot = slot_map.get(tag)
        _vcache[tag] = (
            eee.inflect_slot(lemma, slot, "verb", language="grc",
                             backend="ancient-greek")
            if slot else set()
        )
    return _vcache[tag]
```

### Example — forms of a Modern Greek verb

A minimal, standalone script — no notebook, no `GreekUtils` — that prints
every inflected form of a verb, then pulls out the aorist specifically:

```python
import eee_project as eee
from modern_greek_backend_eee import ModernGreekBackend

eee.register_backend("el", ModernGreekBackend())

# All forms: load the verb's slot templates once, then inflect each one.
slots = eee.get_slot_templates("el", "verb", "en") or []
for slot in slots:
    forms = eee.inflect_slot("λύω", slot, "verb", language="el")
    print(f"{slot.label:<20} {sorted(forms)}")
# → Pres. Act. 1 Sg.     ['λύω']
#   ...
#   Aor. Act. 1 Sg.      ['έλυσα']
#   Aor. Act. 3 Pl.      ['έλυσαν', 'λύσανε']
#   ...                  (104 slots total for a verb)

# The aorist itself isn't its own UD Tense value -- it's Tense=Past +
# Aspect=Perf (perfective aspect; imperfective aspect + Past gives the
# imperfect instead). Reach for it directly with inflect() for one form
# when you don't need the whole paradigm:
eee.inflect("λύω", {"Tense": "Past", "Aspect": "Perf", "Voice": "Act",
                     "Mood": "Ind", "Person": "1", "Number": "Sing"},
            "verb", language="el")
# → {"έλυσα"}
```

Only one backend is registered for `"el"` above, so `get_slot_templates`/
`inflect`/`inflect_slot` all resolve it without a `backend=` argument — that
kwarg only matters once a second backend (e.g. `unimorph`) is registered for
the same language. See `examples/modern_greek.py` for more — nouns,
adjectives, and further verb moods/voices — runnable standalone with
`uv run examples/modern_greek.py`.

---

## Choosing between `inflect_slot` and `inflect`

| | `inflect_slot` | `inflect` |
|---|---|---|
| Input | `SlotTemplate` | raw UD features dict |
| Slot labels | yes (from template) | no |
| Backend routing | via `slot.tag_type` | via `language=` / `backend=` |
| Typical caller | notebooks with paradigm tables | `GreekUtils` internals, scripts |
| When to use | you have slots from `get_slot_templates` | you know the UD features directly |

Use `inflect` when you construct the feature dict yourself and don't need
the label/tag machinery — for example, inside `GreekUtils` where the tense
and person are known from the exercise parameters.

---

## `inflect_traced` — chain debugging and word highlighting

`inflect_traced` behaves like `inflect` but returns an `InflectResult` that
includes which backend in the chain produced each form.

```python
result = eee.inflect_traced(lemma, features, pos, language="grc")
# result.forms  — set of surface forms
# result.source — backend name that resolved it, or None
```

Use it when:
- debugging why a word is or isn't returned
- the UI needs to show per-word backend provenance (e.g. colour-coding words
  from `ancient-greek` vs `unimorph` differently in a text display)

The Odyssey notebook uses chain-aware lookups to highlight words that at
least one registered backend recognises.

---

## Notebook utilities

Helper functions for Marimo notebooks, exported from `eee_project`:

### Navigation

```python
from eee_project import eee_topbar, eee_footer, load_ga_config
from eee_project.notebook_utils import eee_index_header, eee_card_list

# load GA config from ga.json next to this notebook (returns None if missing)
_ga = load_ga_config(__file__)

# sticky topbar with back link (+ optional GA injection)
eee_topbar(mo, back_url="https://...", lang=lang_sel.value,
           titles={"ru": "Каподистриас", "en": "Kapodistrias"},
           ga_config=_ga)

# index-page title and subtitle
eee_index_header(mo, lang_sel.value, {
    "ru": ("Каподистриас", "Серия уроков"),
    "el": ("Καποδίστριας", "Σειρά μαθημάτων"),
    "en": ("Kapodistrias", "Lesson series"),
})

# index-page lesson/course card list — see "Wiring to eee_card_list" below
eee_card_list(mo, cfg, lang_sel.value)

# source footer bar (optionally with prev/next lesson links — see below)
eee_footer(mo, lang=lang_sel.value)
```

All four return `mo.Html()` (or `mo.md()` for `eee_card_list`'s load-error
case) and **must be the last expression in a marimo cell** (no trailing
`return`). `eee_index_header` and `eee_card_list` both take `lang_fallback=`
(default `"el"`) — the language to fall back to when `lang` has no
translation; pass `lang_fallback="en"` for English-first notebooks. The entry
of `lang` is looked up first, and the fallback is read only when `lang` has
no entry, so a hub in one language needs only that language: a `titles` dict
with only `"en"`, or a lessons TSV with only the `label_en`, `title_en` and
`desc_en` columns, works with `lang="en"`.
`eee_hero` is the old name of `eee_index_header` and still works.

`eee_topbar` supports two styles via `style=`:

- `style="back"` (default) — `◀ {title}` linking to `back_url`. For content
  pages one level below an index. Pass `back_url=None` or `""` to drop the
  link: the title stays as plain text (a lesson whose index list failed to
  load shows its title this way).
- `style="index"` — for index/landing pages. With no `back_url`: plain,
  non-clickable `{icon} {title}` (default `icon="●"`, this page's own name)
  — a top-level index, or one scoped only to its own level. With `back_url`
  set (an index that links up to a parent index): a real `◀ {parent_titles}`
  link — pass `parent_titles=` (the *parent's* name) alongside `back_url`,
  or the link falls back to `titles` (this page's own name) and mislabels
  itself with the wrong page's name.

`eee_topbar`'s back-link and `eee_card_list`'s cards both take
`same_window=` (default `False`, opening a new tab via `target="_blank"
rel="noopener"`). The default is required on molab — same-window navigation
there duplicates its outer chrome, a molab-specific bug. Pass
`same_window=True` for notebooks hosted outside molab (e.g. static WASM
exports on Codeberg Pages), where that bug doesn't apply and same-window
navigation is the expected behavior.

```python
# index page with no parent to link to (top-level, or self-contained)
eee_topbar(mo, back_url=None, lang=lang_sel.value,
           titles="Kapodistrias", style="index")

# index page that links up to a parent index
eee_topbar(mo, back_url="https://.../b1greeklanguageandculture/",
           lang=lang_sel.value, titles="Kapodistrias",
           parent_titles="B1: Greek Language and Culture", style="index")
```

For a course-index page one level below a *grouping* index (e.g. Kapodistrias
under the B1 grouping page), use `parent_back_url()` instead of hand-rolling
the parent lookup — it fetches the parent's own `index.tsv` (remote-only;
molab never bundles a parent directory, so there's no local-first check) and
returns its `index_url`. Pass the same parent name as `parent_titles=` so the
link is labeled correctly:

```python
from eee_project.notebook_utils import parent_back_url

back_url = parent_back_url(f"{_ROOT}/modern_greek/b1greeklanguageandculture/index.tsv")
eee_topbar(mo, back_url=back_url, lang=lang_sel.value, titles="Kapodistrias",
           parent_titles="B1: Greek Language and Culture", style="index")
```

Put this in its own cell (no `lang_sel` dependency) alongside the notebook's
`cfg = ConfigStore.from_file_or_url(...)` call, and read `back_url` from the
render cell that actually calls `eee_topbar` — coupling the fetch itself to
`lang_sel` (a very likely UI interaction) re-runs it, including a real
network round-trip on molab, every time the language dropdown changes, even
though the value never depends on language.

#### Google Analytics

`eee_topbar` injects the GA4 gtag script when `ga_config=` is provided.
The config is loaded from a `ga.json` file that lives **outside the
repository** (add `ga.json` to `.gitignore`):

```json
{"measurement_id": "G-XXXXXXXXXX"}
```

```python
_ga = load_ga_config(__file__)          # looks for ga.json next to the notebook
_ga = load_ga_config("/path/to/dir")    # looks for ga.json in that directory
_ga = load_ga_config()                  # looks in the current working directory
```

Returns `None` silently if the file is missing — GA is disabled, the topbar
renders normally. When `back_url` is empty but `ga_config` is set, the topbar
shows the title without a link, and the GA script is still injected.

For a notebook with no topbar at all (a standalone library demo, say),
`eee_ga_tracker(mo, ga_config)` fires the GA4 pageview with no visible UI,
instead of passing dummy `back_url`/`lang`/`titles` to `eee_topbar`. It returns
`None` when `ga_config` is `None` (GA unset). Like `eee_topbar`, it must be the
last expression of its marimo cell.

#### Lesson navigation (prev/next)

`eee_footer` takes optional `prev_url=`/`next_url=` to render ◀/▶ links to
the neighboring lesson, each omitted (not just hidden) when there's no
neighbor. Use `ConfigStore.adjacent_urls()` to compute them from the same
`index.tsv` the topbar already reads — it finds the row matching your own
lesson's `url` column and returns the previous/next row's URL, so a course
that skips a number (no chapter 5, say) skips it in navigation too, with no
special-casing needed. Prev/next links respect the same `same_window=`
convention as `eee_topbar`'s `back_url` (default `False`, new tab — required
on molab); the "Source" link is unaffected and always opens in a new tab:

```python
from eee_project.notebook_utils import eee_footer

_prev_url, _next_url = _cfg.adjacent_urls("chapter_02/")
eee_footer(mo, lang=lang_sel.value, prev_url=_prev_url, next_url=_next_url,
           same_window=True)
```

#### Browser-tab title

A static export's `<title>` is whatever `marimo.App(app_title=...)` said at
export time, and marimo never changes it at runtime — so by default the tab
title ignores the language dropdown. Pass `page_titles=` (a `{lang: title}`
dict or a plain string) to `eee_topbar` and a hidden widget, wrapped in the
same `mo.vstack` as the GA tag, sets `document.title` for the current `lang`
each time the cell re-renders, falling back to `"en"` and then to the first
entry. It is opt-in: with `page_titles=None` (the default) nothing changes.

`ConfigStore.page_titles(titles, own_url)` builds that dict from the lesson's
own `index.tsv` row — `"<course> — <label>: <title>"` per language, from the
`label_<lang>`/`title_<lang>` columns the index page's cards already show, so
no extra strings need writing. It finds the row the way `adjacent_urls()`
does (your own lesson's `url`, trailing slash optional) and returns `{}` —
leaving the title alone — when there is no such row or the TSV only has the
single-language `label`/`title` columns:

```python
_TITLES = {"ru": "Каподистриас", "en": "Kapodistrias"}
eee_topbar(mo, back_url=_cfg.index_url(), lang=lang_sel.value, titles=_TITLES,
           page_titles=_cfg.page_titles(_TITLES, "26_05_01/"), same_window=True)
```

Set `app_title=` to the default-language (`"en"`) version of the same title:
it is what link previews, and the page before its scripts run, show.

### Language persistence

Cross-page UI-language persistence via the browser's `localStorage` (key
`"eee_lang"`), so a language choice made on one notebook page carries over
when the visitor navigates to another:

```python
from eee_project import language_bridge, language_selector, language_picker

# cell 1 — bridge, in its own cell, undisplayed: a cell that both builds
# this and displays/uses it elsewhere would rerun (and reset the bridge)
# on every dependent re-render
bridge = language_bridge(mo)

# cell 2 — selector, also in its own cell: must take *bridge* as a
# parameter (not just reference it via closure) so marimo reruns this
# cell — rebuilding the dropdown with the real persisted language — the
# moment the browser's (async) localStorage read completes
lang_sel = language_selector(mo, bridge)

# cell 3 — save the current selection and show the menu row; it must be the
# last expression, because showing the row also starts the bridge
language_picker(mo, lang_sel, bridge)
```

`language_bridge(mo)` returns `None` if `anywidget` isn't installed — pass
that `None` straight through; `language_selector` then degrades to a plain,
non-persisted dropdown and `save_language_selection` becomes a no-op.

`language_selector(mo, bridge, options=None, default="en")` seeds the
dropdown from *bridge*'s persisted value once the browser's async read
lands — until then, or if `bridge` is `None`, it starts at `default`. Falls
back to `default` if the stored value isn't one of `options`' codes (e.g. a
stale/removed language). `options` defaults to `{"English": "en", "Русский":
"ru", "Ελληνικά": "el"}`.

`language_picker(mo, lang_sel, bridge=None)` (1.28.0+) calls
`save_language_selection` and returns the menu row, a `div.eee-lang-picker`
that holds the dropdown and the bridge; with `bridge` `None` it holds the
dropdown alone. A notebook that shows the dropdown somewhere else calls
`save_language_selection(bridge, lang_sel)` itself and must show `bridge` too.

`save_language_selection` skips writing until `bridge` has reported back a
real (possibly empty) stored value — otherwise, on every fresh page load, it
would write the selector's placeholder default over a real stored value
before the async browser read has had a chance to apply it (the write is
synchronous, the read isn't, so an unconditional write would win that race
every time).

A page runs its cells once more while it loads only when the stored language
differs from the one on show (since 1.27.3). `language_selector` writes the
language it starts with into the bridge (`shown`); the browser reports another
stored language as a value change (marimo then runs every cell that reads the
language again, in the stored language), and reports nothing stored, or the
same language, through a custom message that sets `bridge.stored` with no new
run. Before 1.27.3 every load ran those cells twice, and a choice made in the
first seconds (a translator of a translation exercise, say) was reset.

### Choices kept over a change of language (`KeptChoices`)

A change of the interface language builds every widget whose label depends on it
again. `KeptChoices` (1.30.0+) holds what the reader chose, so that the new
widgets can start from it. It is a `dict` with methods for the widgets of a
lesson. Make it in a cell that reads no language; a write to it starts no rerun:

```python
from eee_project import KeptChoices

# cell 1 — reads no language
kept = KeptChoices()

# cell 2 — reads the language
tense_selector = mo.ui.dropdown(
    options=tense_options,
    value=kept.label(tense_options, "tense", default_label),
    on_change=kept.keep("tense"),
)
```

- `kept.keep(name)` is an `on_change` function that keeps the new value under
  *name*.
- `kept.label(options, name, default)` is the label of the kept value among
  *options* (label -> value), else *default*.
- `kept.ticked_rows(df, name)` is for `gu.vocab_table(df, initial_selection=...)`:
  the rows of the words kept under *name*, or `None` when there are none. Keep
  the ticked words, `kept[name] = [w["Word"] for w in gu.get_words(table)]`, not
  their row numbers.
- `kept.take_out(words, word)` and `kept.rows_for_new_tense(df, tense, words)`
  serve a verb round in which pass or "Skip" takes a word out and a new tense
  brings it back. The second returns the rows to tick, or `None` when the tense
  did not change.

A vocabulary table that keeps its ticked words, as in the Ελληνικά Β lessons:

```python
# the table cell: the words kept under "noun" are ticked again
table = gu.vocab_table(df, initial_selection=kept.ticked_rows(df, "noun"))

# a cell that reads the table: keep the ticked words
kept["noun"] = [w["Word"] for w in gu.get_words(table)]
```

A widget with its own `keep=` argument (1.29.0+) takes a dictionary of its own,
for example `keep=kept.setdefault("text", {})`.

### Lesson languages (`split_lesson`, `join_lesson`)

A lesson notebook that serves all three UI languages holds the text of every language: dicts keyed by language code (`{"ru": ..., "el": ..., "en": ...}`),
`if _lang == "ru": ... elif _lang == "el": ... else: ...` chains, and one `lang_sel = language_selector(mo, bridge)` call. To let a translator work on one language,
split the notebook into one notebook per language, in the same folder, and join the edited notebooks back (1.25.0+):

```bash
python -m eee_project.split_lesson ancient_greek/odyssey/2026_07_27/notebook.py
# writes notebook_ru.py, notebook_el.py, notebook_en.py and README.md next to it

python -m eee_project.join_lesson ancient_greek/odyssey/2026_07_27/notebook.py            # shows what would change, writes nothing
python -m eee_project.join_lesson ancient_greek/odyssey/2026_07_27/notebook.py --write    # writes it
```

Each language notebook has the same cells in the same order. Its selector is fixed to its language
(`language_selector(mo, bridge, options={"<label>": "<lang>"}, default="<lang>")  # eee-split lang=<lang> orig=language_selector(mo, bridge)`), and the text of the other
languages is empty there: the other values of a language-keyed dict become `""`, `()`, `[]`, `{}` or `None`, and the other branches of an if-chain become `pass`. Every key and
every branch stays, so code like `_TXT.get(lang, _TXT["ru"])` still runs. Conditional expressions on the language and other ifs are left as they are (the command names them), and a
dict with other keys is not touched. A language notebook offers only its own language in the dropdown, and opening it stores that language as the UI language of the browser
address, as picking it does. The `README.md` lists the files of each language and the files all languages share; a file without a language label (`vocab.tsv` next to
`vocab_el.tsv` and `vocab_en.tsv`) belongs to the language that has no labeled file of that name, and git-ignored files are left out.

`split_lesson` never overwrites a file, and it writes nothing unless the three notebooks join back to the source byte for byte. It accepts a notebook whose selector is
exactly one call `language_selector(a, b)` alone at the end of a line; a notebook that gets the selector in another way is refused with the reason.

`join_lesson` reads the three language notebooks next to `notebook.py`. With a `notebook.py` only the language texts in it change and every other byte stays: also when marimo
saved some or all of the language notebooks (a save rewrites the header, the `def _(...)` lines and the final `return` of the cells; those are not compared). Without a `notebook.py` it is made
from the Russian notebook. Nothing is written, and the reason is named, when a language notebook differs from `notebook.py` outside the language texts (a code line, a cell),
when text was typed into the empty place of another language, when a language notebook is missing, or when two notebooks hold different text for one place (the branch of an
`else` that two languages share). A text edited in `notebook.py` after the split is replaced by the text of the language notebook: read the diff before `--write`.

The same functions work on strings:

```python
from eee_project.lesson_languages import join_source, split_source

files, report = split_source(source_text)                # {"ru": ..., "el": ..., "en": ...} and what was split
changed = join_source(edited_files, source_text)         # source_text with the edited language texts; join_source(edited_files) rebuilds it from the notebooks alone
```

### Config storage (`ConfigStore`)

`ConfigStore` is a unified abstraction for lesson navigation config and GA
settings. It replaces ad-hoc `pd.read_csv("index.tsv")` / `load_ga_config()`
calls with a single object whose source is swapped at construction time — the
rest of the notebook sees the same accessors regardless.

TSV columns: `url, icon, greek, label, title, desc, index_url`. `url` and
`index_url` are both complete URLs — the TSV owns hosting details, notebook
code never constructs a molab (or any other host's) URL itself.

**Use `from_url`** for molab notebooks (fetch `index.tsv` from Codeberg at
startup, GA config inline):

```python
from eee_project import ConfigStore

_ROOT = "https://codeberg.org/api/v1/repos/EEE-project/created_with_eee/raw"
_cfg = ConfigStore.from_url(
    f"{_ROOT}/ancient_greek/palaestra/index.tsv",   # per-course TSV
    ga=f"{_ROOT}/ga.json",              # shared GA config at repo root
)
```

`ga=` accepts a URL string (fetched as JSON) or a plain dict. `index.tsv`
lives per-course in `created_with_eee`; `ga.json` sits at the repo root and
is shared across all courses. HTTP errors propagate to the caller (bad URL →
startup exception, visible in the kernel log).

**Use `from_file`** for local development (files next to the notebook):

```python
_cfg = ConfigStore.from_file(__file__)   # reads index.tsv + ga.json
```

`from_file` looks for `index.tsv` and `ga.json` in the same directory as
the notebook, then one level up if not found. Missing files are silently
ignored.

**Use `from_dict`** to embed config inline (no file, no network):

```python
_cfg = ConfigStore.from_dict(
    lessons=[
        {"url": "https://molab.marimo.io/notebooks/nb_AAA/app", "icon": "Α", "greek": "Δίδαγμα α'",
         "label": "Занятие 1", "title": "Алфавит", "desc": "Буквы",
         "index_url": "https://molab.marimo.io/notebooks/nb_IDX/app"},
    ],
    ga={"measurement_id": "G-XXXXXXXXXX"},
)
```

**Accessors** (same interface regardless of source):

```python
_cfg.lessons()    # → list[dict] — all lesson rows
_cfg.index_url()  # → str | None — index_url from the first lesson row
_cfg.ga_config()  # → {"measurement_id": "G-..."} | None
```

**Wiring to `eee_topbar`:**

```python
eee_topbar(mo, back_url=_cfg.index_url(), lang=lang_sel.value,
           titles={"ru": "Занятие 1"}, ga_config=_cfg.ga_config())
```

**Wiring to `eee_card_list`** (index/landing pages — renders `_cfg.lessons()`
as a list of cards, one per row, each linking to that row's `url`):

```python
eee_card_list(mo, _cfg, lang_sel.value)
```

Each row needs `url`, `icon`, `greek`, and `label_<lang>`/`title_<lang>`/
`desc_<lang>` columns. `url` is used verbatim, whatever it points to — an
empty `url` renders a disabled "coming soon" card instead. A linked card
ends with "OPEN →" in the page language (`card_list_open` in
`data/labels/ui-*.tsv`). Renders a translated "couldn't load" message via
`mo.md()` instead when `_cfg.lessons()` is empty.

---

### Images (`magnify_image`)

```python
from pathlib import Path
from eee_project import magnify_image

magnify_image(
    mo, Path(__file__).parent / "map.jpg",
    raw_base="https://codeberg.org/EEE-project/created_with_eee/raw/branch/main/odyssey/2026_06_15",
    width=280,
)
```

`magnify_image(mo, path, *, raw_base, width=None, prefer_local=False)` renders a
thumbnail that opens the full-size image in a new tab on click. `raw_base` is
required: the raw-content URL of the image's directory. The link, and by
default the thumbnail too, use that remote URL (`raw_base` + the file name),
never a base64 `data:` URI: a `data:` link does not reliably open on click
when the notebook is embedded in a sandboxed iframe, as molab and the Telegram
mini-app wrappers embed it. Pass `prefer_local=True` to read the thumbnail
from the local file when it exists — for a lesson whose images are not pushed
yet; the click target stays the remote URL. `width` is the optional maximum
width of the thumbnail in pixels.

### String comparison

```python
from eee_project import greek_compare, strip_diacritics

# Remove diacritical marks (monotonic and polytonic)
strip_diacritics("λέγε")      # → "λεγε"
strip_diacritics("ἄνθρωπος") # → "ανθρωπος"

# Compare with configurable normalization
greek_compare("λεγε", "λέγε")                          # True  (default: strip accents)
greek_compare("λεγε", "λέγε", diacritics=True)         # False (accents must match)
greek_compare("Λέγε", "λέγε", case_sensitive=True)     # False (case must match)
greek_compare("Έχεις κανένα σχέδιο;", "Έχεις κανένα σχέδιο")  # True (1.9.1+: punctuation/whitespace ignored)
```

`greek_compare` works for both Modern (monotonic) and Ancient (polytonic)
Greek. `diacritics=False` uses NFD decomposition to strip Unicode category Mn
marks; `diacritics=True` uses NFC normalization so accented forms must agree.
Punctuation is always treated as a word separator, not compared (1.9.1+) —
a no-op for a plain single-word form, but lets `word_drill_form` accept a
typed phrase regardless of trailing "?"/";"/"..." or extra whitespace.

### Grammar labels

```python
from eee_project import fmt_ud_feats

fmt_ud_feats("Tense=Pres|Mood=Ind|Person=1|Number=Sing", "ru")  # → "наст. 1 ед."
fmt_ud_feats("Tense=Pres|Mood=Ind|Person=1|Number=Sing", "en")  # → "pres. 1 sg."
fmt_ud_feats("Case=Nom|Number=Sing|Gender=Masc", "en")           # → "sg. Nom. m."
```

Parses a UD FEATS string and returns a concise human-readable label in `"ru"`,
`"en"`, or `"el"`. Indicative mood is suppressed (it's the unmarked default).
Unknown languages fall back to `"en"`. Malformed strings pass through unchanged.

Used in paradigm display notebooks (e.g. Odyssey) where each slot needs a
readable column or row header rather than a raw UD tag.

### Loading drill data from TSV

For exercises where correct answers are pre-computed from a TSV file using UD
FEATS, `GreekUtils` provides a loader that replaces the `get_slot_templates` →
filter by PAD tag → `inflect_slot` boilerplate:

```python
_IMP = {"VerbForm": "Fin", "Tense": "Pres", "Voice": "Act", "Mood": "Imp"}
VERBS = gu.load_slot_drill(
    Path(__file__).parent / "verbs.tsv",
    {
        "verb": None,   # None = copy the Word column as-is
        "sg": {**_IMP, "Person": "2", "Number": "Sing"},
        "pl": {**_IMP, "Person": "2", "Number": "Plur"},
    },
    pos="verb",
)
# → [{"verb": "λύω", "meaning": "освобождать", "sg": "λῦε", "pl": "λύετε"}, ...]
```

The TSV must have `Word` and `Translation` columns. Each field mapped to `None` gets the word
copied verbatim; each field with a UD features dict gets inflected via
`eee.inflect` using `self._cfg.language`. Pass `backend=` to pin a specific backend instead of the registered chain.
Requires `eee_module=eee` at `GreekUtils` construction — `self._eee.inflect`
is used internally.

A hyphen between Greek letters shows the parts of a word, as textbooks write
`κατα-δύνω`. When the engine gives nothing for such a word, the loader and the
paradigm drill checks ask it for the word without the hyphen. The word keeps
its hyphen on screen, and a typed answer is right with or without it.

**Why not `inflect_slot` with PAD tags?** PAD.2S, PAD.2P etc. are
backend-internal identifiers from ancient-greek-backend-eee. `GreekUtils`
methods use `eee.inflect` with UD FEATS directly — the same level as
`_verb_forms`, `_noun_forms` etc.

### Vocabulary TSV (`ensure_file` + `load_vocab_tsv` / `load_inflected_vocab_tsv`)

For notebooks that show a vocabulary table and run word-quiz / word-drill
exercises, use this pair:

```python
# setup cell — define NB_DIR and NB_REMOTE once
from pathlib import Path as _Path
NB_DIR    = _Path(__file__).parent
NB_REMOTE = f"{cfg.raw_base}/2026_06_23"   # Codeberg raw URL for this lesson

# vocab load cell — flat vocab (Word/Translation columns)
VOCAB_WORDS = gu.load_vocab_tsv(
    "verbs.tsv", "nouns.tsv",          # one or more TSV filenames
    nb_dir=NB_DIR, remote_base=NB_REMOTE,
)
# → [{"form": "λύω", "meaning": "освобождать"}, ...]

# vocab load cell — inflected-text vocab (form/lemma/pos/context/meaning columns)
QUIZ_WORDS_RAW = gu.resolve_word_grammar(
    gu.load_inflected_vocab_tsv("vocab.tsv", nb_dir=NB_DIR, remote_base=NB_REMOTE),
    ag_backend, lang,
)
# → [{"form": "ἔγνω", "lemma": "γιγνώσκω", "pos": "verb", "context": "...",
#     "meaning": "узнал", "grammar_label": "..."}, ...]
```

`load_vocab_tsv` calls `ensure_file` for each filename, then concatenates the
`Word` / `Translation` columns into the standard vocab dict shape consumed by
`word_quiz_form` and `word_drill_form`. `load_inflected_vocab_tsv` is its
peer for inflected-text sources (Odyssey): same `ensure_file`-backed
local-then-remote loading, but the TSV's own `form`/`lemma`/`pos`/`context`/
`meaning` columns are returned as-is (nothing to remap, unlike the flat
case) — pair it with `resolve_word_grammar` to add `grammar_label`.

**`form`/`lemma` and `meaning`/`context` — a real distinction, not aliasing.**
`form` is the surface form being tested; `lemma` is the dictionary/citation
form used for lookup and paradigm generation. Flat vocab (`load_vocab_tsv`
above) has no inflection concept, so `lemma`/`context` are simply absent —
consumers (`word_quiz_feedback`, `build_grc_paradigm_table`) fall back to
`form`/`meaning`. Inflected-text vocab (e.g. Odyssey, built from
`load_inflected_vocab_tsv` + `resolve_word_grammar`) supplies a real `lemma`
that can differ from `form` — e.g. surface `ἔγνω` with lemma `γιγνώσκω` —
and `word_quiz_feedback` shows a "form → lemma" arrow in that case instead of
just the bare form. Don't "simplify" the vocab dict shape by dropping
`lemma`/`context` from the contract — inflected-text vocab needs them.

### Vocab selection table (`load_vocab_table` + `vocab_table`)

For notebooks that show a vocab table the student **selects rows from**
(paradigm-drill courses like ellinika_b — pick which nouns/verbs/adjectives
to practice), rather than the flat word-quiz/word-drill flow above, use this
pair instead — it works with a DataFrame, not the `form`/`meaning` dict
shape:

```python
# load cell
df_noun = gu.load_vocab_table(
    "nouns.tsv", nb_dir=notebook_dir, remote_base=RAW_BASE,
    ru_variant=True, language=language_selector.value,   # omit both for no ru variant
)

# table cell
table_noun = gu.vocab_table(df_noun)
```

`load_vocab_table` is the DataFrame sibling of `load_vocab_tsv` — same
`ensure_file`/local-then-remote resolution under the hood, but returns a raw
DataFrame (or `None` if no candidate file can be found, never raising) for
`mo.ui.table` display instead of `form`/`meaning` dicts. Pass `file_upload=`
(an `mo.ui.file()` widget) if the notebook lets a student override the
bundled TSV entirely; leave it unset for a fixed vocab table nothing can
override. `ru_variant=True` with `language="ru"` tries
`"<stem>_ru.<ext>"` first, falling back to *filename* when no such variant
exists. When *filename* is not local (molab, a notebook uploaded on its own,
an export without embedded data), the page downloads its lists, and it
downloads the variant too, in any language (1.33.0+): a later switch to
Russian finds it. When *filename* is local, no request is made: a page or
checkout that holds *filename* holds every file of the lesson.

`vocab_table` wraps `mo.ui.table(df, selection="multi", page_size=len(df),
wrapped_columns=list(df.columns), ...)` — every row on one scrollable page,
no pagination controls, since these tables are meant to be scanned/selected
from as a whole, not paged through. Every column wraps rather than
truncates long text (e.g. full-sentence phrase entries), derived
dynamically from the DataFrame's own columns rather than hardcoded, since
`mo.ui.table` raises `ValueError` on a named column that doesn't exist and
this table isn't always just `Word`/`Translation` (a `Type` column is also
used elsewhere). Returns `None` when `df` is `None` (mirror the
`nouns_not_found`-style fallback message pattern other tables use). Pass
`select_state=` (a 0-arg getter returning a persisted selection, or `None`
if nothing's persisted yet) for a table whose selection should survive
reactive re-runs — when the getter returns `None`, every row starts
selected; when it returns a list, that list is used as-is. Leave
`select_state` unset and pass `initial_selection=` directly for a plain
pass-through (e.g. `None` for nothing pre-selected).

**Vocab entry schema** (plain reference, not a `TypedDict` — see the note
above for why `lemma`/`context` are optional rather than a design flaw):

| Field           | Status   | Meaning                                              |
|-----------------|----------|-------------------------------------------------------|
| `form`          | required | surface form shown/tested                             |
| `meaning`       | optional | gloss (`meaning_en`/`meaning_el` variants also used)   |
| `lemma`         | optional | dictionary/citation form; falls back to `form`         |
| `context`       | optional | source/context line; falls back to `""`                |
| `pos`           | optional | `"noun"` / `"verb"` / `"adj"` / `"adv"` / etc.          |
| `grammar`       | optional | UD FEATS string (e.g. `"Case=Nom|Number=Sing"`)         |
| `grammar_label` | derived  | human-readable grammar, set by `resolve_word_grammar`   |
| `lexicon_tag`   | optional | source label under paradigm tables; the lexicons it names get a period tab |

**`ensure_file` behaviour:**

```python
path = gu.ensure_file("filename.tsv", nb_dir=NB_DIR, remote_base=NB_REMOTE)
```

- If the file already exists in `nb_dir` — returns its `Path` immediately.
- If missing — tries to download from `{remote_base}/{filename}`.
- On success — saves to `nb_dir` and returns the `Path`.
- **On failure (404, network error, etc.) — prints a one-line warning and
  returns `None`.** The cell continues; only callers that use the return value
  need to guard against `None`.

This means PDF links in homework cells gracefully degrade when the PDF has not
yet been uploaded to the remote — the notebook still loads, vocabulary cells
still run, and only the download warning appears in the kernel log.

- **On a static WASM page (Pyodide) a missing `.pdf` is not fetched:** it
  returns `None` at once, with no warning, and `ensure_files` does the same for
  each PDF in its list. The page's in-memory files are never served to the
  browser, so a copy there could not be opened; link a PDF by its remote
  address (as the lessons do) and do not read the returned path. Other file
  types are fetched as before, and so are PDFs on a desktop or molab run.

**`ensure_files` — concurrent variant, for a cell fetching several files at once:**

```python
fetched = await gu.ensure_files(
    "greek.md", "translations_ru.md", "ictus.html",
    nb_dir=NB_DIR, remote_base=NB_REMOTE,
)
greek_md = fetched["greek.md"]        # same Path-or-None contract as ensure_file
```

Only useful when the cell needs more than one file that might actually be
missing locally — each fetch that's already on disk resolves immediately
either way, so there's nothing to gain from concurrency there. Requires an
`async def` cell (marimo supports top-level `await` in cells natively — no
extra setup needed). Prefer plain `ensure_file` for a single file, or for a
loop over an unbounded/variable-length list where you don't want every fetch
in flight at once.

### Greek text input (`diacritics_text`)

A text input with its own diacritics button bar (polytonic or monotonic mark
set, from `GreekConfig.polytonic`). `.value` is the typed text as a plain
string. Assigning `.label` or `.placeholder` later updates the rendered widget
in place — no rebuild, so whatever the student already typed stays:

```python
answer = gu.diacritics_text(placeholder="γράψε τη λέξη", label="Απάντηση:")

# later, e.g. from a button's on_click:
answer.label = "Δεύτερη προσπάθεια:"
```

The mark buttons are off until the user presses the **Diacritics buttons** switch
(1.32.0+). The browser keeps the choice (`localStorage`, key `eee_dia_buttons`),
and one switch reaches every form on the page. `lang` picks the text of the
switch (`ru`/`en`/`el`, English without it); `word_write_question`,
`word_drill_widgets` and `paradigm_drill_widgets` pass their own `lang`:

```python
answer = gu.diacritics_text(placeholder="γράψε τη λέξη", lang="ru")  # switch: «Кнопки диакритики»
```

### Drill exercises

For custom exercise types — multiple fields per item, non-standard slots —
`GreekUtils` provides a pair of methods:

```python
# Build input widgets (call inside the cell that depends on clear_btn.value)
inputs_2d, rows = gu.make_item_drill_rows(
    items,                          # list of dicts
    ["field_a", "field_b"],        # keys to test per item
    meaning_key="meaning",          # key for the row prompt label (default: "meaning")
    placeholders=["sg…", "pl…"],   # hint text per field; shorter lists are extended with "…"
    use_diacritics=True,            # each field gets the diacritics bar, with the marks of the config
    lang="ru",                      # the text of the bar's switch
)
# rows is a list of mo.hstack widgets — splice into mo.vstack alongside buttons
# inputs_2d[i][j] is the input of item i, field j (mo.ui.text without use_diacritics); .value is its text
```

```python
# Check answers on submit
feedback = gu.check_item_drill(
    items, inputs_2d,
    ["field_a", "field_b"],
    field_labels=["sg", "pl"],      # display names per field (default: field key)
    meaning_key="meaning",
    strict=strict_switch.value,     # True/False override; None (default) uses config.compare_diacritics
) if submit_btn.value else []
# feedback is a list of mo.md(…) elements — pass to mo.vstack
```

Empty inputs are silently skipped. Wrong answers show the expected form inline.

**Clear-button pattern:** Inputs are Marimo UI state. To reset them on "Clear",
create them inside a cell that reads `clear_btn.value` as a dependency (`_dep = clear_btn.value`).
Re-execution recreates fresh `mo.ui.text` elements, resetting all fields.

### Word-form quiz (Odyssey-style)

For multiple-choice vocabulary quizzes where the student picks the correct
inflected form from a list of distractors — no backend needed:

```python
# No backend required — construct with mo only
gu = GreekUtils(mo_module=mo)

# Question cell: returns (radio_widget, word_dict)
answer_radio, w = gu.word_quiz_question(cv(), QUIZ_WORDS, lang_sel.value, random)

# Feedback cell: returns a marimo element
mo.vstack([answer_radio,
           gu.word_quiz_feedback(w, answer_radio.value, score(), lang_sel.value,
                                 build_paradigm_table=build_paradigm_table)])
```

This low-level feedback has no `title=` and no «Errors» button. Lessons use `word_quiz_widgets` and `word_quiz_form`, which have both.

The wrong answers are up to 3 other forms of that list. A word gets the same ones on every
call; the `random` argument only orders the options. A form that the typed check accepts for
the word, or that is shown with the same meaning and context, is never offered.

`QUIZ_WORDS` is a list of dicts with a required `"form"` key and usually
`"meaning"` / `"meaning_en"` / `"meaning_el"` (for multilingual labels). Inflected-text
vocab (Odyssey-style) may also include `"lemma"` and `"context"` — when `"lemma"`
is absent (flat vocab from `load_vocab_tsv`), consumers fall back to `"form"`.
`"pos"` (`"noun"`, `"verb"`, `"adj"`, `"adv"`) and `"grammar"` (UD FEATS string)
are also optional.

`build_paradigm_table` is an optional `(word_dict, lang=lang) -> str | None`
callable that returns an HTML paradigm table to display on a correct answer.
It runs as a local closure in the notebook (it needs access to `eee` and slot
configs) — pass it as a keyword argument, not as a `GreekUtils` method.

State cells (reactive graph, must live in the notebook):

```python
cv, set_cv = mo.state(None)                           # current word
score, set_score = mo.state({"correct": 0, "total": 0})
remaining, set_remaining = mo.state(None)
```

#### Compact multiple-choice quiz (3-cell API)

`word_quiz_widgets` + `word_quiz_form` replace the separate question cell,
feedback cell, and nav handler with 3 cells:

```python
# Cell 1 — state (12 values for full history navigation)
cv, set_cv                   = mo.state(None)
remaining, set_remaining     = mo.state(None)   # None = uninitialized
score, set_score             = mo.state({"correct": 0, "total": 0})
restore_entry, set_restore   = mo.state(None)
history, set_history         = mo.state([])
future, set_future           = mo.state([])
```

```python
# Cell 2 — widgets (must reference cv() and restore_entry() so marimo resets on each word)
_ = cv(); _ = restore_entry()
answer_radio, next_btn, prev_btn = gu.word_quiz_widgets(
    cv=cv(), remaining=remaining(), vocab=VOCAB,
    restore_entry=restore_entry(),
    history_len=len(history()),
)
```

```python
# Cell 3 — form (handler + display in one call; last expression in the cell)
gu.word_quiz_form(
    cv, set_cv, remaining, set_remaining,
    score, set_score, restore_entry, set_restore,
    history, set_history, future, set_future,
    answer_radio, next_btn, prev_btn,
    vocab=VOCAB,
    title="## Упражнение 1",
    build_paradigm_table=build_lexicon_tabs,  # optional — see below
)
```

Feedback appears immediately when the user selects a radio option. Clicking
"Следующий" before selecting an option re-renders in place without advancing.

`build_paradigm_table=` is optional (default `None`, just the ✓/✗ feedback
line, no table). Pass a `(word_dict, lang=lang) -> str | None` callable — e.g.
`build_lexicon_tabs` or `build_paradigm_table` from
["Ancient Greek paradigm tables"](#ancient-greek-paradigm-tables-odyssey-style)
below — and on a *correct* answer it renders the paradigm table underneath
the feedback line.
Three outcomes: table HTML → shown; `None` (lemma has no paradigm data at
all) → an explicit "`{form}` — отсутствует в парадигме `{lemma}`" fallback
line, never silence; an exception → the exception text, same as
`word_quiz_feedback`. Wrong answers never call it. Prefer `build_lexicon_tabs`
over the plain single-table `build_paradigm_table` here — it adds per-lexicon
tab selectors when a word is attested in more than one AG lexicon (homer/lxx/
morphgnt), falling back to a single table when there's only one.

---

### Write-the-word drill (3-cell API)

For exercises where the student types an inflected form — `word_drill_widgets`
+ `word_drill_form`:

```python
# Cell 1 — state
cv, set_cv                   = mo.state(None)
remaining, set_remaining     = mo.state(None)   # None = uninitialized
score, set_score             = mo.state({"correct": 0, "total": 0})
restore_entry, set_restore   = mo.state(None)
history, set_history         = mo.state([])
future, set_future           = mo.state([])
```

```python
# Cell 2 — widgets (must reference cv() and restore_entry() so marimo resets on each word)
_ = cv(); _ = restore_entry()
write_input, dia, check_btn, prev_btn, next_btn = gu.word_drill_widgets(
    cv=cv(), remaining=remaining(),
    restore_entry=restore_entry(),
    history_len=len(history()),
)
```

```python
# Cell 3 — form (handler + display in one call; last expression in the cell)
gu.word_drill_form(
    cv, set_cv, remaining, set_remaining,
    score, set_score, restore_entry, set_restore,
    history, set_history, future, set_future,
    write_input, dia, check_btn, prev_btn, next_btn,
    vocab=VOCAB,
    title="## Упражнение 2",
)
```

`VOCAB` is a list of dicts with `"meaning"` and `"form"` keys (and whatever
`meaning_key=` / `form_key=` name). The drill shuffles on first run and
again on restart. Prev/Next navigation replays history; the pre-fill
`restore_entry` shows the previous answer so the student can review it.

A correct check (1.9.1+, Check-button click *or* Enter) advances to the
next word immediately — no separate Next click needed, matching the
paradigm-drill family. Next still works as a manual "skip without
answering" or "advance past a wrong answer" control. Each Enter and each
«Check» tries the text once (1.33.0+): after a wrong try the right text
needs a new Enter or «Check», and ✓/✗ is for the tried text only (after
Prev or Next, for the answer kept for that word).

**Opt-in: "warn"-colored Check button + ◀/▶ nav icons (1.9.1+).** For a
`word_drill_form` caller that wants the same live "warn"-on-dirty Check
button `dirty_check_button` gives paradigm drills, plus ◀/▶ decorating
Prev/Next's own localized text (arrow pointing in the direction of
travel — e.g. `"◀ Prev"`, `"Next ▶"`) — add a `checked` state pair and
build the Check
button in its own cell via `word_drill_check_button`, same reason
`dirty_check_button` is kept out of `paradigm_drill_widgets`:

```python
# Cell 1 — state, add one more pair
checked, set_checked = mo.state(None)
```

```python
# Cell 2 — widgets, pass nav_icons=True; discard word_drill_widgets' own check_btn
write_input, dia, _plain_check_btn, prev_btn, next_btn = gu.word_drill_widgets(
    cv=cv(), remaining=remaining(), restore_entry=restore_entry(),
    history_len=len(history()), nav_icons=True,
)
```

```python
# Cell 2b — check button, in its own cell (recolors live as dia changes)
check_btn = gu.word_drill_check_button(dia, checked())
```

```python
# Cell 3 — form, thread get_checked/set_checked + nav_icons=True through
gu.word_drill_form(
    cv, set_cv, remaining, set_remaining,
    score, set_score, restore_entry, set_restore,
    history, set_history, future, set_future,
    write_input, dia, check_btn, prev_btn, next_btn,
    vocab=VOCAB, get_checked=checked, set_checked=set_checked, nav_icons=True,
)
```

Both defaults (`nav_icons=False`, `get_checked=None`/`set_checked=None`)
leave `word_drill_widgets`/`word_drill_form`/`word_drill_display` byte-for-
byte unchanged for every existing caller — this is entirely additive.
(1.10.0+) omitting `nav_icons` entirely on `word_drill_widgets`/
`word_drill_form` resolves it from `config.nav_icons` instead of hardcoding
`False` — see the `GreekConfig` table earlier in this doc.

`nav_icons=True` also hides (not just greys out) Prev/Next at a history
boundary — e.g. Prev is absent entirely on the first word, matching
`eee_footer`'s own prev/next-arrow convention. This is computed by
`word_drill_form` itself (`len(history) == 0`, the same condition
`word_drill_widgets` used to build `prev_btn` disabled) rather than read
back off the button objects — a real `mo.ui.button` has no readable
`.disabled` after construction, only an internal frontend arg. Its restart
button also switches to `"↺ Again"` (icon *before* text, matching
`make_renew_button`'s own convention) instead of `"Next ▶"` once the drill
is done, so it doesn't visually contradict the done screen's own "press
«Again»" text. Prev/Next always stay the first/last widgets in the row —
in `word_drill_display` that's true by construction (`[prev_btn, check_btn,
next_btn]`); `word_quiz_form` reorders around an optional `renew_btn`
specifically so it lands in the middle, not after Next, when `nav_icons`
is on (the default, non-icon row keeps its original order either way).

**Opt-in: reviewable done screen (1.9.1+).** By default the done screen
only offers restart (`↺`/localized "Again" text) — every quiz/drill type
built on the shared `_quiz_done_stop` helper has always worked this way.
Pass `show_prev_when_done=True` to `word_drill_form` to also keep Prev
working there, letting a finished drill still be reviewed instead of only
restarted:

```python
gu.word_drill_form(
    ..., vocab=VOCAB, nav_icons=True, show_prev_when_done=True,
)
```

No extra state needed — `_handle_prev`/`_make_future_entry` already treat
`cv=None` correctly (a "done" position is just another future-stack entry),
this only adds the missing button. Default `False` leaves every other
caller (Odyssey, and any `word_drill_form` call that doesn't pass it)
working exactly as before. (1.10.0+) omitting it entirely resolves from
`config.show_prev_when_done` the same way as `nav_icons` above.

(1.20.0+) `word_quiz_form` accepts the same `show_prev_when_done` keyword,
same convention (opt-in, default `False`, resolves from
`config.show_prev_when_done` when omitted) — until 1.20.0 it had no way to
keep Prev working on a finished quiz's done screen at all, unlike
`word_drill_form`.

**Opt-in: Errors button (1.24.0+; the two translation exercises 1.33.0+).**
`word_quiz_form`, `word_drill_form`, `stanza_match_form` and
`translation_presence_form` accept `retry_btn`: on the done screen it starts a
new round over just the words (stanzas, items) not passed, like the retry mode
of the paradigm drills below. A word is
not passed after any wrong pick, «Check» or Enter, also when the right answer
follows, and when it is skipped (1.33.0+; before, the last answer counted). Build
the button in its own cell from the history state, so that its disabled state
follows the answers, and pass it to the form:

```python
# own cell, after the state cell
retry_btn = gu.word_retry_button(history(), lang=lang)   # the same for all four forms
```

```python
gu.word_quiz_form(
    ..., vocab=VOCAB, retry_btn=retry_btn,
)
```

The form shows the button on the done screen only when a word was not passed.
The progress line of the new round counts that
round's words, and "Again" still starts over with the full `vocab`. Without
`retry_btn` the done screen is unchanged. Examples: Exercises 3 and 4 of
`examples/greek_exercise_notebook.py`, and both exercises of
`examples/interactive_text_notebook.py`.

**New selection (1.24.0+).** A notebook starts a quiz again for a new selection
by setting `remaining` to `None` (the `ellinika_b` chapters also clear `cv`).
`word_quiz_form` and `word_drill_form` then also empty the score, the answers and
the Prev history of the earlier round (`stanza_match_form` and
`translation_presence_form` do the same since 1.27.5). Before 1.24.0 these stayed: the first
question read "5 / 4 — correct: 1", Prev was on, and the Errors button could retry
words of the old selection. A notebook does not need to clear these states itself.

**Empty list (1.29.0+).** With an empty word list, `word_drill_form`,
`word_quiz_form`, `stanza_match_form` and the `*_paradigm_drill_form` helpers
show "The list is empty." in the interface language (label `list_empty_label`) in
place of the exercise. Before, the first three showed «...» for ever and the
paradigm drills showed their done screen. A notebook that has its own text for
"nothing selected" (`noun_empty`, `verb_empty`, ...) can keep it and not call the form.

**The title stays (1.33.0+).** With `title=`, every screen that takes the place
of the question keeps the heading: the done screen of all these forms, the empty
list, and the «choose more translators» warnings of the two translation
exercises. Before, the heading disappeared with the last question.

### Paradigm drill (3-cell API)

For exercises where the student fills in an entire paradigm at once (every
verb-tense form, every noun case) rather than one field — the high-level
sibling of Pattern C's hand-rolled `make_paradigm_form` recipe below.
`paradigm_drill_widgets` + `verb_paradigm_drill_form` / `noun_paradigm_drill_form`
/ `adjective_paradigm_drill_form` collapse that recipe's seven cells down to
three:

```python
# Cell 1 — state (the 10 mo.state() pairs, as one flat call)
(words, set_words, hist, set_hist, msg, set_msg, cap, set_cap,
 entered, set_entered, sub_cnt, set_sub_cnt, prev_cnt, set_prev_cnt,
 nxt_cnt, set_nxt_cnt, entercnt, set_entercnt, restart_cnt,
 set_restart_cnt) = gu.make_paradigm_drill_state(list(VERBS))
```

```python
# Cell 2 — widgets (form + Prev/Next/Restart) + check button, separately
cv = words()[0] if words() else None
tense = "present"
verb_meta = gu.verb_drill_meta(cv["form"], tense) if cv else None
form, prev_btn, nxt_btn, restart_btn = gu.paradigm_drill_widgets(
    labels=gu.verb_slot_labels(verb_meta.active_slots if verb_meta else None),
    values=entered().get(cv["form"]) if cv else None,
    history_len=len(hist()), remaining_len=len(words()),
)
check_btn = gu.dirty_check_button(form, cap, cv, "verb_word")
```

```python
# Cell 3 — handler + display in one call (last expression in the cell)
gu.verb_paradigm_drill_form(
    words, set_words, hist, set_hist, msg, set_msg, cap, set_cap,
    entered, set_entered, sub_cnt, set_sub_cnt, prev_cnt, set_prev_cnt,
    nxt_cnt, set_nxt_cnt, entercnt, set_entercnt, restart_cnt, set_restart_cnt,
    cv, form, check_btn, prev_btn, nxt_btn, restart_btn,
    vocab=VERBS, verb_meta=verb_meta, tense=tense, title="## Упражнение 5",
)
```

The state tuple from Cell 1 unpacks directly as the first 20 positional args
of Cell 3's call — same order, no repacking. `check_btn` is built in its own
cell (not bundled into `paradigm_drill_widgets`) because it depends on `cap`,
which changes on every check; bundling it would rebuild `form` from scratch
on each check and lose whatever the student just typed.

**Rebuilt widgets (1.24.0+).** Cell 2 builds `form` and the buttons again on
every run, and a new button starts at 0 clicks, while the drill keeps a count of
the clicks it has already handled. The drill sets that count back to 0 itself
when it gets a button (or a form) with no clicks, so no cell has to reset a
count. Before 1.24.0 a click on a rebuilt button was ignored until the button had
been clicked as often as its predecessor was (the second *Next* needed two
clicks, the third three). A notebook that must also run on 1.23.x or older
therefore keeps `set_prev_cnt(0)`, `set_nxt_cnt(0)` and `set_entercnt(0)` at the
end of Cell 2 and `set_sub_cnt(0)` in the cell that builds `check_btn`; on
1.24.0 and later these lines do no harm.

**Typed text across a change of language (1.29.0+).** A change of the interface
language builds the form of Cell 2 again, and the text typed but not yet checked
is lost. To keep it, pass `keep=` (a plain dict made in a cell that reads no
language) and `word=` (the identity of the current word) together with `lang=`:

```python
form, prev_btn, nxt_btn, restart_btn = gu.paradigm_drill_widgets(
    labels=labels, values=entered().get(cv["form"]) if cv else None,
    history_len=len(hist()), remaining_len=len(words()), lang=lang_sel.value,
    keep=typed_keep, word=cv["form"] if cv else None,
)
```

The new form takes the text of the form before it when the word and the number of
fields are the same and `lang` changed; in every other case it takes `values`, so
a new word, «Again», «Errors» and a new list start as before. Each widget with
`keep=` needs a dict of its own, also two widgets made by one function.

**Opt-in: ◀/▶/↺ nav icons (1.9.1+).** Pass `nav_icons=True` to both
`paradigm_drill_widgets` and the `*_paradigm_drill_form` call — same flag
and `"◀ Prev"`/`"Next ▶"`/`"↺ {restart_label}"` convention, and the same
"only Prev ever hides, Next never does" behavior, as
`word_drill_widgets`/`word_drill_form` (see "Write-the-word drill" above).
`paradigm_drill_widgets` builds `nxt_btn` unconditionally clickable
(`disabled=remaining_len < 1`, a bound the current-word-inclusive count
never actually reaches) — moving the sole remaining word straight to
"done" via Next works fine unscored, since this family has no per-word
score to get wrong on skip. Prev's hide condition is computed from `hist`
itself inside `_paradigm_drill_form` (matching the exact condition
`paradigm_drill_widgets` used to build it disabled — a real
`mo.ui.button` has no `.disabled` to read back after construction). The
row also reorders to `[prev_btn, check_btn, nxt_btn]` (Prev/Next first/
last, `check_btn` — still built separately via `dirty_check_button` —
flanked between them), instead of the default `[check_btn, prev_btn,
nxt_btn]`. Restart's icon comes from `paradigm_drill_widgets` alone
(nothing to pass on the form-call side for that part). Default `False`
leaves every existing caller's row and labels byte-for-byte unchanged.
(1.10.0+) omitting `nav_icons` entirely resolves it from `config.nav_icons`
instead of hardcoding `False` — see the `GreekConfig` table above if a
whole course wants this on everywhere.

**Opt-in: reviewable done screen (1.9.1+).** By default the done screen
only offers restart (plus retry-mistakes, if wired up) — every
`*_paradigm_drill_form` sibling has always worked this way. Pass
`show_prev_when_done=True` to also keep Prev working there, same
parameter name and convention as `word_drill_form`'s own opt-in above:

```python
gu.verb_paradigm_drill_form(
    ..., vocab=VERBS, verb_meta=verb_meta, tense=tense,
    show_prev_when_done=True,
)
```

(1.10.0+) omitting it entirely resolves from `config.show_prev_when_done`
the same way as `nav_icons` above.

Prev's click-handling itself is unconditional — it only ever depended on
`hist`, never on whether `words` is empty — so this flag controls only
whether `prev_btn` is *rendered* on the done screen. Default `False`
leaves every existing caller's restart-only (or restart+retry) done
screen unchanged.

`verb_meta` (from `gu.verb_drill_meta(cv["form"], tense)`) supplies
`active_slots` — the slots `verb_paradigm_drill_form` and
`verb_slot_labels` restrict the drill to, skipping any the backend has no
form for. In `MODERN_GREEK` a slot with no form in the aorist, simple
future, simple subjunctive or simple conditional first takes the form of the
continuous tense (`defective_fallback`): the aorist drill of `είμαι` asks for
`ήμουν`. A verb's testable slots vary by verb *and* tense (e.g. an Ancient
Greek verb with no passive aorist), unlike nouns' purely per-word
`active_cases`.
`create_verb_test_ui` computes this internally the same way
`create_noun_test_ui` computes `noun_meta` (see "Noun paradigm" below) —
pass it `tense` and read `.active_slots` off the form it returns.

For nouns, swap in `noun_paradigm_drill_form` and pass `noun_meta` (from
`gu.noun_drill_meta(cv["form"])` — active cases vary per word for pluralia
tantum) plus two independent toggles:

- `article: bool = True` — require the definite article in each answer
  (`False` checks the bare noun only).
- `indefinite: bool = False` — when `True`, `form`'s labels/slots must
  include one indefinite-article slot per singular case (indefinite
  articles don't inflect for plural), appended after the definite ones and
  always requiring the article regardless of `article`. Build the label
  list as `gu.noun_slot_labels(active_cases, lang=lang) + [f"{ind_prefix} {l}"
  for l in gu.noun_slot_labels(gu.noun_indef_cells(active_cases), lang=lang)]`
  (`ind_prefix` from your own UI strings, or hardcode `"Ind."` if the
  notebook is English-only). No-ops safely when `config.indef_articles` is
  unset (Ancient Greek) — fine to pass unconditionally from a notebook that
  doesn't branch on config itself.

For adjectives, swap in `adjective_paradigm_drill_form` and pass `adj_meta`
(from `gu.adjective_drill_meta(cv["form"], mode)` — active slots vary per
word, e.g. a defective adjective has fewer than the full 6/18) plus
`mode: str = "simple"` (nominative only, 6 slots — matches
`adjective_slot_labels("simple")`; anything else drills every case in
`config.adj_cases`).

For pronouns, swap in `pronoun_paradigm_drill_form` and pass `pron_meta`
(from `gu.pronoun_drill_meta(cv["form"], mode)`) plus the same `mode` as
adjectives — gendered pronouns only (`ίδιος`, `κανένας`, `αυτός`, ...;
`vocab` should be pre-filtered to `PRONOUN_LEMMAS_GENDERED` lemmas from
`modern_greek_inflexion_eee`). `mode="full"` tests `nom`/`gen`/`acc` only —
no pronoun has a vocative form. `pron_meta`'s active-slot filtering matters
more here than for adjectives: some gendered pronouns are singular-only
(`κανένας` has no plural at all), so without it the drill would show fields
with no possible correct answer at all, not just a rarely-empty one.

`noun_slot_labels`/`adjective_slot_labels`/`pronoun_slot_labels` all take
`lang: str = "en"` — routes through `get_slot_templates(..., terms_lang=lang)`,
backed by `data/labels/{noun,adj,pronoun}-{lang}.tsv`. Pass the notebook's
own `language_selector.value`; never hand-roll per-language label text in
the notebook itself.

`verb_meta`/`noun_meta`/`adj_meta`/`pron_meta` are optional (`= None`) as
of 1.7.3 — a caller that omits one gets the full, unfiltered slot/case list
for that word (`config.verb_slots`/`config.noun_cells`/the unfiltered
per-mode list) instead of `TypeError`. Still always compute and pass the
real one shown above: the fallback exists so a caller that *forgets*
degrades to a working-but-less-precise drill instead of crashing, not as a
sanctioned way to skip computing it.

For a verb-tense **selector** (which of present/imperfect/aorist/future/...
to test — distinct from `verb_slot_labels()`'s pronoun slot labels above),
build the dropdown options from `gu.tense_dropdown_options(lang=lang)` →
`{"Continuous Future (Συνεχής Μέλλοντας)": "future_continuous", ...}`,
backed by `data/labels/tense-{lang}.tsv`. Same rule: don't hardcode
per-language tense names in the notebook.

For the paradigm-drill widget's own **chrome** (test headings, Check-button
label, empty-state text, "TSV not found" messages — anything that isn't
grammar content) call `gu.ui_label(key, lang)`, backed by
`data/labels/ui-{lang}.tsv`. Unlike the label methods above this isn't
Config-scoped — the widget chrome is the same across courses. A notebook
that already has ~30 `t_ui("key", lang)` call sites scattered through its
cells doesn't need to touch every one: assign `t_ui = gu.ui_label` once
(after constructing `gu`) instead of defining a local `UI_STRINGS` dict +
`t_ui()` closure, and every existing call site keeps working unchanged.

Pressing Enter in any field locks it read-only until the reply for that
Enter comes back (correct → advance focus to the next field; wrong or last
field → just unlocks) — this recipe implements the reply side of that
protocol correctly, unlike Pattern C's raw `make_paradigm_form` recipe.

#### Retry-mistakes mode (optional, all POS, 1.9.0+)

Opt-in per-word wrong-answer tracking plus a button that restarts the round
over just the words missed. One more state call, one more (own) cell, and
four more kwargs on the Cell 3 call — everything above is unchanged if you
don't wire this in.

```python
# Cell 1b — alongside make_paradigm_drill_state, same cell or a new one
errors, set_errors, retry_cnt, set_retry_cnt = gu.make_error_tracking_state()
```

```python
# New cell, placed after check_btn's cell — own cell for the same reason
# check_btn is: errors() changes on every wrong attempt, and bundling this
# into the form-building cell would rebuild form from scratch (losing
# whatever the student just typed) on every mistake.
retry_btn = gu.retry_mistakes_button(errors(), lang=lang)
```

```python
# Cell 3 — same call as above, four more kwargs
gu.verb_paradigm_drill_form(
    words, set_words, hist, set_hist, msg, set_msg, cap, set_cap,
    entered, set_entered, sub_cnt, set_sub_cnt, prev_cnt, set_prev_cnt,
    nxt_cnt, set_nxt_cnt, entercnt, set_entercnt, restart_cnt, set_restart_cnt,
    cv, form, check_btn, prev_btn, nxt_btn, restart_btn,
    vocab=VERBS, verb_meta=verb_meta, tense=tense, title="## Упражнение 5",
    get_errors=errors, set_errors=set_errors,
    get_retry_cnt=retry_cnt, set_retry_cnt=set_retry_cnt, retry_btn=retry_btn,
)
```

A wrong attempt — a wrong Check click or a wrong per-field Enter — increments
that word's count in `errors` (a `{word: count}` dict); an empty attempt
never counts. Scoped to "this round": the whole dict clears when a new round
starts (restart or retry-click) but not mid-round, so a mistake later
self-corrected within the same round still counts and stays retry-eligible.
`retry_mistakes_button` disables itself when `errors` is empty. Clicking it
starts a fresh round over exactly the words with a nonzero count — same
shuffling/history/progress machinery as a normal restart, just over a
smaller vocab. The number of words with a mistake (`❌ N`) appears next to the
progress line once nonzero, and as `❌ words-with-a-mistake /
this-round's-size` on the done screen, next to the retry button.

`get_errors`/`set_errors`/`get_retry_cnt`/`set_retry_cnt`/`retry_btn` are all
`None` by default — omit all five and the drill behaves exactly as it did
before 1.9.0. Noun/adjective/pronoun take the identical five kwargs on their
own `*_paradigm_drill_form` calls.

#### `lang` on the Cell 3 call (1.9.0+)

All four `*_paradigm_drill_form` calls also take `lang: str = "ru"` — pass
the notebook's own `language_selector.value`. It only affects the wrong-
answer feedback text built by `check_verb_test`/`check_noun_test`/
`check_adjective_test`/`check_pronoun_test` ("entered ..., must be ...", the
noun checker's "article missing"/"noun ..." variants, etc.) — it does
*not* touch `meaning_label`/`title`/`done_message`, which stay caller-
supplied per-call the same as before. Before 1.9.0 this text was always
English regardless of the notebook's language; omitting `lang` now degrades
to Russian (matching this library's own default elsewhere), not English —
pass it explicitly for an EN/EL notebook.

---

### Ancient Greek paradigm tables (Odyssey-style)

For notebooks that show inflection paradigm tables for Ancient Greek words
across multiple lexicons (Homer, LXX, MorphGNT, UniMorph):

```python
from eee_project import build_grc_paradigm_table, build_grc_lexicon_tabs

# Backends — typically set up in a shared cell
ag_backend  = AncientGreekBackend(lexicons=["homer", "lxx", "morphgnt"])
ag_homer    = AncientGreekBackend(lexicons=["homer"])
ag_lxx      = AncientGreekBackend(lexicons=["lxx"])
ag_morphgnt = AncientGreekBackend(lexicons=["morphgnt"])
um_backend  = UniMorphBackend(language="grc")

# Create closures once at notebook startup — bound to the backends
build_paradigm_table = eee.build_grc_paradigm_table(ag_backend, um_backend)
build_lexicon_tabs   = eee.build_grc_lexicon_tabs(
    ag_backend, um_backend,
    lexicons={"homer": ag_homer, "lxx": ag_lxx, "morphgnt": ag_morphgnt},
)

# Then in display cells:
html = build_paradigm_table(word_dict)   # single table, word-quiz compatible
html = build_lexicon_tabs(word_dict)     # multi-tab table across lexicons
```

`build_grc_paradigm_table(ag_backend, um_backend, *, lang="ru")` returns a closure:

```python
build_paradigm_table(w, *, _backend=None, _cap=None) -> str | None
```

- `w` — word dict with `"pos"` (`"noun"`, `"verb"`, `"adj"`, `"pronoun"`),
  `"form"` (the tested form to highlight), optionally `"lemma"` (dictionary
  form the paradigm is built from — falls back to `"form"` when absent) and
  `"lexicon_tag"` (caption fallback)
- `_backend=` — override which AG backend inflects (defaults to `ag_backend`)
- `_cap=` — override the caption text shown below the table
- For nouns: falls back to UniMorph when the AG backend returns no forms
- Returns `None` when POS is unsupported or no forms are found at all

`build_grc_lexicon_tabs(ag_backend, um_backend, *, lexicons, el_backend=None, lang="ru")` returns a closure:

```python
build_lexicon_tabs(w, *, lang=None) -> str | None
```

- `lexicons` — `dict[str, backend]` mapping lexicon name to its per-lexicon
  backend instance (e.g. `{"homer": ag_homer, "lxx": ag_lxx, "morphgnt": ag_morphgnt}`)
- A lexicon is tried only when the word's `"lexicon_tag"` names it in double
  quotes (e.g. `'ancient-greek["homer", "lxx"]'`), and it gets a table only when
  it has the exact form: several tables show as CSS radio tabs, one as a header
  and a table
- With no such table, a noun that `ag_backend` has no forms for shows its UniMorph
  paradigm, if that has the form; else the result is `None`
- Highlights the cell that matches `w["form"]` in every table
- `lang` of a call (`ru`/`en`/`el`) labels that result; without it the builder's
  `lang` does. The quiz functions pass their own `lang`; `render_gloss_panel`
  passes the word only, so build the tabs in a cell that reads the language
- Drop-in compatible: pass as `build_paradigm_table=build_lexicon_tabs` to
  `word_quiz_feedback` or `word_quiz_form`

Both closures cache slot templates internally — call the factory once at
notebook startup, not once per word.

Runnable demo (one word form period by period, with a language menu and a
word that only UniMorph has): `examples/ancient_greek_notebook.py`, or
`make -C examples notebook-grc`.

#### Modern Greek table (`build_modern_paradigm_table`)

`build_modern_paradigm_table(el_backend, *, lang="ru")` is the Modern Greek
counterpart of `build_grc_paradigm_table` and returns a closure of the same
shape, `build_paradigm_table(w) -> str | None`. It normalizes the word's
polytonic Ancient `lemma` to monotonic Modern (`poly_to_mono`) before
inflecting. Nouns and adjectives show Nom/Gen/Acc/Voc (no dative) × sg/pl.
Verbs show present, imperfect, aorist, θα-future (simple and continuous),
να-subjunctive and imperative over 6 persons, in separate Active and Passive
tables, with the θα/να particle inside the form cell. A cell that has no form
shows —, and a tense with no form at all gets no column. It returns `None` when
the Modern backend yields no forms (a lemma with no Modern reflex gets no
Modern rung). With `hide_if_absent=True`, as the lessons call it, a noun also
needs its nominative, genitive and accusative singular, or it returns `None`
(1.33.1+). It shares the Ancient Greek renderer's HTML styles.

#### Which lexicon confirms a form (`grc_lexicon_sources`)

`grc_lexicon_sources(w, *, lexicons) -> list` returns the sorted names of the
`lexicons` (the same dict as above) whose complete `paradigm()` for
`w["lemma"]`/`w["pos"]` contains `w["form"]` — the data for a "which lexicon
confirms this form" badge. The comparison ignores case, accents and breathings
(and the movable-nu parenthesization), so a sentence-initial capital or an
accent shift in connected speech still matches. It checks the complete
paradigm, participles included, not only the cells of the compact table. It
returns `[]` for a POS outside `LEXICON_TAG_POS`.

Two independent POS sets of `eee_project` steer the Odyssey lesson notebooks.
Changing one never implies changing the other:

- `LEXICON_TAG_POS = {"noun", "verb", "adj", "pronoun"}` — the POS values that
  get a lexicon-coverage badge at all. `LEXICON_TAG_POS_ALIASES =
  {"adj": "adjective"}` maps a short POS code of that set to the string the
  paradigm lookup expects (only `adj` needs it).
- `TRANSLATION_PRESENCE_CONTENT_POS = {"noun", "verb", "adj", "adv", "name"}` —
  the POS values that count as content words for the translation-presence
  exercise. Function words (particles, conjunctions, prepositions, pronouns)
  are left out on purpose: "is this function word reflected in the
  translation" is not a meaningful question for a literary translation.

`gu.balance_presence_items(items, *, no_ratio=0.5, n=10, by_translator=False)`
picks the session of the translation-presence exercise from the judged rows
(`items` come from `gu.build_translation_presence_items`): half "no" items and
half "yes" items, `n` in all. By answer alone, a translator whose rendering
omits many words supplies most of the "no" half, so most of the session (one
translator can supply 7 of 10 items). With `by_translator=True` (new in 1.26.0)
each pick, "no" items first, goes to the translator with the fewest items so far,
so the totals differ by at most one when every translator has enough rows. It
needs a numeric `n`. It is off by default, so a notebook that does not pass it is
unchanged:

```python
TP_ITEMS = gu.balance_presence_items(items, n=SESSION_SIZE, by_translator=True)
```

#### Translator choice in the two translation exercises

The stanza match (`stanza_match_widgets` / `stanza_match_form`) and the exercise "the word in the translation"
(`build_translation_presence_items` / `translation_presence_form`) take `valid_translators=`, the translators they may
use. New in 1.26.0: a notebook can let the learner choose them.

- `gu.translator_multiselect(translators, lang)` is a `mo.ui.multiselect` of the translators, every one selected at the
  start (`full_width=True`, new in 1.30.3, puts the label above it, for a narrow screen). Its `.value` is the list of the chosen translator keys; a crib key (`interlinear_<lang>`) shows as its label; the
  label of the selector is the UI label `translators_selector_label`. Pass `.value` as `valid_translators=` to every call
  of the exercise, and read it in the cell that resets the exercise, so that a new choice starts a new session.
- `stanza_match_form(..., valid_translators=choice.value, translator_choice=True)`: the exercise needs at least 2
  translators (each option of the strophe → translation direction comes from another translator). With fewer, the form
  shows the warning `stanza_match_min_translators` in place of the exercise and starts or changes nothing. Without
  `translator_choice=True` the form is as before. `stanza_match_widgets` needs no flag.
- `translation_presence_form(..., valid_translators=choice.value)`: with an empty choice the form shows the warning
  `presence_min_translators`. Build `items` from the same choice. A choice that leaves no reviewed row still shows the
  message `presence_empty_label`, as without a choice.
- Next with no answer (both forms, since 1.27.6): nothing advances, and the click is not counted again at the next
  answer (before 1.27.6 that answer jumped on at once, without its feedback). The form sets the same word again, so the
  buttons are built new; in the presence quiz the "show the original" switch goes back to the translation.
- A stanza dict may hold `margin_glosses`, `{translator: {line_index: [(word, meaning), ...]}}` (what
  `interactive_text(notes=)` takes for one translator). The exercises do not show these notes: they belong to the text
  widget. An exercise quotes a translator's text without the stars that mark the notes.

```python
choice = gu.translator_multiselect(TRANSLATORS, lang)   # a cell of its own; every translator is selected at the start
gu.stanza_match_widgets(cv=..., remaining=..., stanzas=STANZAS, lang=lang, valid_translators=choice.value)
gu.stanza_match_form(..., stanzas=STANZAS, lang=lang, valid_translators=choice.value, translator_choice=True)
items = gu.build_translation_presence_items(rows, vocab, STANZAS, valid_translators=choice.value)
gu.translation_presence_form(..., items=items, lang=lang, valid_translators=choice.value)
```

Live: the [Interactive Text demo](https://eee-project.codeberg.page/eee-project/interactive-text/) (source
`examples/interactive_text_notebook.py`) runs both exercises with a choice of translators; its session of "the word in
the translation" is drawn with `balance_presence_items(..., by_translator=True)` from Odyssey I.1–5 in Pope's and
Murray's translations. Every part of the demo follows the interface language (since 1.27.8; the text section and the stanza
match since 1.27.7): the dropdown labels come from the label files, and so do the translators. English has a literal
rendering and the same with margin notes, Russian a подстрочник, Zhukovsky and Veresaev, Greek a word-for-word rendering
and Polylas, all from `greek-knowledge-eee` (`texts/odyssey/translations_{ru,el}.md`); the margin notes are English only.
The word-in-the-translation exercise and the `mixed_language_notes` section use the same translators. The lesson's answer
key has few «no» rows for them (2 for Russian, 4 for Greek), so a balanced session is short: 4 items in Russian, 8 in Greek.

#### A real dropdown instead of `build_grc_lexicon_tabs`'s CSS picker

`build_grc_lexicon_tabs`'s multi-lexicon picker is CSS-only (no JS runs in
`mo.Html()` output at all in this codebase — not `<script>` tags, not
inline `onXXX` attributes either), built from hidden radios plus a
`<details>`/`<summary>` dropdown. That means it can never *auto-close* on
pick — clicking one of its `<label>` options only changes which radio is
`:checked`, with nothing available to also close the `<details>` the way a
real dropdown would. For a genuinely closing dropdown, use these three
functions instead — same lexicon/period resolution, but returning data
instead of a pre-rendered CSS-hack string, so the caller builds a real
`mo.ui.dropdown` (an actual browser `<select>`):

Two `GreekUtils` methods wrap the whole word-resolve → tables → dropdown →
render flow, so a notebook's own cells stay short (the same relationship
`render_gloss_panel` has to `build_grc_lexicon_tabs`) — don't hand-roll this
per notebook:

```python
# Factory — same construction-time arguments as build_grc_lexicon_tabs,
# called once at notebook startup:
build_period_tables = eee.build_grc_period_tables(
    ag_backend, um_backend,
    lexicons={"homer": ag_homer, "lxx": ag_lxx, "morphgnt": ag_morphgnt},
)

# Cell 1 — depends on whatever drives word selection (e.g.
# text_widget.widget.selected_word) so it reruns on a new word. A plain
# assignment displays nothing on its own (same convention as this
# codebase's own bridge/lang_sel cells) -- `panel` needs its own
# bare-expression line to actually render:
period_tables, period_selector, panel = gu.render_gloss_selector(
    QUIZ_WORDS_RAW, text_widget.widget.selected_word, build_period_tables, lang=lang_sel.value,
)
panel
return period_tables, period_selector

# Cell 2 — takes period_selector as its own parameter (not just
# period_tables) so marimo reruns THIS cell -- and only this one -- the
# moment the dropdown's value changes. Call as the cell's own bare last
# expression, same as render_gloss_panel, with the lang= of cell 1:
gu.render_gloss_table(period_tables, period_selector, lang=lang_sel.value)
```

`gu.render_gloss_selector(quiz_words_raw, selected_word, build_period_tables, lang="ru", keep=None)`
→ `(period_tables, period_selector, panel)`. `period_tables` the
`build_grc_period_tables` result (below), or `None` when the word doesn't
resolve or has no tables; `period_selector` a real `mo.ui.dropdown` when
2+ periods attest the form, else `None`; `panel` the gloss text + era
caption + dropdown, ready to display. `keep` (new in 1.29.0), a plain dict made
in a cell that reads no language (each widget with `keep=` needs a dict of its
own, also two widgets made by one function), keeps the picked period when the
panel is built again for the same word, e.g. after a change of the interface
language; another word starts with the first period, also when the reader comes
back to a word. The dropdown names the periods in `lang` (since 1.29.0; before,
always in English).

`gu.render_gloss_table(period_tables, period_selector, lang="en")` — the chosen
period's header + description + table (or nothing, if the word has no
tables at all); `lang` (new in 1.29.0) is the language of the header and the
description. `render_gloss_sheet` passes its own `lang`.

`gu.render_gloss_sheet(gloss_panel, period_tables, period_selector, *, selected_word, click_seq=0, lang="ru", sheet_below_px=750, note=None)`
(new in 1.26.0) — shows the panel and the table as ONE sheet, in place of the bare
expressions of the two cells above. On a phone, the table of a form sits far
below the poem, so the reader has to scroll down after every tap; the sheet
fixes this. On a wide page (viewport of `sheet_below_px` pixels or more) it
is a block under the text, as before. On a narrower one, once a word is
chosen it is a sheet fixed to the bottom of the screen (at most 55% of its
height, scrolling inside), with a close button that works with CSS only;
choosing a word again, also the same word, shows it again. While the sheet
is open it hides the "made with marimo" badge (since 1.27.2): on a static or
WASM page marimo draws that badge at the bottom right, above every cell
output, and it covered the end of the last line of the sheet and its close
button. Cell 1 then shows
nothing (it ends with `return gloss_panel, period_selector, period_tables`),
and the cell that shows the sheet takes `period_selector` as a parameter, for
the same reason as `render_gloss_table`:

```python
# Cell 1 -- builds, shows nothing:
period_tables, period_selector, gloss_panel = gu.render_gloss_selector(
    QUIZ_WORDS_RAW, text_widget.widget.selected_word, build_period_tables, lang=lang_sel.value,
)
return gloss_panel, period_selector, period_tables

# Cell 2 -- shows panel and table as one sheet; reruns on a word click and on a dropdown pick:
gu.render_gloss_sheet(
    gloss_panel, period_tables, period_selector, lang=lang_sel.value,
    selected_word=text_widget.widget.selected_word, click_seq=text_widget.widget.click_seq,
    note=text_widget.widget.selected_note,
)
```

`note` is the margin note a reader tapped in the translation (see
`interactive_text(..., translation=, notes=)` above): when it is not empty the
sheet shows the note, the word, its meaning and the label "Margin note", in
place of the panel and the table; the sheet is open for a note as for a word.

A browser keeps the state of a checkbox while marimo reruns the cell, so
the sheet changes its root tag (`div` / `section`) with every click: a
different tag is a new element, and a sheet that the reader closed is open
again for the next word.

Lower-level, if a notebook genuinely needs to build the tables/dropdown/table
itself instead of using the two methods above:

`build_grc_period_tables(ag_backend, um_backend, *, lexicons, el_backend=None, lang="ru", require_lexicon=None)`
returns a closure `build_period_tables(w) -> list[tuple[str, str]] | None`.
Same arguments, same `require_lexicon`/Modern-rung/error-isolation semantics
as `build_grc_lexicon_tabs` — returns `[(period_key, table_html), ...]`
(e.g. `[("homer", "<table>...</table>"), ("modern", "<table>...</table>")]`)
instead of one HTML blob, or `None` when no lexicon attests the exact form.

`grc_period_options(tables, lang="en") -> dict[str, str]` — display-label →
period-key, for the dropdown's `options=` (e.g. `{"Epic Greek · c. 800–700 BCE":
"homer", "Modern Greek · 16th c.–present": "modern"}`). The names and dates are
the rows `grc_period_*` of `ui-{lang}.tsv`, the same ones that
`build_grc_lexicon_tabs`'s own CSS picker shows (in the `lang` of its call, else
of its builder); a lexicon without a row keeps its name.

`render_grc_period_table(tables, period=None, lang="en") -> str` — the chosen
period's description (rows `grc_lex_descr_*`) + table (plus a name/dates header
when there's only one period, since then there's no dropdown to show it
elsewhere). Falls back to `tables`' first entry when `period` is `None` or isn't
present in `tables`.

### Filtering `QUIZ_WORDS_RAW` and coverage highlighting

For inflected-text lessons (Odyssey-style) offering a lexicon filter
(current/Homer/all words), use these instead of hand-rolling the filter
predicates per notebook — the previous per-lesson `_has_displayable_form`/
`_in_homer`/`_words_for_coverage` trio was identical boilerplate duplicated
across every Odyssey lesson:

```python
QUIZ_WORDS = eee.filter_grc_quiz_words(
    QUIZ_WORDS_RAW, filter_mode.value,
    build_paradigm_table=build_paradigm_table,
    lexicons={"homer": ag_homer, "lxx": ag_lxx, "morphgnt": ag_morphgnt},
)
eee.add_labels(QUIZ_WORDS)

WORDS_COMBINED = eee.grc_coverage_words(
    QUIZ_WORDS_RAW, SHOW_COVERAGE.value,
    build_paradigm_table=build_paradigm_table,
    lexicons={"homer": ag_homer, "lxx": ag_lxx, "morphgnt": ag_morphgnt},
)
```

- `filter_grc_quiz_words(words_raw, mode, *, build_paradigm_table, lexicons)`
  — `mode="none"`: no filtering. When `mode` names a lexicon key in `lexicons`
  (e.g. `"homer"`, `"lxx"`, `"morphgnt"`) — the same `lexicons` dict passed to
  `build_grc_lexicon_tabs` above — keep only words whose tested surface form
  actually appears in *that lexicon's own* paradigm (not merely the combined
  paradigm). Any other mode (the "current lexicon" default): just the
  highlighted-form check (not `#f97316` irregular/absent) against the combined
  `build_paradigm_table(w)`.
- `grc_coverage_words(words_raw, mode, *, build_paradigm_table, lexicons)`
  — same filter semantics, but returns a `set[str]` of *normalized surface
  forms* for poem-text highlighting instead of a filtered word-dict list.
  `mode=None` (Python `None`, not the string `"none"`) means highlighting
  is off — empty set.
- Both take the *same* `build_paradigm_table`/`lexicons` you already have in
  scope from Pattern B/setup — no new backend wiring needed.

### Stanza translations & interactive poem text (Odyssey-style)

For a lesson showing a Greek poem alongside a translator picker, with
clickable vocabulary words in the Greek text:

```python
text_widget = eee.interactive_text(
    mo,
    lines=stanza["lines"],
    clickable=CLICKABLE_FORMS,
    homer_words=HOMER_WORDS if SHOW_HOMER.value else set(),
    ictus_html=RHYTHM_HTML,
    show_ictus=SHOW_ICTUS.value,
)

translation = eee.find_stanza_translation(stanza["ref"], translations[trans_selector.value])
```

- `interactive_text(mo, *, lines, clickable, homer_words=None, word_classes=None, css=None, ictus_html=None, show_ictus=True, wrap=False, translation=None, notes=None, two_columns_from_px=600, keep=None)`
  — returns a real `mo.ui.anywidget` rendering `lines` with vocabulary words
  as permanent clickable spans. A panel cell that reacts to word clicks must
  take the *widget*, not this call's return value, as a parameter and read
  `.widget.selected_word` (bumped alongside `.widget.click_seq` on every
  click, including repeat-clicks on the same word). `clickable`/`homer_words`
  are iterables of normalized surface forms, e.g. from `grc_coverage_words`
  (`mode="none"` for "all words", `mode="homer"` for the Homer-only subset).
  Requires `anywidget`.
  `word_classes={css_class: forms}` generalizes `homer_words` to any number
  of highlight sets (`homer_words=X` is shorthand for
  `word_classes={"homer": X}`); a clickable token in a set gets that CSS
  class on its `.gk-word` span. The widget ships a style only for `.homer`,
  so a further set needs no widget or JS change — just its rule, passed as
  `css=` (a `<style>` emitted by another cell can't reach the widget:
  marimo mounts anywidgets in a shadow root). The rule lands after `.homer`
  but before the selected-word style, so it can override `.homer` while a
  clicked word keeps its highlight:

  ```python
  eee.interactive_text(
      mo, lines=stanza["lines"], clickable=CLICKABLE_FORMS,
      word_classes={"homer": HOMER_WORDS, "lxx": LXX_WORDS},
      css=".eee-itext .gk-word.lxx{background:#e3f0e3;color:#1d1d1b}",
  )
  ```

  Class names must be plain CSS identifiers; anything else, or the reserved
  `gk-word`/`active`, raises `ValueError` — also for a set that is empty.

  **Dark theme.** The widget's own highlights (`.homer`, the selected word and
  the selected note) are pale, so each carries dark text of its own; the page's
  text is light in marimo's dark theme and would disappear on them. A `css=`
  rule that sets a pale `background:` needs a `color:` for the same reason, as
  in the example above. Where the browser knows `light-dark()`, the hover, focus
  and star colours switch to lighter blues on a dark page (and stay as they were
  on a light one).

  `wrap=True` (new in 1.26.0) is for a narrow screen. By default each line stays on one row
  (`white-space: nowrap`), so the widget cannot be narrower than its longest
  line: put it in a row next to a translation on a phone and the translation
  is pushed off the screen. With `wrap=True` every line is its own block that
  wraps inside the box it is given, and its continuation rows are indented (a
  hanging indent), so the reader can tell a wrapped row from the next line of
  the poem. Line height in wrap mode is 1.5 (2 in the default mode, which has
  no wrapped rows to keep apart); a `css=` rule such as
  `.eee-itext.wrap{line-height:1.7}` changes it. Everything else, the
  clickable words, `homer` and the other highlight sets, the ictus markup and
  `selected_word`, works as before.

  `translation=` and `notes=` (new in 1.26.0) draw the translation in the same widget, so the
  poem and its translation fit any screen width and share one selection.
  `translation` is the translator's text for the whole stanza, a list of
  lines; their number need not equal the number of Greek lines (a free verse
  translation, a prose translation), which is why the translation is one card
  and not a line beside each Greek line. The card stands beside the Greek when
  the box that holds the widget is at least `two_columns_from_px` wide (a
  container query: what counts is the width the notebook gives the widget, not
  the width of the window) and under it when narrower; `None` (the default)
  draws the Greek text alone. Use it with `wrap=True`. All translation text is
  HTML-escaped.

  `notes` is the translator's margin notes, `{line_index: [(word, meaning), ...]}`.
  The star (`*`) of a translation line is not drawn; when the line has a note for
  it, the word before the star is a link (in a link's colour, with a dotted
  underline) that is clickable like a Greek word (the k-th star of
  a line belongs to the k-th note of that line). A tap on it sets
  `.widget.selected_note` to `{"line": i, "k": k, "word": ..., "meaning": ...}`,
  clears `selected_word`, and bumps `click_seq`; a tap on a Greek word clears
  `selected_note`. The note is not printed under its line: the panel of the word
  shows it (`GreekUtils.render_gloss_sheet(..., note=text_widget.widget.selected_note)`),
  so a tap on a linked word explains it where a tap on a Greek word does. The stanza match and the exercise "the word in the translation" also show a translator's text without the stars (the options, the revealed answer and the quoted text alike); they do not show the notes: those belong to the text widget. A
  lesson that lets the reader hide the translation gives the translator dropdown
  a blank entry (`mo.ui.dropdown(..., allow_select_none=True)`) and passes
  `translation=None` when its value is `None`:

  ```python
  choice = trans_selector.value  # None: the blank entry
  text_widget = eee.interactive_text(
      mo, lines=stanza["lines"], clickable=CLICKABLE_FORMS, wrap=True,
      translation=None if choice is None else stanza["translations"][choice].split("\n"),
      notes=stanza.get("margin_glosses", {}).get(choice, {}),
  )
  mo.vstack([
      mo.hstack([stanza_selector, trans_selector], justify="start", wrap=True, gap=1.5),
      text_widget,
  ])
  ```

  `keep=` (new in 1.29.0) is a plain dict of the notebook, made in a cell that
  reads no language, e.g. `kept_text = {}`. Without it the widget starts with
  nothing selected every time it is built again: after a change of the interface
  language, of the translator or of a switch. With it, a new widget with the same
  `lines` starts with the clicked word (when it is still clickable) and the same
  `click_seq`, so a sheet that the reader closed stays closed; a clicked margin
  note stays only with the same translation. Other lines (a new stanza) start
  with nothing selected. Each widget with `keep=` needs a dict of its own, also
  two widgets made by one function.

  Runnable demo (clickable words, overlapping sets, `css=` on/off, a
  click-reactive panel, and `wrap=True` with `translation=`/`notes=` and
  `render_gloss_sheet` set up as a lesson sets them up: a stanza dropdown and
  a translation dropdown with a blank entry in one wrapping row, an interface
  language that changes the labels and the meanings of the sheet while the
  clicked word and the picked period stay (`keep=`), and two stanzas, the
  second with a translation of 2 lines for 3 Greek lines and its own notes):
  `examples/interactive_text_notebook.py`, or `make -C examples notebook-itext`.
- `resolve_clicked_word(words_raw, selected_form) -> dict | None` — map the
  token that `interactive_text` reports in `.widget.selected_word` (tags and
  edge punctuation stripped; case, accents and breathings kept) back to its
  entry in the vocabulary list `words_raw`. It tries an exact match on `form`
  first, and only then a match that ignores accents and breathings
  (`norm_grc_surface`): that second key can merge two different words that
  differ only by a breathing (ὅ and ὁ, οἳ and οἱ), so it is the fallback, not
  the primary lookup. Returns `None` for an empty token or when nothing
  matches.
- `parse_stanza_text(md, *, ref_prefix="### ")` / `parse_stanza_translations(md, *, ref_prefix="### ")`
  — parse a `greek.md`-style poem file and a `translations.md`-style
  translator file (`## <translator name>` sections, each holding
  `<ref_prefix><ref>` stanza blocks) into `{ref: lines}` and
  `({translator: {ref: text}}, {translator: description})` respectively. A
  translator's stanza block must have exactly as many lines as the matching
  Greek stanza — callers zip them positionally.
- `find_stanza_translation(ref, translations, *, allow_coarse_fallback=True)`
  — look up `ref` in one translator's `{ref: text}` dict (a value from
  `parse_stanza_translations`'s first return value), falling back to a
  coarser stored range that fully contains it when there's no exact match.
  Needed because some translators are transcribed against wider "equivalent
  passage" spans than a lesson's own `greek.md` stanza split (e.g. Pope's
  couplets don't line-break the same way the source text does) — a bare
  `translations.get(ref)` would silently return nothing for those. Returns
  `"—"` when no match or containing range exists. Pass
  `allow_coarse_fallback=False` for a translator whose stored ranges are
  expected to already align with the course's own split (e.g. a
  word-for-word interlinear crib) — for those, a coarse match means extra,
  unrelated lines from a neighboring stanza, not a genuine equivalent
  passage, so it's better to show `"—"` than the wrong text. `interlinear_ru`
  was re-split per lesson stanza from the start; `interlinear_en`/
  `interlinear_el` shared Pope's own coarser "equivalent passage" boundaries
  until greek-knowledge-eee's KB was re-split to match (2026-09-28) — check
  each translator's actual KB granularity before assuming "interlinear"
  means fine-grained, since a future new translator or lesson could
  reintroduce the same gap.
- `interlinear_translator_key(lang)` — the translator-dict key for `lang`'s
  word-for-word interlinear crib (`"interlinear_ru"`, `"interlinear_en"`,
  `"interlinear_el"`, ...), matching `greek-knowledge-eee`'s own
  `## interlinear_{lang}` section naming. Use this instead of hardcoding the
  string when building a language-aware translator picker — a mismatch here
  (a notebook assuming a different name than the KB actually uses) silently
  makes that option show no text instead of erroring. The stanza match and
  the exercise "the word in the translation" show such a key by the
  `interlinear_label` of its language, not by the key; a picker built from
  the keys does the same with `ui_label('interlinear_label', lang)`.
- `strip_comment_lines(text)` — drop any `<!-- ... -->` line from a
  translator's stanza text (e.g. an interlinear translator's echoed Greek
  source line); a no-op for text with no such lines.

### Comments tied to words of the poem (Kavafis-style language notes)

For a lesson that comments on places of a poem and wants each comment to
light up the words it is about, with every comment staying visible under the
text:

```python
MIX_ROWS = gu.load_language_notes(nb_dir=notebook_dir, remote_base=RAW_BASE)
```

```python
mo.vstack([trans_selector, eee.mixed_language_notes(
    mo, stanzas=STANZAS, translator=trans_selector.value,
    notes=MIX_ROWS, lang=language_selector.value,
)])
```

- `language_notes.tsv` — one row per commented place: a `fragments` column
  (the poem's own words the comment is about; several fragments separated
  by ` | `) and the comment itself in one column per UI language:

  ```
  fragments	ru	el	en
  θυμωμένο Ποσειδώνα | άγριο Ποσειδώνα	<comment in Russian>	<comment in Greek>	<comment in English>
  ```

- `GreekUtils.load_language_notes(*, nb_dir, remote_base=None)` — reads that
  file into a list of row dicts, every column as written. Same
  local-then-remote resolution as `load_vocab_tsv`: a missing file is
  downloaded from `remote_base` when given, otherwise `FileNotFoundError`.
- `mixed_language_notes(mo, *, stanzas, translator, notes, lang="en", heading=None, hint=None, block_id="mx")` —
  returns a `mo.Html`: the Greek lines in a left column and the chosen
  translation in a right one (under the Greek lines when the block is too
  narrow to give it 14rem, as on a phone), then the block's heading and hint, then one
  card per row (its fragments in bold, then its comment in `lang`). Choosing
  a card highlights its fragments in the Greek text; all cards stay visible.
  `stanzas` is the list the lesson notebooks build —
  `[{"ref": ..., "lines": [...], "translations": {translator: "line\nline"}}]`;
  a stanza the `translator` lacks shows `"—"`, and a version with fewer lines
  than the Greek is padded so the next stanza stays level.
  - **Matching** compares `norm_grc_surface` forms: accents, breathings and
    edge punctuation don't matter, case does. Every occurrence of a fragment
    in the text is highlighted. A word belongs to one comment only: when a
    fragment overlaps words an earlier row (or earlier fragment) already
    holds, it claims nothing — so give the rows disjoint fragments
    (`language_notes_problems`, below, tells you which ones).
  - **Plain HTML/CSS** (hidden radio inputs + sibling selectors): the
    highlight is instant, there is no widget, and the choice survives
    redrawing the block with another translation or language.
  - **`block_id`** (default `"mx"`) prefixes the element ids (`mxr0`, ...) and
    the radio group's name. Two blocks on one page need different ones, or
    their radios join one group and their ids collide; it must be a plain
    identifier (letters, digits, `-`, `_`; starting with a letter), else
    `ValueError`. The default reproduces the markup of a single block exactly.
  - **Heading and hint** default to the generic `language_notes_heading` /
    `language_notes_hint` rows of `ui-{lang}.tsv` ("Language notes" and
    "Choose a comment and the words it is about are highlighted in the
    text.", in en/ru/el). A lesson with its own wording passes `heading=` and
    `hint=` (markdown): the Kavafis lessons pass
    `gu.ui_label("mixed_language_heading", lang)` and
    `gu.ui_label("mixed_language_hint", lang)`, rows whose text is about
    Cavafy's mixed learned (katharevousa) and everyday (demotic) language.
- `language_notes_problems(lines, notes)` — the fragments the block would show
  as nothing. `lines` is every line of the poem, `notes` the rows of
  `language_notes.tsv`. `[]` means every fragment occurs in the poem and none
  is refused; otherwise one dict per problem,
  `{"row": i, "fragment": text, "problem": "not in the text" | "overlaps", "holder": j}`
  (`row` and `holder` are 0-based indexes into `notes`; `holder` is the note
  that already held a word of an overlapping fragment — the same note for an
  earlier fragment of its own, `None` for "not in the text"). It runs the very
  matcher the block uses, so a lesson's data checker or a test calls it
  instead of re-implementing the rule, e.g.
  `assert not eee.language_notes_problems([ln for s in STANZAS for ln in s["lines"]], MIX_ROWS)`.

  Runnable demo (Odyssey 1.1–2 with two renderings and three notes in
  en/ru/el, a translation picker and a UI-language picker): the second half
  of `examples/interactive_text_notebook.py`, or
  `make -C examples notebook-itext`.

---

## Pattern C — `make_paradigm_form` (paradigm drill notebooks)

**Use when:** The student fills in a full inflection paradigm (verb conjugation
or noun declension) — one text field per slot — rather than a single answer.

```python
from eee_project import make_paradigm_form
```

`make_paradigm_form(mo, labels)` returns a `mo.ui.anywidget` whose
`.widget.values` is a list of strings (one per label). Use it as the input
surface; wire submission via a button cell that reads `.widget.values`.
Pass `polytonic=False` (or better, `polytonic=config.polytonic` — this is
exactly what `paradigm_drill_widgets` does automatically) to limit the
diacritics bar to acute accent + diaeresis for Modern Greek content, instead
of the full polytonic mark set (default `True`, unchanged behavior).

As in `diacritics_text`, the mark buttons are off until the user presses the
**Diacritics buttons** switch (1.32.0+); `lang` picks the text of the switch:

```python
form = make_paradigm_form(mo, ["1 sg:", "2 sg:"], polytonic=False, lang="ru")
```

The typed text reaches `.widget.values` 300 ms after the last key and, since
1.29.0, also at once when a field loses focus. So a button clicked right after
typing reads the typed text. Before, such a click could read the older text.

The buttons below use `on_click=lambda v: (v or 0) + 1`. `eee.increment_counter`
is that same function, exported so a notebook can write
`on_click=eee.increment_counter` instead of repeating the lambda.

### Verb paradigm (6 slots)

```python
# Cell 1 — state
w4t, set_w4t     = mo.state(list(WORDS))
hist, set_hist   = mo.state([])
msg, set_msg     = mo.state("")
cap, set_cap     = mo.state(None)
sub_cnt, set_sub = mo.state(0)
prev_cnt, set_prev = mo.state(0)
nxt_cnt,  set_nxt  = mo.state(0)
prev_btn = mo.ui.button(label="Предыдущее", on_click=lambda v: (v or 0) + 1)
nxt_btn  = mo.ui.button(label="Следующее",  on_click=lambda v: (v or 0) + 1)
return (cap, hist, msg, nxt_btn, nxt_cnt, prev_btn, prev_cnt,
        set_cap, set_hist, set_msg, set_nxt, set_prev, set_sub, set_w4t,
        sub_cnt, w4t)
```

```python
# Cell 2 — form (resets widget when word changes)
cv = w4t()[0] if w4t() else None
verb_form = make_paradigm_form(mo, ["1 sg:", "2 sg:", "3 sg:", "1 pl:", "2 pl:", "3 pl:"])
check_btn = mo.ui.button(label="Проверить", on_click=lambda v: (v or 0) + 1)
set_sub(0)
return check_btn, cv, verb_form
```

```python
# Cell 3 — submit (fires on Проверить)
from types import SimpleNamespace as _NS
if (check_btn.value or 0) > sub_cnt():
    set_sub(check_btn.value)
    if cv:
        set_cap(_NS(verb_word=cv["Word"], tense="present",
                    value=list(verb_form.widget.values)))
return
```

```python
# Cell 4 — CHECK (computes verb_ok + verb_fb; downstream cells depend on these)
_c = cap()
verb_ok = False
verb_fb = ""
if cv and _c and getattr(_c, "verb_word", None) == cv["Word"]:
    verb_ok, verb_fb = gu.check_verb_test(cv["Word"], _c, "present")
return verb_fb, verb_ok
```

```python
# Cell 5 — PASS (advances when correct)
if verb_ok:
    set_hist(hist() + [cv])
    set_w4t([w for w in w4t() if w["Word"] != cv["Word"]])
    set_msg(f"✅ {cv['Word']} — {cv['Translation']}")
    set_cap(None)
return
```

```python
# Cell 6 — PREV / NEXT navigation
if (nxt_btn.value or 0) > nxt_cnt():
    set_nxt(nxt_btn.value); set_cap(None); set_sub(0)
    if w4t() and cv:
        set_hist(hist() + [cv])
        set_w4t([w for w in w4t() if w["Word"] != cv["Word"]])

if (prev_btn.value or 0) > prev_cnt():
    set_prev(prev_btn.value); set_cap(None); set_sub(0)
    if hist():
        _p = hist()[-1]
        set_hist(hist()[:-1])
        set_w4t([_p] + [w for w in w4t() if w["Word"] != _p["Word"]])
return
```

```python
# Cell 7 — display
if not w4t():
    _out = mo.md("**✅ Все глаголы пройдены!**")
else:
    _fback = mo.md(verb_fb) if verb_fb else mo.md("")
    _out = mo.vstack([
        mo.md(f"Перевод: **{cv['Translation']}**") if cv else mo.md(""),
        verb_form,
        mo.hstack([check_btn, prev_btn, nxt_btn], justify="end"),
        _fback,
    ])
_out
return
```

### Noun paradigm (8 slots, with article validation)

Use `gu.create_noun_test_ui([cv])` to get `noun_meta` with `.active_cases`;
pass `[f"{n} {c}:" for n,c in noun_meta.active_cases]` as labels.
Pass `article=True` to `check_noun_test` — the library validates the definite
article against `_AG_ARTS` using the backend's gender information. No separate
article stripping or lookup table is needed in the notebook.

```python
# Cell 2 — form
cv = w4t()[0] if w4t() else None
_, _, noun_meta = gu.create_noun_test_ui([cv] if cv else [])
_ac = getattr(noun_meta, "active_cases", [])
noun_form = make_paradigm_form(mo, [f"{n} {c}:" for n, c in _ac])
check_btn = mo.ui.button(label="Проверить", on_click=lambda v: (v or 0) + 1)
set_sub(0)
return check_btn, cv, noun_form, noun_meta
```

```python
# Cell 4 — CHECK
from types import SimpleNamespace as _NS
_c = cap()
noun_ok = False
noun_fb = ""
if cv and _c and getattr(_c, "test_word", None) == cv["Word"]:
    _snap = _NS(test_word=_c.test_word, is_pluralia_tantum=_c.is_pluralia_tantum,
                active_cases=_c.active_cases, value=[v.strip() for v in _c.value])
    noun_ok, noun_fb = gu.check_noun_test(cv["Word"], _snap, article=True)
return noun_fb, noun_ok
```

### Notes

- The widget includes a shared polytonic diacritics bar above the fields.
- `.widget.values` is a plain `list[str]`; all 6/8 values are `""` on init.
- Paste is handled correctly: active diacritic marks are not applied to pasted
  text (Chrome's `insertFromPaste` inputType is whitelisted).
- Requires `anywidget`; raises `ImportError` if not installed.
- Pressing Enter in any field locks it read-only client-side until
  `.widget.focus_request` replies with that field's current
  `.widget.submit_count` as `request_id` (see `make_paradigm_form`'s
  docstring) — this recipe above never does, since it only reacts to the
  Check button, so an Enter press here just locks and self-releases after
  3s with no other effect. Harmless, but if you want Enter to actually
  advance focus, don't hand-roll it on top of this recipe — use the
  "Paradigm drill (3-cell API)" recipe above, which already implements the
  reply side of this protocol correctly.
- An Enter that only confirms the text of an input method (its keydown has
  `isComposing`, or `keyCode` 229) is left to the browser and submits
  nothing (1.29.0+), here and in `diacritics_text`.
- A reply may carry `"note": [line, ...]` (new in 1.27.0): plain-text lines that the
  form draws right under the field the Enter came from, so on a phone the message is
  under the field being typed in, not under all the rows. A hand-rolled reply can do this:

  ```python
  form.widget.focus_request = {"request_id": req_id, "advance_to": None,
                               "note": ["❌ [Nom. Sg.]: noun \"λάθος\", must be μήνυμα"]}
  ```

  The form scrolls the lines into view when they are off the screen and removes them
  when the field is edited or when a reply without a `note` comes for it.
- Since 1.30.1 the "Paradigm drill (3-cell API)" recipe shows every message of a wrong
  answer under its field, on Check and on Enter, and writes no copy below the buttons.
  Its reply holds `"notes"` (one list of lines per field) and `"values"` (the checked
  answers; a field edited since then gets no line). A message that belongs to no field,
  such as an empty form, still shows below the buttons.

---

## Decision summary

```
One backend for the language?
  Standard exercise format (verb/noun/adjective quiz)?
    Modern Greek → GreekUtils(mg, mo, pd, eee_module=eee)
    Ancient Greek → GreekUtils(ag, mo, eee_module=eee, config=ANCIENT_GREEK)
  Word-form multiple-choice quiz (Odyssey-style, no backend)?
    compact: → GreekUtils(mo_module=mo) + word_quiz_widgets + word_quiz_form
    low-level: → word_quiz_question + word_quiz_feedback (no «Errors» button)
  Write-the-word drill (typed input, history navigation, no backend)?
    → GreekUtils(mo_module=mo) + word_drill_widgets + word_drill_form
  Custom display / non-standard UX?
    → get_slot_templates + inflect_slot   (or inflect for raw UD)
Two backends for the same language?
  → register both with backend= names, set_chain for fallback
  → pass backend= to get_slot_templates and inflect_slot in each table section
Need to know which backend resolved a form?
  → inflect_traced
Need to compare student input against correct forms?
  → greek_compare(student, correct, diacritics=config.compare_diacritics)
Drill data comes from a TSV with pre-computed slot answers?
  → gu.load_slot_drill(path, {field: ud_feats_dict, ...}, pos)
Custom drill (multiple fields per item, all shown at once)?
  → gu.make_item_drill_rows + gu.check_item_drill
Multi-field drill with Prev/history?
  → expand items to flat VERB_ENTRIES (one per field) + word_drill_widgets + word_drill_form
Need a readable label for a UD FEATS string?
  → fmt_ud_feats(grammar_str, lang)
Want Google Analytics in the notebook?
  → load_ga_config(__file__) + ga_config= on eee_topbar; add ga.json to .gitignore
Need to manage lesson nav config + GA together (molab or local)?
  → ConfigStore.from_url(codeberg_raw_url, ga={...})  (molab — fetch TSV at startup)
  → ConfigStore.from_file(__file__)                    (local dev — index.tsv + ga.json)
Paradigm table for an Ancient Greek word-form quiz?
  → build_grc_paradigm_table(ag, um) + build_grc_lexicon_tabs(ag, um, lexicons={...})
  → pass build_lexicon_tabs as build_paradigm_table= to word_quiz_feedback or word_quiz_form
Student fills in a full paradigm (verb conjugation / noun declension)?
  → make_paradigm_form(mo, labels) + check_verb_test / check_noun_test (Pattern C)
```
