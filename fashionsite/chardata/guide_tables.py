# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The tables and figures of the element and level guides, read from default_elements/<version>.json and the version's catalogue."""
import pathlib
import re
import sqlite3
import weakref
from contextlib import closing

from django.utils import translation
from django.utils.html import escape

from chardata.default_elements import default_elements_table
from chardata.translation_util import LOCALIZED_CHARACTER_CLASSES, LOCALIZED_ELEMENTS
from fashionistapulp.dofus_constants import ATTRIBUTE_TO_ELEMENT
from fashionistapulp.fashion_util import strip_accents
from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.structure import get_structure

LEVEL_RANGES = ((1, 49), (50, 99), (100, 149), (150, 199), (200, 200))
MIN_SET_PIECES = 3
SHOWN_LEVELS = (50, 100, 150, 200)
CLOSE_GAP = 10

ELEMENT_TOKEN = re.compile(r'\[\[element:(table|close|changes|classes)(?::([a-z0-9]+))?\]\]')
LEVEL_TOKEN = re.compile(r'\[\[levels:(?:(sets-table|points-table)|([a-z]+):(\d+))\]\]')

_WORDS = {
    'en': {'class': 'Class', 'level': 'Level %s', 'none': 'no damage'},
    'fr': {'class': 'Classe', 'level': 'Niveau %s', 'none': 'aucun dégât'},
    'es': {'class': 'Clase', 'level': 'Nivel %s', 'none': 'sin daños'},
    'pt': {'class': 'Classe', 'level': 'Nível %s', 'none': 'sem dano'},
    'de': {'class': 'Klasse', 'level': 'Stufe %s', 'none': 'kein Schaden'},
}

_LEVEL_WORDS = {
    'en': {'level': 'Level', 'sets': 'Sets', 'craftable': 'Craftable in full',
           'bonus': 'AP or MP in the bonus', 'amulets': 'AP amulets', 'boots': 'MP boots',
           'others': 'Other pieces', 'pets': 'Pets and mounts'},
    'fr': {'level': 'Niveau', 'sets': 'Panoplies', 'craftable': 'Craftables en entier',
           'bonus': 'PA ou PM dans le bonus', 'amulets': 'Amulettes PA', 'boots': 'Bottes PM',
           'others': 'Autres pièces', 'pets': 'Familiers et montures'},
    'es': {'level': 'Nivel', 'sets': 'Sets', 'craftable': 'Fabricables por completo',
           'bonus': 'PA o PM en el bonus', 'amulets': 'Amuletos con PA', 'boots': 'Botas con PM',
           'others': 'Otras piezas', 'pets': 'Mascotas y monturas'},
    'pt': {'level': 'Nível', 'sets': 'Conjuntos', 'craftable': 'Fabricáveis por inteiro',
           'bonus': 'PA ou PM no bônus', 'amulets': 'Amuletos com PA', 'boots': 'Botas com PM',
           'others': 'Outras peças', 'pets': 'Mascotes e montarias'},
    'de': {'level': 'Stufe', 'sets': 'Sets', 'craftable': 'Ganz herstellbar',
           'bonus': 'AP oder BP im Bonus', 'amulets': 'AP-Amulette', 'boots': 'BP-Stiefel',
           'others': 'Andere Teile', 'pets': 'Vertraute und Reittiere'},
}
_LEVEL_TABLES = {'sets-table': ('sets', 'craftable', 'bonus'),
                 'points-table': ('amulets', 'boots', 'others', 'pets')}

_ELEMENT_CACHE = {}
_LEVEL_FIGURES = weakref.WeakKeyDictionary()


def percent(value, language):
    return '%d%s%%' % (value, '' if language in ('en', 'pt') else '\xa0')


def table_html(caption, heads, rows):
    """A guide table; the first cell of a row names it, every cell is already HTML."""
    head = ''.join('<th scope="col">%s</th>' % text for text in heads)
    body = ''.join('<tr><th scope="row">%s</th>%s</tr>' % (
        row[0], ''.join('<td>%s</td>' % cell for cell in row[1:])) for row in rows)
    return ('<div class="fm-guide-table" tabindex="0" role="region" aria-label="%s"><table>'
            '<thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>'
            % (escape(caption), head, body))


def ranked_elements(turns):
    """(first element, second, percent the second is behind), None when no element deals damage."""
    first, second = sorted(turns, key=lambda element: (-turns[element], element))[:2]
    if turns[first] <= 0:
        return None
    return first, second, int(round(100 * (1 - turns[second] / turns[first])))


def _class_ranks(table):
    """{class: {level: ranked elements}} at the levels the guide shows."""
    return {char_class: {level: ranked_elements(by_level[str(level)]['turns'])
                         for level in SHOWN_LEVELS if str(level) in by_level}
            for char_class, by_level in (table.get('classes') or {}).items()}


