"""Перевірки перекладів (lang.py). Запуск:  python -m pytest"""
import re
import string
from pathlib import Path
from types import SimpleNamespace

import pytest

import lang
from core import CHARGING, DRAINING, power_message, power_tip

DRAIN = {"online": True, "charging": False, "charge_mw": 0, "discharge_mw": 22000}


@pytest.fixture(autouse=True)
def restore_language():
    before = lang._current
    yield
    lang.set_lang(before)


def fields(text):
    return {name for _, name, _, _ in string.Formatter().parse(text) if name is not None}


@pytest.mark.parametrize("key", lang.TEXTS)
def test_every_text_has_both_languages_with_the_same_values(key):
    texts = lang.TEXTS[key]
    assert set(texts) == set(lang.LANGS)
    assert all(texts.values())
    assert fields(texts["uk"]) == fields(texts["en"])


@pytest.mark.parametrize("key", lang.TEXTS)
def test_english_has_no_cyrillic(key):
    assert not re.search("[а-яіїєґʼ]", lang.TEXTS[key]["en"], re.I)


@pytest.mark.parametrize("langid, expected", [
    (0x0422, "uk"),      # українська
    (0x0409, "en"),      # англійська (США)
    (0x0415, "en"),      # польська: свого перекладу немає → англійська
    (0x0407, "en"),      # німецька
])
def test_language_follows_windows(monkeypatch, langid, expected):
    monkeypatch.delenv("USBPEEK_LANG", raising=False)
    kernel32 = SimpleNamespace(GetUserDefaultUILanguage=lambda: langid)
    monkeypatch.setattr(lang.ctypes, "windll", SimpleNamespace(kernel32=kernel32), raising=False)
    assert lang.detect() == expected


def test_variable_overrides_windows(monkeypatch):
    kernel32 = SimpleNamespace(GetUserDefaultUILanguage=lambda: 0x0422)
    monkeypatch.setattr(lang.ctypes, "windll", SimpleNamespace(kernel32=kernel32), raising=False)
    monkeypatch.setenv("USBPEEK_LANG", "EN ")
    assert lang.detect() == "en"
    monkeypatch.setenv("USBPEEK_LANG", "xx")      # невідома мова: вирішує Windows
    assert lang.detect() == "uk"


def test_english_messages():
    lang.set_lang("en")
    title, body, warn = power_message(CHARGING, DRAINING, DRAIN)
    assert warn and "can't keep up" in title and "22.0 W" in body
    assert "22 W" in power_tip(DRAIN)


@pytest.mark.parametrize("code", lang.LANGS)
def test_warning_icon_exists(code):
    lang.set_lang(code)
    assert (Path(lang.__file__).parent / lang.t("warn_icon")).is_file()


@pytest.mark.parametrize("code", lang.LANGS)
def test_usb_warning_fits_two_lines(code):
    """Windows показує ~4 рядки: швидкість + ⚠ (до двох рядків, ~38 знаків кожен) + порт."""
    lang.set_lang(code)
    assert len("⚠ " + lang.t("usb_warn", best=lang.t("rate_10g"))) <= 60
