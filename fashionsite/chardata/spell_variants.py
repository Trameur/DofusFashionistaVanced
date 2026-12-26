# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Spell variant pairs from spell_variants.json."""
# A player equips one spell from each pair. Touch and Retro have no variants.
import json
import os

_PATH = os.path.join(os.path.dirname(__file__), 'spell_variants.json')
_CACHE = None


def _load():
    global _CACHE
    if _CACHE is None:
        with open(_PATH, encoding='utf-8') as handle:
            _CACHE = json.load(handle)
    return _CACHE


def get_variant_by_spell_id(game_version):
    """Return {spell ID: variant ID}, or an empty dict when the version has no variants."""
    return _load().get(game_version) or {}


def variant_of(game_version, spell_id):
    if spell_id is None:
        return None
    return get_variant_by_spell_id(game_version).get(str(spell_id))