def _element_table(ranks, language):
    words = _WORDS[language]
    with translation.override(language):
        names = {element: str(LOCALIZED_ELEMENTS[name])
                 for element, name in ATTRIBUTE_TO_ELEMENT.items() if name in LOCALIZED_ELEMENTS}
        labels = {char_class: str(LOCALIZED_CHARACTER_CLASSES[char_class]) for char_class in ranks}
    rows = []
    for char_class in sorted(ranks, key=lambda name: strip_accents(labels[name]).lower()):
        cells = [escape(labels[char_class])]
        for level in SHOWN_LEVELS:
            rank = ranks[char_class].get(level)
            cells.append(words['none'] if rank is None else '<strong>%s</strong><br>%s %s' % (
                names[rank[0]], names[rank[1]], percent(rank[2], language)))
        rows.append(cells)
    return table_html(words['class'], [words['class']] + [words['level'] % level
                                                          for level in SHOWN_LEVELS], rows)


def element_figures(game_version, language):
    """{'table', 'close', 'changes', 'classes'} of one version's stored turns."""
    table = default_elements_table(game_version)
    cached = _ELEMENT_CACHE.get((game_version, language))
    if cached is not None and cached[0] is table:
        return cached[1]
    ranks = _class_ranks(table)
    at_top = [by_level.get(SHOWN_LEVELS[-1]) for by_level in ranks.values()]
    figures = {
        'table': _element_table(ranks, language),
        'classes': str(len(ranks)),
        'close': str(sum(rank is not None and rank[2] <= CLOSE_GAP for rank in at_top)),
        'changes': str(sum(len({rank[0] for rank in by_level.values() if rank}) > 1
                           for by_level in ranks.values())),
    }
    _ELEMENT_CACHE[(game_version, language)] = (table, figures)
    return figures


def fill_element_figures(text, game_version, language):
    return ELEMENT_TOKEN.sub(
        lambda match: element_figures(match.group(2) or game_version, language)[match.group(1)], text)


def _craftable_items(game_version):
    path = pathlib.Path(get_items_db_path(game_version))
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as connection:
        return {row[0] for row in connection.execute('SELECT DISTINCT item FROM item_recipes')}


def _range_of(level):
    return next((low for low, high in LEVEL_RANGES if low <= level <= high), None)


def _kept_items(structure):
    """The catalogue without the pieces a new build leaves out by default."""
    from chardata.lock_forbid import DEFAULT_EXCLUSION_ANKAMA_IDS, DEFAULT_EXCLUSION_ANKAMA_IDS_BY_VERSION
    left_out = {*DEFAULT_EXCLUSION_ANKAMA_IDS,
                *DEFAULT_EXCLUSION_ANKAMA_IDS_BY_VERSION.get(structure.game_version, ())}
    return [item for item in structure.get_available_items_list() if item.ankama_id not in left_out]


def _piece(item):
    """The branches of an OR item are one piece."""
    name = getattr(item, 'or_name', item.name)
    return name if name != item.name else item.id


def _count_levels(structure):
    """{kind: {range start: pieces or sets}}; a set stands at the level of its highest piece."""
    points = {structure.get_stat_by_key(key).id: key for key in ('ap', 'mp')}
    craftable = _craftable_items(structure.game_version)
    found = {kind: {low: set() for low, _high in LEVEL_RANGES}
             for kinds in _LEVEL_TABLES.values() for kind in kinds}
    sets = {}
    for item in _kept_items(structure):
        low = _range_of(item.level)
        if low is None:
            continue
        if item.set:
            sets.setdefault(item.set, {}).setdefault(_piece(item), []).append(item)
        gives = {points[stat] for stat, value in item.stats if stat in points and value > 0}
        if not gives:
            continue
        slot = structure.get_type_name_by_id(item.type)
        kind = ('pets' if slot == 'Pet' else 'amulets' if slot == 'Amulet' and 'ap' in gives
                else 'boots' if slot == 'Boots' and 'mp' in gives else 'others')
        found[kind][low].add(_piece(item))
    for set_id, pieces in sets.items():
        if len(pieces) < MIN_SET_PIECES:
            continue
        low = _range_of(max(item.level for branches in pieces.values() for item in branches))
        found['sets'][low].add(set_id)
        if all(any(item.id in craftable for item in branches) for branches in pieces.values()):
            found['craftable'][low].add(set_id)
        if any(stat in points and value > 0
               for _pieces, stat, value in structure.get_set_by_id(set_id).bonus):
            found['bonus'][low].add(set_id)
    return {kind: {low: len(ids) for low, ids in by_range.items()} for kind, by_range in found.items()}


def level_figures(game_version):
    """The counts of one version's catalogue, made once for each loaded catalogue."""
    structure = get_structure(game_version)
    if structure not in _LEVEL_FIGURES:
        _LEVEL_FIGURES[structure] = _count_levels(structure)
    return _LEVEL_FIGURES[structure]


def _level_table(figures, kinds, language):
    words = _LEVEL_WORDS[language]
    return table_html(words['level'], [words[kind] for kind in ('level',) + kinds],
                      [['%d-%d' % (low, high) if low != high else str(low)]
                       + [figures[kind][low] for kind in kinds] for low, high in LEVEL_RANGES])


def fill_level_figures(text, game_version, language):
    def resolve(match):
        table, kind, low = match.groups()
        figures = level_figures(game_version)
        if table:
            return _level_table(figures, _LEVEL_TABLES[table], language)
        return str(figures[kind][int(low)])
    return LEVEL_TOKEN.sub(resolve, text)
