# -*- coding: utf-8 -*-
"""Traducoes da interface. Para adicionar um idioma: crie auto/locales/<codigo>.py com um dict STRINGS
(copie en.py) e inclua o codigo em LANGUAGES. Chaves que faltarem usam o ingles.

O idioma escolhido fica na variavel de ambiente TURBOTRAVEL_LANG, que o processo de conversao herda."""
import importlib
import os

LANGUAGES = {"pt": "Português", "en": "English", "es": "Español"}
DEFAULT = "en"
ENV = "TURBOTRAVEL_LANG"

_cache = {}


def _load(code):
    if code not in _cache:
        try:
            _cache[code] = importlib.import_module("auto.locales." + code).STRINGS
        except ImportError:
            _cache[code] = {}
    return _cache[code]


def _settings_file():
    base = os.environ.get("APPDATA")
    return os.path.join(base, "TurboTravel", "lang.txt") if base else None


def system_language():
    """Idioma da interface do Windows (pt/en/es); None se nao der para saber."""
    try:
        import ctypes
        primary = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0xFF
    except Exception:
        return None
    return {0x16: "pt", 0x09: "en", 0x0A: "es"}.get(primary)


def current():
    code = os.environ.get(ENV)
    if code in LANGUAGES:
        return code
    path = _settings_file()
    try:
        with open(path, encoding="utf-8") as f:
            code = f.read().strip()
    except (OSError, TypeError):
        code = None
    if code not in LANGUAGES:
        code = system_language() or DEFAULT
    os.environ[ENV] = code
    return code


def set_language(code, remember=True):
    if code not in LANGUAGES:
        return
    os.environ[ENV] = code
    path = _settings_file()
    if remember and path:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(code)
        except OSError:
            pass


def t(key, **kw):
    text = _load(current()).get(key)
    if text is None:
        text = _load(DEFAULT).get(key, key)
    try:
        return text.format(**kw) if kw else text
    except (KeyError, IndexError, ValueError):
        return text
