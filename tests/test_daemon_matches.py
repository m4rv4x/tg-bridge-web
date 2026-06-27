import os
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault("TELEGRAM_API_ID", "1")
os.environ.setdefault("TELEGRAM_API_HASH", "dummy")

stub_database = ModuleType("app.database")
setattr(stub_database, "async_session", None)
setattr(stub_database, "get_enabled_rules", None)
sys.modules.setdefault("app.database", stub_database)

stub_models = ModuleType("app.models")
setattr(stub_models, "ForwardLog", object)
sys.modules.setdefault("app.models", stub_models)

from app.daemon import _matches


def make_rule(**overrides):
    data = {
        "all_keywords": [],
        "any_keywords": [],
        "exclude_keywords": [],
        "min_length": 0,
        "max_length": 0,
        "regex": "",
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def test_matches_requires_all_keywords_case_insensitively():
    rule = make_rule(all_keywords=["Hello", "WORLD"])

    assert _matches(rule, "say hello to the world") is True
    assert _matches(rule, "say hello only") is False


def test_matches_accepts_any_keyword_when_one_is_present():
    rule = make_rule(any_keywords=["alerts", "warning"])

    assert _matches(rule, "daily warning digest") is True
    assert _matches(rule, "daily digest") is False


def test_matches_rejects_excluded_keywords_and_respects_length_bounds():
    rule = make_rule(exclude_keywords=["ban"], min_length=5, max_length=12)

    assert _matches(rule, "allowed text") is True
    assert _matches(rule, "banned text") is False
    assert _matches(rule, "tiny") is False
    assert _matches(rule, "this message is too long") is False


def test_matches_applies_regex_filter_when_configured():
    rule = make_rule(regex=r"id-\d+")

    assert _matches(rule, "match id-42 now") is True
    assert _matches(rule, "match identifier now") is False