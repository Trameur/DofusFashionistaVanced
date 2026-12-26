# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""What players write around an item name: bullets, markup, emoji, slot words, levels, prices and exo notes."""

import re

from chardata.forgemagie_view import _normalized_text

# A longer line is a sentence, not a name and its notes
MAX_LENGTH = 160

_MARKUP = re.compile(
    r'\[/?(?:b|i|u|s|\*|list|quote|code|center|left|right|size|color|font|url|img|spoiler)'
    r'(?:=[^\[\]]{0,200})?\]'
    r'|<a?:\w{2,32}:\d{1,20}>'
    r'|(?<![\w:]):[a-z0-9_+-]{2,32}:(?![\w:])'
    r'|\*\*|__|~~|`|\|\|', re.I)

_BEFORE = re.compile(r'^(?:[^\w(\[+-]|_|[+-](?!\s?\d)){1,12}')
_NUMBER = re.compile(r'^\(?\d{1,2}\s?[.)]\s?(?=[^\W\d_])')
_SMILEY = re.compile(r'(?:\s*(?:[:;=]-?[()dp]|\^\^|<3|\bxd))$', re.I)
_AFTER = re.compile(r'(?:[^\w)\]]|_){1,12}$')

SLOT_WORDS = {
    'Hat': 'hat helm helmet headgear headpiece coiffe chapeau casque coif sombrero casco gorro chapeu elmo '
           'capacete hut kopfbedeckung mutze',
    'Cloak': 'cloak cape back backpack cap sac capa mochila umhang mantel rucksack',
    'Amulet': 'amulet ammy amu necklace amulette collier ammu amuleto collar colar amulett halskette',
    'Ring': 'ring anneau ano bague anillo anel aneis',
    'Belt': 'belt ceinture ceint cinturon cinto cinturao gurtel',
    'Boots': 'boots boot shoes botte bottes botas bota zapatos sapatos stiefel schuhe',
    'Weapon': 'weapon weap arme cac arma waffe',
    'Shield': 'shield bouclier bouclard bouclar escudo schild',
    'Pet': 'pet mount petsmount familier fami monture dragodinde drago dd mascota masco mascote montura '
           'montaria haustier reittier',
    'Dofus': 'dofus trophy trophies trophee trophees tropheen trofeo trofeu trophae relic relique reliquia',
}

_SLOT_OF = {word: type_name for type_name, words in SLOT_WORDS.items() for word in words.split()}

_AND = frozenset(('et', 'and', 'y', 'e', 'und', 'ou', 'or', 'o', 'oder'))

_SLOT_BEFORE = re.compile(
    r"^([^\W\d_]+(?:\s?[ /&]\s?[^\W\d_]+){0,3})\s?\d?\s?(?::|[-=]?>|[=|\u2192\u279c\u2013\u2014]|\s-\s)+\s*(\S.*)$")

_SLOT_NOTE = r'\s?[(\[]\s?(%s)[sx]?\s?\d?\s?[)\]]' % '|'.join(sorted(_SLOT_OF, key=len, reverse=True))
_SLOT_AFTER = re.compile(_SLOT_NOTE + '$')
_SLOT_BESIDE = re.compile(_SLOT_NOTE)

_LEVEL_WORDS = r'(?:lvl|lv|level|niv|niveau|nivel|nv|stufe)'

_NOTES = tuple(re.compile(pattern) for pattern in (
    # "[200]", "(200)"
    r'\s*[(\[]\s*\d{1,3}\s*[)\]]$',
    # "2,5M", "350k", "= 1.200.000 kamas"
    r'[\s:=(\[~-]{1,6}\d[\d.,\s]{0,14}'
    r'(?:kk|k|mk|m|mio|kamas?|milli?on(?:s|es|en)?|milhoes)(?:\s?k(?:amas?)?)?\s?[)\]]?$',
    # "exo PA", "(AP exo)", "+1 PM"
    r'[\s:(\[-]{1,4}(?:exo\s?(?:pa|pm|po|ap|mp|bp|al|rw|range|portee|alcance|reichweite)'
    r'|(?:pa|pm|po|ap|mp|bp|al|rw|range|portee|alcance|reichweite)\s?exo'
    r'|\+\s?1\s?(?:pa|pm|po|ap|mp|bp|al|rw|range|portee|alcance|reichweite))\s?[)\]]?$',
    # "12/6"
    r'\s\d{1,2}\s?/\s?\d{1,2}(?:\s?/\s?\d{1,2})?$',
))

