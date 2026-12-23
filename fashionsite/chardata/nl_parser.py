# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Keyword-based build request parser (FR / EN / ES / PT / DE)."""

import re
import unicodedata

from chardata.presets import DEFAULT_STYLE, capped_focus, offered_style, style_aspects
from chardata.version_compat import class_exists_in_version
from fashionistapulp.dofus_constants import CHARACTER_CLASSES
from fashionistapulp.game_versions import DEFAULT_VERSION


def _normalize(text):
    folded = unicodedata.normalize('NFKD', text or '')
    folded = ''.join(c for c in folded if not unicodedata.combining(c))
    return folded.lower()


# Element keyword (normalized, accent-folded) -> elemental aspect.
# Dofus mapping: Earth=Strength, Fire=Intelligence, Water=Chance, Air=Agility.
_ELEMENT_WORDS = {
    'str': ['terre', 'earth', 'tierra', 'terra', 'erde', 'force', 'strength', 'fuerza',
            'forca', 'starke'],
    'int': ['feu', 'fire', 'fuego', 'fogo', 'feuer', 'intelligence', 'inteligencia', 'int',
            'intelligenz'],
    'cha': ['eau', 'water', 'agua', 'wasser', 'chance', 'luck', 'suerte', 'sorte', 'cha',
            'gluck'],
    'agi': ['air', 'aire', 'ar', 'luft', 'agilite', 'agility', 'agilidad', 'agilidade',
            'agi', 'flinkheit', 'beweglichkeit'],
    'omni': ['omni', 'multi', 'multielement', 'multielemento', 'omnielement', 'polyvalent'],
}

# Style keyword -> coaching style key.
_STYLE_WORDS = {
    'pvp': ['pvp', 'kolizeum', 'koli', 'arene', 'arena', 'duel', 'duelo', 'kolosseum', 'duell'],
    'group_pvm': ['tank', 'tanky', 'tanky', 'tanque', 'support', 'soutien', 'soin', 'heal',
                  'healer', 'soigneur', 'sanador', 'curandeiro', 'group', 'groupe', 'grupo',
                  'donjon', 'dungeon', 'mazmorra', 'masmorra', 'verlies', 'gruppe', 'heilung',
                  'heiler', 'unterstutzung'],
    'farm': ['farm', 'farming', 'drop', 'prospection', 'prospecting', 'pp', 'xp', 'exp',
             'level', 'leveling', 'levelup', 'rush', 'sagesse', 'wisdom', 'recolte', 'farmen',
             'prospektion', 'weisheit'],
    'solo_pvm': ['pvm', 'pve', 'solo', 'dps', 'damage', 'degats', 'dmg', 'mono', 'schaden'],
}

# Focus keyword -> extra build aspect, layered on the style's base aspects.
# Keys must stay valid smart_build aspects (ASPECT_TO_SHORT_NAME /
# ALL_ASPECTS_LIST).
_ASPECT_WORDS = {
    'heal': ['heal', 'heals', 'healer', 'soin', 'soins', 'soigneur', 'sanador',
             'curandeiro', 'cura', 'heilung', 'heiler'],
    'summon': ['summon', 'summons', 'summoner', 'invocation', 'invocations',
               'invoc', 'invocateur', 'invocador', 'invocador', 'beschworung', 'beschworer'],
    'trap': ['trap', 'traps', 'piege', 'pieges', 'trampa', 'trampas',
             'armadilha', 'armadilhas', 'falle', 'fallen'],
    'pushback': ['pushback', 'poussee', 'repousse', 'empuje', 'empurrao'],
    'crit': ['crit', 'crits', 'critique', 'critiques', 'critico', 'critica',
             'critical', 'kritisch'],
    'res': ['res', 'resistance', 'resistances', 'resist', 'resistencia',
            'resistencias', 'resistenz'],
    'vit': ['vit', 'vita', 'vitalite', 'vitality', 'vitalidad', 'vitalidade',
            'tank', 'tanky', 'tanque', 'vitalitat'],
    'pp': ['pp', 'prospection', 'prospecting', 'prospeccion', 'drop', 'prospektion'],
    'wis': ['wis', 'wisdom', 'sagesse', 'sabiduria', 'sabedoria', 'weisheit'],
    'pods': ['pods', 'pod', 'pano', 'schoten'],
}

# Farm words naming one mule stat; 'farm', 'farmen' or 'recolte' alone name both
_FARM_STAT_WORDS = {
    'wis': _ASPECT_WORDS['wis'] + ['xp', 'exp', 'level', 'leveling', 'levelup', 'rush'],
    'pp': _ASPECT_WORDS['pp'],
}


