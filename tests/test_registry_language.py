"""The registry builds backends without arguments; analyze() and list_lemmas() get each call's language."""
from unittest.mock import MagicMock, patch

import eee_project as eee
import eee_project._registry as _reg


class LanguageBackend:
    """Takes its language as an argument of analyze() and list_lemmas()."""

    def analyze(self, form, language=None):
        return [{"lemma": language, "pos": "noun", "tag": "N", "features": {}}]

    def list_lemmas(self, pos, language=None):
        return [language]


class ConstructorBackend(LanguageBackend):
    """Would take a language in its constructor if the registry passed one."""

    def __init__(self, language: str = "unset"):
        self.language = language


class PlainBackend:
    """Takes no language at all; the registry must call it as before."""

    def analyze(self, form):
        return [{"lemma": "plain", "pos": "noun", "tag": "N", "features": {}}]

    def list_lemmas(self, pos):
        return ["plain"]


def test_entry_point_backend_is_built_without_arguments():
    ep = MagicMock()
    ep.name = "la"
    ep.load.return_value = ConstructorBackend

    with patch("importlib.metadata.entry_points", return_value=[ep]):
        backend = _reg.get_backend("la")
        assert backend.language == "unset"
        assert [r["lemma"] for r in eee.analyze("puella", language="la")] == ["la"]
        assert eee.list_lemmas("noun", language="la") == ["la"]


def test_analyze_passes_language_to_backend_that_names_it():
    _reg.register_backend("la", LanguageBackend())
    assert [r["lemma"] for r in eee.analyze("puella", language="la")] == ["la"]


def test_list_lemmas_passes_language_to_backend_that_names_it():
    _reg.register_backend("la", LanguageBackend())
    assert eee.list_lemmas("noun", language="la") == ["la"]


def test_backend_without_language_parameter_is_called_as_before():
    _reg.register_backend("grc", PlainBackend())
    assert [r["lemma"] for r in eee.analyze("form", language="grc")] == ["plain"]
    assert eee.list_lemmas("noun", language="grc") == ["plain"]


def test_chain_passes_language_to_backends_that_name_it():
    _reg.register_backend("la", LanguageBackend(), backend="named")
    _reg.register_backend("la", PlainBackend(), backend="plain")
    _reg.set_chain("la", ["named", "plain"])
    assert eee.list_lemmas("noun", language="la") == ["la", "plain"]


def test_builtin_without_signature_gets_no_language():
    assert _reg.takes_language(int) is False


def test_traced_lookup_without_chain_passes_language():
    _reg.register_backend("xx", LanguageBackend())
    assert [e.lemma for e in eee.list_lemmas_traced("noun", "xx")] == ["xx"]


class InflectEcho:
    """Returns the language it receives, so a missing language shows in the forms."""

    def inflect(self, lemma, features, pos, language=None):
        return {f"{language}:{lemma}"}


def test_chain_and_named_backend_pass_language_to_inflect():
    _reg.register_backend("la", InflectEcho(), backend="named")
    _reg.set_chain("la", ["named"])
    assert eee.inflect("puella", {"Number": "Sing"}, "noun", language="la") == {"la:puella"}
    assert eee.inflect("puella", {"Number": "Sing"}, "noun", language="la", backend="named") == {"la:puella"}