_AP_MP_RANGE = {
    'pa': 'ap', 'ap': 'ap', 'pm': 'mp', 'mp': 'mp', 'bp': 'mp',
    'po': 'range', 'al': 'range', 'rw': 'range', 'range': 'range',
    'portee': 'range', 'alcance': 'range', 'reichweite': 'range',
}
_EXO_NOTE = re.compile(
    r'[\s:(\[-](?:(exo)\s?(%(w)s)|(%(w)s)\s?(exo)|\+\s?1\s?(%(w)s))\s?[)\]]?$'
    % {'w': '|'.join(sorted(_AP_MP_RANGE, key=len, reverse=True))})

_LEVEL_BEFORE = re.compile(
    r'^(?:[(\[]\s?(?:%s\.?\s?)?\d{1,3}\s?[)\]]|%s\.?\s?\d{1,3})\s?[:-]?\s?(?=[^\W\d_])'
    % (_LEVEL_WORDS, _LEVEL_WORDS))


def without_markup(line):
    """The line less its bold marks, forum tags and emoji codes."""
    return ' '.join(_MARKUP.sub(' ', line).split())


def undressed(text):
    """The text less the bullet, number, emoji and smiley around it."""
    if len(text) > MAX_LENGTH:
        return text
    text = _BEFORE.sub('', text).strip()
    text = _NUMBER.sub('', text)
    while True:
        bare = _AFTER.sub('', _SMILEY.sub('', text)).strip()
        if bare == text:
            return text
        text = bare


def without_notes(query, exos=None):
    """The normalised name less the level, price, exo or slot word written next to it."""
    if len(query) > MAX_LENGTH:
        return query
    query = _LEVEL_BEFORE.sub('', query)
    for note in _NOTES + (_SLOT_AFTER,):
        bare = note.sub('', query).strip()
        if exos is not None and bare != query:
            exo = exo_note(query)
            if exo is not None:
                exos.append(exo)
        query = bare
    return query


def exo_note(query):
    """(stat key, True when the word exo is written) of the exo a normalised line ends with, or None."""
    found = _EXO_NOTE.search(query[-MAX_LENGTH:])
    if not found:
        return None
    return (_AP_MP_RANGE[found.group(2) or found.group(3) or found.group(5)],
            bool(found.group(1) or found.group(4)))


def is_an_exo_alone(text):
    """True for "Exo MP" or "MP exo" and nothing else."""
    found = _EXO_NOTE.fullmatch(' ' + _normalized_text(text[:MAX_LENGTH]).strip(' ()[]'))
    return bool(found and (found.group(1) or found.group(4)))


def slot_in_brackets(text):
    """The item type written in brackets beside a name, "Turquoise (amulette)", or None."""
    found = _SLOT_BESIDE.search(_normalized_text(text[:MAX_LENGTH]))
    return _SLOT_OF[found.group(1)] if found else None


def slot_of(word):
    """The item type a slot word names, or None."""
    return _SLOT_OF.get(word) or _SLOT_OF.get(word.rstrip('sx'))


def slots_before(text):
    """The item types of the slot words before a name, "Amulet / Ring: Gelano", or an empty set."""
    found = _SLOT_BEFORE.match(text) if len(text) <= MAX_LENGTH * 4 else None
    if not found:
        return set()
    words = [word for word in re.findall(r'[^\W\d_]+', _normalized_text(found.group(1))) if word not in _AND]
    types = {slot_of(word) for word in words}
    return set() if None in types else types


def after_slot_word(text):
    """(item type or None, the text after "Coiffe:", "Rings ->" or "Dofus / Trophies ="), or None without a slot word."""
    types = slots_before(text)
    if not types:
        return None
    return (types.pop() if len(types) == 1 else None), _SLOT_BEFORE.match(text).group(2)
