# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The lines on the character a pasted build carries: spent points, scrolls, totals and best turn."""

import re

from chardata.inventory_view import _ocr_normalize

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')

# Written by players or by the game, beside the words of the site
_POINTS = ('stat points', 'stats points', 'characteristics points', 'points de stats', 'points de stat',
           'points de caracteristique', 'puntos de caracteristica', 'puntos de stats', 'pontos de caracteristica',
           'pontos de caracteristicas', 'pontos de atributo', 'statuspunkte', 'charakteristikpunkte')
_SCROLLS = ('scroll', 'scrolled', 'parcho', 'parchos', 'parchemins', 'pergamino', 'pergaminho', 'schriftrollen')
_BEST_TURN = ('damage per turn', 'degats par tour', 'dommages par tour', 'dano por turno', 'danos por turno',
              'schaden pro runde')

_EVERY = frozenset(
    'every each all everywhere tout tous toute toutes partout chaque todo todos toda todas cada '
    'jede jeder jedes alle allen uberall'.split())
_AROUND_EVERY = frozenset(
    'in on for the stat stats characteristic characteristics en dans sur les la le las los '
    'caracteristique caracteristiques caracteristica caracteristicas em as os atributo atributos '
    'den der eigenschaft eigenschaften charakteristik charakteristiken werte werten'.split())

_BETWEEN = re.compile(r'[/;|]|,(?!\d)|(?<!\d),')
_NAME = r'[A-Za-zÀ-ɏ]+(?: +[A-Za-zÀ-ɏ]+)*'
# Match, not search: search backtracks from every position
_VALUE = r'(\d[., \u00a0\u202f]\d{3}|\d{1,4})'
_NAME_AND_VALUE = re.compile(r'(%s)\s+%s(?![.,]?\d)' % (_NAME, _VALUE))
_VALUE_AND_NAME = re.compile(r'%s\s+(%s)' % (_VALUE, _NAME))
_TOTAL_VALUE = re.compile(r'-?\d{1,6}')
_DAMAGE = re.compile(r'\d[\d.,\s]{0,14}(?:[^\W\d_]+(?:\s[^\W\d_]+){0,2})?')

MIN_TOTALS = 3


def _labels(msgids, others):
    from django.utils.translation import gettext, override
    found = set(others)
    for language in LANGUAGES:
        with override(language):
            found.update(_ocr_normalize(gettext(msgid)) for msgid in msgids)
    return found | set(msgid.lower() for msgid in msgids)


_POINTS_LABELS = _labels(('Points', 'Characteristic points'), _POINTS)
_SCROLLS_LABELS = _labels(('Scrolls',), _SCROLLS)
_BEST_TURN_LABELS = _labels(('Best turn',), _BEST_TURN)


def label_of(line):
    """('points', 'scrolls' or 'best turn', the text after the colon), or None for any other line."""
    label, colon, rest = line.partition(':')
    if not colon or len(label) > 40:
        return None
    label = _ocr_normalize(label)
    rest = rest.strip()
    if label in _POINTS_LABELS:
        return 'points', rest
    if label in _SCROLLS_LABELS:
        return 'scrolls', rest
    if label in _BEST_TURN_LABELS and _DAMAGE.fullmatch(rest):
        return 'best turn', rest
    return None


def characteristics(rest, names):
    """({internal name: value} of "Vitality 101 / Strength 50", True when each part is read)."""
    found = {}
    complete = True
    for part in _BETWEEN.split(rest):
        part = part.strip()
        while part:
            match = _NAME_AND_VALUE.match(part)
            name, value = match.groups() if match else (None, None)
            if match is None:
                match = _VALUE_AND_NAME.match(part)
                value, name = match.groups() if match else (None, None)
            known = names.get(_ocr_normalize(name)) if name else None
            if known is None:
                complete = False
            else:
                found[known] = int(re.sub(r'\D', '', value))
            part = part[match.end():].strip() if match else ''
    return found, complete


def everywhere(rest):
    """The value of "100 in every characteristic", or None."""
    words = re.findall(r'\w+', _ocr_normalize(rest))
    values = [word for word in words if word.isdecimal()]
    others = [word for word in words if not word.isdecimal()]
    if (len(values) != 1 or len(values[0]) > 3 or _EVERY.isdisjoint(others)
            or not _EVERY.union(_AROUND_EVERY).issuperset(others)):
        return None
    return int(values[0])


def is_a_line_of_totals(line, names):
    """True for "AP 9 / MP 6 / Range 2": three totals or more, unsigned, each of a stat in names."""
    parts = re.split(r'\s+[/|]\s+|\s*[,;]\s+', line.strip())
    if len(parts) < MIN_TOTALS:
        return False
    for part in parts:
        before, _space, last = part.rpartition(' ')
        first, _space, after = part.partition(' ')
        if not (_TOTAL_VALUE.fullmatch(last) and _ocr_normalize(before) in names
                or _TOTAL_VALUE.fullmatch(first) and _ocr_normalize(after) in names):
            return False
    return True
