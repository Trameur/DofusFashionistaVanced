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

_ELEMENTS = frozenset(
    'fire earth water air neutral feu terre eau neutre fuego tierra agua aire neutro neutra fogo terra ar '
    'feuer erde wasser luft neut '
    'strength intelligence chance agility str int intel cha agi agility force agilite fuerza inteligencia '
    'suerte agilidad forca sorte agilidade starke intelligenz gluck flinkheit '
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


_FILLERS = _ELEMENTS | _MODES | _AND | _LEVEL_WORDS


def heads_a_build(line, classes):
    """True for a heading that names a way to play, an element, a class or a build: "Mode PvP :", "Stuff terre :"."""
    return len(line) <= MAX_LENGTH and any(
        word in _BUILD_WORDS or word in _MODES or word in _ELEMENTS or word in classes
        for word in mots(line))


def read_title(line, classes, in_a_name):
    """(class, level or None, True when every word is understood) of a title line, or None.

    classes: {word: class} of the version; in_a_name(word): an item or set of the version holds the word.
    """
    if len(line) > MAX_LENGTH:
        return None
    named, numbers = set(), set()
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
    if len(named) != 1:
        return None
    level = next(iter(numbers)) if len(numbers) == 1 and 1 <= min(numbers) <= 200 else None
    return named.pop(), level, level is not None or not numbers
