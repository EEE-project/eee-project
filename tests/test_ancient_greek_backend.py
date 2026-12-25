"""
Integration tests for the Ancient Greek (grc) backend via eee public API.

Requires ancient-greek-backend-eee installed (dev dependency).
The backend is auto-discovered via the eee_project.backends.v1 entry point.
"""
import pytest

import eee_project as eee
from eee_project import ANCIENT_GREEK, GreekUtils


def test_grc_in_supported_languages():
    assert "grc" in eee.supported_languages()


def test_inflect_verb():
    result = eee.inflect(
        "λύω",
        {"VerbForm": "Fin", "Tense": "Aor", "Voice": "Act",
         "Mood": "Ind", "Person": "1", "Number": "Sing"},
        "verb",
        language="grc",
    )
    assert "ἔλυσα" in result


def test_inflect_noun():
    result = eee.inflect(
        "θεός",
        {"Case": "Nom", "Number": "Sing", "Gender": "Masc"},
        "noun",
        language="grc",
    )
    assert "θεός" in result


def test_inflect_adjective():
    result = eee.inflect(
        "ἀγαθός",
        {"Case": "Nom", "Number": "Sing", "Gender": "Fem", "Degree": "Pos"},
        "adjective",
        language="grc",
    )
    assert "ἀγαθή" in result


_LYO_1SG = {"present": "λύω", "imperfect": "ἔλυον", "aorist": "ἔλυσα", "perfect": "λέλυκα", "future": "λύσω"}


@pytest.mark.parametrize("tense", sorted(ANCIENT_GREEK.tense_feats))
def test_verb_drill_accepts_the_1sg_of_each_tense(tense):
    gu = GreekUtils(eee_module=eee, config=ANCIENT_GREEK)
    assert gu.check_verb_slot("λύω", tense, 0, _LYO_1SG[tense])


def test_verb_drill_perfect_rejects_the_pluperfect():
    gu = GreekUtils(eee_module=eee, config=ANCIENT_GREEK)
    assert not gu.check_verb_slot("λύω", "perfect", 0, "ἐλελύκη")