# Aliases on top of the canonical English names: the official French and German
# names, which differ for several classes, plus the usual player abbreviations.
_EXTRA_CLASS_ALIASES = {
    'Bellaphone': ['bellaphon', 'beliade', 'belefone'],
    'Cra': ['craa', 'archer'],
    'Ecaflip': ['eca', 'ecaf', 'eca'],
    'Eliotrope': ['elio', 'eliot'],
    'Eniripsa': ['eni', 'enni', 'enirispa'],
    'Enutrof': ['enu', 'enutrofe'],
    'Feca': ['fec', 'feka'],
    'Foggernaut': ['fog', 'fogger', 'steamer'],          # FR/DE: Steamer
    'Forgelance': ['forge', 'forgel', 'speerschmied'],   # DE: Speerschmied
    'Huppermage': ['hupper', 'hupp', 'huppe', 'ubermagier'],  # DE: Übermagier
    'Iop': [],
    'Masqueraider': ['masque', 'masq', 'masqu', 'zobal', 'maskerador'],  # FR: Zobal, DE: Maskerador
    'Osamodas': ['osa', 'osamo'],
    'Ouginak': ['ougi', 'ougie'],
    'Pandawa': ['panda', 'panda'],
    'Rogue': ['roub', 'roublard', 'halsabschneider'],    # FR: Roublard, DE: Halsabschneider
    'Sacrier': ['sacri', 'sacrieur', 'sacro', 'sacra'],  # FR/DE: Sacrieur
    'Sadida': ['sadi', 'sadid'],
    'Sram': ['srama'],
    'Xelor': ['xel', 'xelors'],
}


def _build_class_alias_index():
    index = {}
    for cls in CHARACTER_CLASSES:
        index[_normalize(cls)] = cls
    for cls, aliases in _EXTRA_CLASS_ALIASES.items():
        for alias in aliases:
            index[_normalize(alias)] = cls
    return index


_CLASS_ALIAS_INDEX = _build_class_alias_index()
_MIN_PREFIX_LEN = 4  # avoid matching short noise words on the prefix pass


def _match_class(tokens):
    # 1. Exact whole-token match against any known name/alias.
    for token in tokens:
        cls = _CLASS_ALIAS_INDEX.get(token)
        if cls is not None:
            return cls
    # 2. Prefix match: a token like "sacrie" that uniquely begins (or is begun
    #    by) a single class's name/alias.
    for token in tokens:
        if len(token) < _MIN_PREFIX_LEN:
            continue
        candidates = {cls for alias, cls in _CLASS_ALIAS_INDEX.items()
                      if alias.startswith(token) or token.startswith(alias)}
        if len(candidates) == 1:
            return next(iter(candidates))
    return None


# "level 200" is a level, not the farm style word
_NIVEAU_ANNONCE = re.compile(
    r'(?:niveau|level|nivel|lvl|niv|stufe)\s*(?:[:.]\s*)?(\d{1,3})')


def _match_level(normalized_text):
    # Prefer a number near a level keyword, else any 1-3 digit number.
    m = _NIVEAU_ANNONCE.search(normalized_text)
    if m:
        return _clamp_level(int(m.group(1)))
    nums = re.findall(r'\b(\d{1,3})\b', normalized_text)
    for n in nums:
        val = int(n)
        if 1 <= val <= 230:
            return _clamp_level(val)
    return None


def _clamp_level(v):
    return max(1, min(v, 230))


def _match_element(tokens):
    for aspect, words in _ELEMENT_WORDS.items():
        for w in words:
            if w in tokens:
                return aspect
    return None


def _match_style(tokens):
    # Priority order: pvp > farm > group_pvm > solo_pvm.
    for style in ('pvp', 'farm', 'group_pvm', 'solo_pvm'):
        for w in _STYLE_WORDS[style]:
            if w in tokens:
                return style
    return None


def _match_aspect_words(tokens):
    extra = set()
    for aspect, words in _ASPECT_WORDS.items():
        if any(w in tokens for w in words):
            extra.add(aspect)
    return extra


def _farmed_stats(tokens):
    """The mule stats a farm phrase names, both when it names neither."""
    named = {stat for stat, words in _FARM_STAT_WORDS.items() if any(w in tokens for w in words)}
    return named or set(_FARM_STAT_WORDS)


def _in_text_order(aspects, ordered_tokens):
    def first_word(aspect):
        return min(ordered_tokens.index(w) for w in _ASPECT_WORDS[aspect]
                   if w in ordered_tokens)
    return sorted(aspects, key=first_word)


def parse_build_request(text, game_version=None):
    """Return a dict describing the parsed build, with `matched` flags."""
    normalized = _normalize(text)
    tokens = set(re.findall(r'[a-z0-9]+', normalized))

    char_class = _match_class(tokens)
    if (char_class is not None and game_version is not None
            and not class_exists_in_version(char_class, game_version)
            and not class_exists_in_version(char_class, DEFAULT_VERSION)):
        char_class = None
    level = _match_level(normalized)
    element = _match_element(tokens)
    # Style and focus read the text without the level already parsed
    ordered = re.findall(r'[a-z0-9]+', _NIVEAU_ANNONCE.sub(' ', normalized))
    sans_niveau = set(ordered)
    style = _match_style(sans_niveau)
    extra_aspects = _match_aspect_words(sans_niveau)

    resolved_style = style or DEFAULT_STYLE
    if game_version is not None:
        resolved_style = offered_style(resolved_style, game_version)
    built_level = level if level is not None else 200
    style_boxes = style_aspects(resolved_style, element)
    if resolved_style == 'farm':
        style_boxes = (style_boxes - set(_FARM_STAT_WORDS)) | _farmed_stats(sans_niveau)
    aspects = capped_focus(style_boxes | extra_aspects, _in_text_order(extra_aspects, ordered))

    return {
        'char_class': char_class,
        'level': built_level,
        'element': element,
        'style': resolved_style,
        'aspects': aspects,
        'extra_aspects': extra_aspects,
        'matched_class': char_class is not None,
        'matched_level': level is not None,
        'matched_element': element is not None,
        'matched_style': style is not None,
    }
