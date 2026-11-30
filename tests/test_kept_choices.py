"""KeptChoices: what the reader chose on a lesson page, kept over a change of the interface language."""

import pandas as pd

import eee_project
from eee_project import KeptChoices

TABLE = pd.DataFrame({"Word": ["ένα", " δύο ", "τρία"]})
ALL = [{"Word": "ένα"}, {"Word": "δύο"}, {"Word": "τρία"}]


def test_it_is_a_dict_and_exported():
    kept = KeptChoices()
    assert isinstance(kept, dict) and kept == {}
    assert "KeptChoices" in eee_project.__all__


def test_two_pages_share_nothing():
    first, second = KeptChoices(), KeptChoices()
    first.keep("tense")("present")
    assert second == {}


def test_keep_stores_the_new_value_under_its_name():
    kept = KeptChoices()
    on_tense, on_switch = kept.keep("tense"), kept.keep("indefinite")
    on_tense("present")
    on_switch(False)
    on_tense("aorist")
    assert kept == {"tense": "aorist", "indefinite": False}


def test_label_is_the_label_of_the_kept_value():
    kept = KeptChoices(tense="aorist")
    assert kept.label({"Present": "present", "Aorist": "aorist"}, "tense", "Present") == "Aorist"
    assert kept.label({"Настоящее": "present", "Аорист": "aorist"}, "tense", "Настоящее") == "Аорист"


def test_label_is_the_default_when_nothing_fits():
    options = {"Present": "present", "Aorist": "aorist"}
    assert KeptChoices().label(options, "tense", "Present") == "Present"
    assert KeptChoices(tense="future").label(options, "tense", "Present") == "Present"


def test_ticked_rows_follow_the_table_order_and_ignore_spaces_in_the_table():
    kept = KeptChoices(verb=["τρία", "δύο"])
    assert kept.ticked_rows(TABLE, "verb") == [1, 2]


def test_ticked_rows_is_none_without_a_table_or_a_tick():
    assert KeptChoices(verb=["δύο"]).ticked_rows(None, "verb") is None
    assert KeptChoices().ticked_rows(TABLE, "verb") is None
    assert KeptChoices(verb=[]).ticked_rows(TABLE, "verb") is None


def test_ticked_rows_is_empty_when_no_kept_word_is_in_the_table():
    assert KeptChoices(verb=["άλλο"]).ticked_rows(TABLE, "verb") == []


def test_a_new_tense_gives_the_ticked_rows():
    kept = KeptChoices()
    assert kept.rows_for_new_tense(TABLE, "present", ALL) is None  # the first call only notes the tense
    assert kept.rows_for_new_tense(TABLE, "present", ALL) is None
    assert kept.rows_for_new_tense(TABLE, "aorist", [{"Word": "τρία"}]) == [2]
    assert kept.rows_for_new_tense(TABLE, "aorist", ALL) is None


def test_a_new_tense_brings_back_the_words_taken_out_of_the_round():
    kept = KeptChoices()
    kept.rows_for_new_tense(TABLE, "present", ALL)
    kept.take_out(ALL, "ένα")
    kept.take_out(ALL[1:], "δύο")
    assert kept.rows_for_new_tense(TABLE, "aorist", ALL[2:]) == [0, 1, 2]


def test_a_tick_by_hand_ends_the_return_of_words():
    kept = KeptChoices()
    kept.rows_for_new_tense(TABLE, "present", ALL)
    kept.take_out(ALL, "ένα")
    assert kept.rows_for_new_tense(TABLE, "aorist", ALL[2:]) == [2]  # «δύο» was unticked by hand


def test_take_out_starts_a_new_round_for_other_words():
    kept = KeptChoices()
    kept.rows_for_new_tense(TABLE, "present", ALL)
    kept.take_out(ALL, "ένα")
    kept.take_out(ALL[2:], "τρία")  # not the words left after the last call: a new round
    assert kept.rows_for_new_tense(TABLE, "aorist", []) == [2]  # «ένα» of the old round stays out


def test_a_new_tense_without_a_table_notes_the_tense():
    kept = KeptChoices()
    kept.rows_for_new_tense(None, "present", [])
    assert kept.rows_for_new_tense(None, "aorist", []) is None
    assert kept.rows_for_new_tense(TABLE, "aorist", ALL) is None
