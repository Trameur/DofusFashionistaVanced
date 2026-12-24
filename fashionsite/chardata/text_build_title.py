# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The title a player writes above a pasted build: "Sacrieur terre 200", "200 Cra fire pvp"."""

import re

from chardata.text_build_loose_names import mots

MAX_LENGTH = 80

# Read only in a version where no item or set name holds the word
SHORT_NAMES = {
    'sacri': 'Sacrier', 'sacro': 'Sacrier', 'enu': 'Enutrof', 'eni': 'Eniripsa',
    'osa': 'Osamodas', 'osamo': 'Osamodas', 'sadi': 'Sadida', 'panda': 'Pandawa',
    'eca': 'Ecaflip', 'ecaf': 'Ecaflip', 'zurca': 'Ecaflip', 'xel': 'Xelor', 'roub': 'Rogue',
    'masq': 'Masqueraider', 'zob': 'Masqueraider',
    'steam': 'Foggernaut', 'fogger': 'Foggernaut', 'elio': 'Eliotrope', 'hupper': 'Huppermage',
    'huppe': 'Huppermage', 'hupp': 'Huppermage', 'hiper': 'Huppermage', 'ougi': 'Ouginak',
    'forge': 'Forgelance', 'bella': 'Bellaphone',
}

_ELEMENT_WORDS = {
    'str': 'earth neutral terre neutre tierra neutro neutra terra erde neut '
           'strength str force fuerza forca starke',
    'int': 'fire feu fuego fogo feuer intelligence int intel inteligencia intelligenz',
    'cha': 'water eau agua wasser chance cha suerte sorte gluck',
    'agi': 'air aire ar luft agility agi agilite agilidad agilidade flinkheit',
}

_ELEMENT_OF = {word: element for element, words in _ELEMENT_WORDS.items() for word in words.split()}

_ELEMENTS = frozenset(_ELEMENT_OF) | frozenset(
    'mono bi tri multi element elements elementaire elementaires elemental elementar elemento elementos '
    'elemente'.split())

_MODES = frozenset(
    'pvp pvm pve pvpm jcj jcm kolo koli kolizeum kolizeu koliseo coliseu kolosseum 1v1 2v2 3v3 '
    'tank heal heals healer soin soins soigneur soigneuse heiler heilung cura curas curandero curandeiro '
    'support soporte suporte dmg dps damage degats danos dano schaden crit crits cc critique critico '
    'pp drop farm xp solo team duo'.split())

_BUILD_WORDS = frozenset(
    'mode modo modus build builds stuff stuffs set sets equipement equipo equipamento ausrustung'.split())

_AND = frozenset(('et', 'and', 'y', 'e', 'und', 'ou', 'or', 'o', 'oder'))

_LEVEL_WORDS = frozenset(('lvl', 'lv', 'level', 'niv', 'niveau', 'nivel', 'nvl', 'nv', 'stufe', 'st'))

_GLUED_LEVEL = re.compile(r'(?:(%(w)s)(\d{1,3})|(\d{1,3})(%(w)s))' % {
    'w': '|'.join(sorted(_LEVEL_WORDS, key=len, reverse=True))})

_BETWEEN_PARTS = re.compile(r'\s*[,;|]\s*|\s+[/\u2013\u2014-]\s+')

_FILLERS = _ELEMENTS | _MODES | _AND | _LEVEL_WORDS


def heads_a_build(line, classes):
    """True for a heading that names a way to play, an element, a class or a build: "Mode PvP :", "Stuff terre :"."""
    return len(line) <= MAX_LENGTH and any(
        word in _BUILD_WORDS or word in _MODES or word in _ELEMENTS or word in classes
        for word in mots(line))


def read_title(line, classes, in_a_name):
    """(class, level or None, True when every word is understood, elements) of a title line, or None.

    classes: {word: class} of the version; in_a_name(word): an item or set of the version holds the word.
    """
    if len(line) > MAX_LENGTH:
        return None
    return _read_words(line, classes, in_a_name) or _read_less_its_last_word(line, classes, in_a_name)


def _read_less_its_last_word(line, classes, in_a_name):
    """The title of "Water Bellaphone, level 110, Optimised", whose last part is any one word, or None."""
    parts = _BETWEEN_PARTS.split(line)
    last = mots(parts[-1])
    rest = mots(' '.join(parts[:-1]))
    if (len(last) != 1 or last[0].isdecimal() or in_a_name(last[0])
            or not any(word in _LEVEL_WORDS or _GLUED_LEVEL.fullmatch(word) for word in rest)):
        return None
    title = _read_words(' '.join(parts[:-1]), classes, in_a_name)
    return title if title and title[1] else None


def _read_words(line, classes, in_a_name):
    named, numbers, elements = set(), set(), set()
    for word in mots(line):
        glued = _GLUED_LEVEL.fullmatch(word)
        if glued:
            word = glued.group(2) or glued.group(3)
        if word in classes:
            named.add(classes[word])
        elif SHORT_NAMES.get(word) in classes.values() and not in_a_name(word):
            named.add(SHORT_NAMES[word])
        elif word.isdecimal():
            numbers.add(int(word))
        elif word not in _FILLERS:
            return None
        elif word in _ELEMENT_OF:
            elements.add(_ELEMENT_OF[word])
    if len(named) != 1:
        return None
    level = next(iter(numbers)) if len(numbers) == 1 and 1 <= min(numbers) <= 200 else None
    if len(elements) == len(_ELEMENT_WORDS):
        elements.add('omni')
    return named.pop(), level, level is not None or not numbers, elements
