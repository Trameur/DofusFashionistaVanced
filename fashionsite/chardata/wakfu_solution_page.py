# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public License
# along with this program; if not, write to the Free Software Foundation,
# Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.

"""What the Wakfu result page shows of a stored set, read with one connection to the database."""

import collections
import contextlib
import functools
import html
import re

from django.utils.translation import gettext, gettext_lazy, pgettext, pgettext_lazy

from chardata import wakfu_counted
from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_game_text as game_text
from chardata import wakfu_page_turn
from chardata.data_versions import current_data_version
from chardata.wakfu_encyclopedia_view import (ENGLISH_ONLY_LANGUAGES, GAME_TEXT_LANGUAGE,
                                              _item_path, _picture)
from chardata.wakfu_search import is_finished
from chardata.wakfu_solution import CLOSEST, EDITED, IMPORTED, KIND
from fashionistapulp import (wakfu_aptitudes, wakfu_defense, wakfu_presets, wakfu_sublimations,
                             wakfu_value_rules)
from fashionistapulp.wakfu_slots import (BLOCKED_BY_TWO_HANDED, COMPANION_SLOTS,
                                         EXCLUSIVE_PROPERTIES, RARITIES, SOLVED_SLOTS,
                                         TWO_HANDED_FLAG)
from static_s3.templatetags.static_s3 import static

_TAGS = re.compile(r'</?\w+[^<>]*>')
SLOT_NAMES = {
    'HEAD': gettext_lazy('Helmet'), 'NECK': gettext_lazy('Amulet'),
    'CHEST': gettext_lazy('Breastplate'), 'SHOULDERS': gettext_lazy('Epaulettes'),
    'BACK': pgettext_lazy('wakfu', 'Cloak'), 'BELT': gettext_lazy('Belt'),
    'LEGS': gettext_lazy('Boots'), 'LEFT_HAND': gettext_lazy('Left ring'),
    'RIGHT_HAND': gettext_lazy('Right ring'), 'FIRST_WEAPON': gettext_lazy('Weapon'),
    'SECOND_WEAPON': gettext_lazy('Second hand'),
    'ACCESSORY': gettext_lazy('Emblem, tool or torch'),
    'PET': gettext_lazy('Pet'), 'MOUNT': gettext_lazy('Mount'),
}
ELEMENTS = {'fire': gettext_lazy('Fire'), 'water': gettext_lazy('Water'),
            'earth': gettext_lazy('Earth'), 'air': gettext_lazy('Air')}
ROLES = {'damage': pgettext_lazy('wakfu', 'Damage'), 'tank': gettext_lazy('Tank'),
         'heal': gettext_lazy('Healing'), 'support': gettext_lazy('Support'),
         'placement': gettext_lazy('Positioning'), 'hindrance': gettext_lazy('Hindrance'),
         'mule': gettext_lazy('Mule (Prospecting and Wisdom)')}
REACHES = {'melee': pgettext_lazy('wakfu', 'Melee'), 'distance': gettext_lazy('Distance'),
           'mixed': gettext_lazy('Both ranges')}
TARGETS = {'single': gettext_lazy('Single target'), 'area': gettext_lazy('Area')}
RUNE_COLOURS = {0: ('any', gettext_lazy('Any colour')), 1: ('red', gettext_lazy('Red')),
                2: ('green', gettext_lazy('Green')), 3: ('blue', gettext_lazy('Blue')),
                4: ('white', gettext_lazy('White'))}
# Totals the client words no label for
OTHER_LABELS = {
    'control': gettext_lazy('Control'), 'prospection': pgettext_lazy('wakfu', 'Prospecting'),
    'final_dmg_in_percent': gettext_lazy('% Damage inflicted'),
    'final_heal_in_percent': gettext_lazy('% Heals performed'),
    'final_dmg_critical_percent': gettext_lazy('% Damage inflicted on critical hits'),
    'final_dmg_normal_percent': gettext_lazy('% Damage inflicted on normal hits'),
    'final_dmg_light_percent': gettext_lazy('% Damage inflicted with Light'),
    'final_dmg_fire_percent': gettext_lazy('% Damage inflicted in the Fire element'),
    'final_dmg_water_percent': gettext_lazy('% Damage inflicted in the Water element'),
    'final_dmg_earth_percent': gettext_lazy('% Damage inflicted in the Earth element'),
    'final_dmg_air_percent': gettext_lazy('% Damage inflicted in the Air element'),
    'final_heal_critical_percent': gettext_lazy('% Heals performed on critical hits'),
    'final_heal_normal_percent': gettext_lazy('% Heals performed on normal hits'),
    'hp_percent': gettext_lazy('% HP'),
}
RESISTANCES = ('res_fire_percent', 'res_water_percent', 'res_earth_percent', 'res_air_percent')
MAIN = ('hp', 'ap', 'mp', 'wp', 'range')
SLOT_COLUMNS = (
    (('HEAD', 'NECK', 'CHEST', 'SHOULDERS'), ('BACK', 'BELT', 'LEGS')),
    (('LEFT_HAND', 'RIGHT_HAND', 'FIRST_WEAPON', 'SECOND_WEAPON'),
     ('ACCESSORY', 'PET', 'MOUNT')),
)
ELEMENT_MASTERIES = ('dmg_fire_percent', 'dmg_water_percent', 'dmg_earth_percent',
                     'dmg_air_percent')
MASTERIES = ELEMENT_MASTERIES + ('melee_dmg', 'ranged_dmg', 'critical_bonus', 'backstab_bonus',
                                 'berserk_dmg', 'heal_in_percent')
LEFT_OUT_SYSTEMS = {
    'sublimations': gettext_lazy('Sublimations'), 'passives': gettext_lazy('Passives'),
    'runes': gettext_lazy('Runes'), 'aptitudes': gettext_lazy('Aptitudes'),
}
SEARCH_SENTENCES = {
    'open': gettext_lazy('This is the best set found so far: a longer search may still find a '
                         'better one.'),
    'finished': gettext_lazy('The search is finished: going on from this set found nothing '
                             'noticeably better.'),
    CLOSEST: gettext_lazy('No set reaches every minimum asked. This is the closest one found.'),
    EDITED: gettext_lazy('Some pieces were picked by hand: a new search may find a better set.'),
    IMPORTED: gettext_lazy('This set was imported: a search here may find a better one.'),
}
# The fan sources of the damage formula, named in wakfu_value_rules
FORMULA_CREDITS = (('MethodWakfu', wakfu_value_rules.METHODWAKFU.rsplit(', ', 1)[1]),
                   ('WakForge', wakfu_value_rules.WAKFORGE.rsplit(', ', 1)[1]),
                   ('wakautosolver', wakfu_value_rules.WAKAUTOSOLVER.rsplit(', ', 1)[1]))


def text_language(language):
    """The language tag of game texts shown in another language than the page's, else ''."""
    return GAME_TEXT_LANGUAGE if language in ENGLISH_ONLY_LANGUAGES else ''


@functools.lru_cache(maxsize=16)
def _labels(_stamp, language):
    with contextlib.closing(data.connect()) as conn:
        return data.stat_labels(conn, language)


def stat_label(key, language):
    """(label, whether it is a game text)."""
    if key in OTHER_LABELS:
        return str(OTHER_LABELS[key]), False
    return _labels(data._stamp(), language).get(key, key), True


def role_label(preset):
    parts = preset.split('_')
    if preset not in wakfu_presets.PRESETS:
        return ''
    if parts[0] != 'damage':
        return str(ROLES[preset])
    return ', '.join(str(one) for one in (ROLES['damage'], REACHES[parts[1]],
                                          TARGETS[parts[2]]))


def _rows(conn, sql, idents, *params):
    idents = sorted(set(idents))
    if not idents:
        return []
    return conn.execute(sql % ','.join('?' * len(idents)), (*params, *idents)).fetchall()


Piece = collections.namedtuple('Piece', 'id name level type rarity gfx criteria')


def read_pieces(conn, source, idents):
    """{item id: Piece} of the ids the database still holds, removed items left out."""
    rows = _rows(conn, 'SELECT i.id, i.level, i.type, r.rarity, p.gfx, c.criteria'
                 ' FROM items i LEFT JOIN item_rarity r ON r.item = i.id'
                 ' LEFT JOIN item_picture p ON p.item = i.id'
                 ' LEFT JOIN item_criteria c ON c.item = i.id'
                 ' WHERE i.removed = 0 AND i.id IN (%s)', idents)
    source.prefetch_names('item', 'item_names', 'item', (row[0] for row in rows))
    return {row[0]: Piece(row[0], source.item_name(row[0]) or '', *row[1:]) for row in rows}


def piece_card(source, piece):
    """The part of a piece a picker and a slot share."""
    image_url, is_placeholder = _picture(piece.name, piece.gfx)
    return {
        'id': piece.id, 'name': piece.name, 'level': piece.level,
        'url': _item_path(piece.id, piece.name),
        'rarity': piece.rarity, 'rarity_name': source.rarity_name(piece.rarity) or '',
        'type_name': source.type_name(piece.type) or '',
        'image_url': image_url, 'picture_is_placeholder': is_placeholder,
        'frame_url': (static('chardata/rarity/wakfu/%d.webp' % piece.rarity)
                      if piece.rarity is not None else ''),
    }


class Lines:
    """The lines of items, states and spells, from the cache the encyclopedia fills. The effects
    table has no index, so what the cache lacks is read in one pass over it.

    wanted: [(container type, id)] of everything the page may ask.
    wearer: the level of the character, for the lines that are a share of it."""

    def __init__(self, source, wanted, wearer=0):
        self.source = source
        self.wanted = frozenset(wanted)
        self.wearer = wearer

    @functools.cached_property
    def effects(self):
        out = collections.defaultdict(list)
        idents = sorted({ident for _type, ident in self.wanted})
        for container_type, container, *row in _rows(
                self.source.conn, 'SELECT container_type, container, '
                + game_text.EFFECT_COLUMNS + ' FROM effects WHERE container IN (%s)'
                ' ORDER BY record_order, id', idents):
            if (container_type, container) in self.wanted:
                out[container_type, container].append(game_text._effect_of_row(row))
        return out

    def of(self, container_type, ident, level):
        return data._cached_lines(
            data._stamp(), ident, self.source.language,
            lambda: tuple(html.unescape(_TAGS.sub('', one.text)) for one in
                          game_text.effect_lines(
                              self.source, self.effects.get((container_type, ident), []),
                              level)), '%s %d' % (container_type, level))


def shown_lines(lines, piece, level):
    out = [{'text': one, 'negative': one.startswith('-')}
           for one in lines.of('ITEM_EQUIP', piece.id, level)]
    bare = '(%d)' % game_text.LEVEL_WITHOUT_CHARACTER
    for _key, value in wakfu_sublimations.item_shares(piece.id, lines.wearer):
        line = next((one for one in out if bare in one['text']), None)
        if line:
            line['text'] = line['text'].replace(bare, '(%d)' % value)
    return out


class _Page:
    def __init__(self, conn, structure, solution, language, turn=None):
        self.conn = conn
        self.structure = structure
        self.solution = solution
        self.language = language
        self.source = game_text.TextSource(conn, language)
        needed = list(solution.item_per_slot.values()) + [one for one, _ in solution.unlocks]
        self.pieces = read_pieces(conn, self.source, needed)
        self.block = wakfu_sublimations.load()
        self.lines = Lines(self.source, [
            *(('ITEM_EQUIP', ident) for ident in solution.item_per_slot.values()),
            *(('STATE', name) for (kind, name), *_rest in solution.states if kind == 'state'),
            *(('SPELL', ident) for ident in solution.passives)], solution.level)
        self.state_reports = {name: rest for name, *rest in solution.states}
        self.casts = turn.turn.casts if turn else ()
        self.names = {}
        self.pictures = {}

    @functools.cached_property
    def summoned(self):
        return wakfu_presets.summons(self.solution.class_id)

    @functools.cached_property
    def ids(self):
        solution = self.solution
        abilities = set(solution.aptitudes).intersection(self.structure.aptitude_abilities)
        return {
            'ability': abilities.union(solution.left_out.get('aptitudes', ())),
            'category': {self.structure.aptitude_abilities[one][0] for one in abilities}
                        | {one for one, left in solution.unspent.items() if left},
            'spell': set(solution.passives).union(solution.left_out.get('spells', ()),
                                                  self.summoned[0], self.casts),
            'monster': self.summoned[1],
            'shard': {one[0] for sockets in solution.runes.values() for one in sockets
                      if one[0] is not None},
            'state': {one for kind, one in self.state_reports if kind == 'state'}
                     | {row[1] for group in (solution.sublimations, solution.specials)
                        for row in group.values() if row},
        }

    def text(self, table, column, ident):
        """A name of the client in the page's language, English when it has none."""
        if table not in self.names:
            self.names[table] = self.source.name_rows(table, column, self.ids[column])
        rows = self.names[table]
        return (rows.get((ident, self.language))
                or rows.get((ident, game_text.FALLBACK_LANGUAGE)) or '')

    def picture(self, family, ident, folder):
        if family not in self.pictures:
            sql = 'SELECT id, picture FROM client_pictures WHERE family = ? AND id IN (%s)'
            self.pictures[family] = dict(_rows(self.conn, sql, self.ids[family], family))
        picture = self.pictures[family].get(ident)
        if picture is not None:
            return static('chardata/%s/wakfu/%s.webp' % (folder, picture))

    def label(self, key):
        return stat_label(key, self.language)

    def effect_lines(self, container, ident, level):
        return self.lines.of(container, ident, level)

    def not_fully_counted(self, kind, ident, lines):
        """Whether the solver leaves out part of a sublimation or a passive."""
        if self.block is None:
            return True
        entries = self.block.PASSIVES if kind == 'passive' else self.block.STATES
        return wakfu_counted.counted(entries.get(ident), lines) != wakfu_counted.FULL

    def counted_for_the_first_turn(self, kind, ident):
        """Whether what the table counts of a sublimation or a passive changes after the first turn."""
        entries = self.block.PASSIVES if kind == 'passive' else self.block.STATES
        return bool(entries.get(ident, {}).get('first_turn'))

    def state(self, ident, level):
        return {'name': self.source.state_name(ident) or '', 'level': level,
                'picture': self.picture('state', ident, 'states')}

    def slots(self, locked):
        self.source.prefetch_names('type', 'client_item_type_names', 'item_type',
                                   (one.type for one in self.pieces.values()))
        self.source.prefetch_names('rarity', 'rarity_names', 'rarity',
                                   (one.rarity for one in self.pieces.values()))
        solution = self.solution
        spread = collections.defaultdict(list)
        for position, _item, _key, _number, landed in solution.spread:
            spread[position].append([self.label(key) for key in landed])
        weapon = self.structure.get_item_by_id(solution.item_per_slot.get('FIRST_WEAPON'))
        two_handed = weapon is not None and TWO_HANDED_FLAG in (weapon.flags or ())
        out = []
        for position in SOLVED_SLOTS:
            slot = {'key': position, 'name': str(SLOT_NAMES[position]), 'piece': None,
                    'gone': False,
                    'taken': two_handed and position == BLOCKED_BY_TWO_HANDED}
            ident = solution.item_per_slot.get(position)
            piece = self.pieces.get(ident)
            if piece is None:
                slot['gone'] = ident is not None
                out.append(slot)
                continue
            level = solution.levels.get(ident, piece.level)
            slot['piece'] = dict(
                piece_card(self.source, piece),
                worn_level=level if ident in solution.levels else None,
                lines=shown_lines(self.lines, piece, level),
                spread=spread[position],
                conditions=[one.text for one in data._conditions(self.source, piece.criteria)
                            if one.text] if piece.criteria else [],
                runes=self.runes(solution.runes.get(position, ())),
                sockets=[RUNE_COLOURS.get(one[1], RUNE_COLOURS[0])[0]
                         for one in solution.runes.get(position, ())],
                enchantments=[
                    dict(self.state(row[1], None if row[2] in ('relic', 'epic') else row[2]),
                         kind=row[2])
                    for row in (solution.sublimations.get(position),
                                solution.specials.get(position)) if row],
                locked=ident in locked)
            out.append(slot)
        return out

    def runes(self, sockets):
        groups = collections.OrderedDict()
        for one in sockets:
            groups[one] = groups.get(one, 0) + 1
        out = []
        for (rune, colour, tier, value, doubled), count in groups.items():
            css, name = RUNE_COLOURS.get(colour, RUNE_COLOURS[0])
            held = self.structure.shards.get(rune) if rune is not None else None
            out.append({
                'count': count, 'colour': css, 'colour_name': str(name), 'tier': tier,
                'name': self.text('shard_names', 'shard', rune) if held else '',
                'value': _whole(value) if held else None, 'doubled': bool(doubled),
                'empty': held is None})
        return out

    def states(self):
        """Each sublimation once, with the level the pieces add up to."""
        self.source.prefetch_names('state', 'state_texts', 'state', self.ids['state'])
        out = []
        for (kind, ident), report in self.state_reports.items():
            if kind != 'state':
                continue
            summed, counted, cap = report[:3]
            lines = self.effect_lines('STATE', ident, counted)
            out.append(dict(self.state(ident, counted), cap=cap, lines=lines,
                            over=max(0, summed - counted),
                            uncounted=self.not_fully_counted('state', ident, lines),
                            first_turn=self.counted_for_the_first_turn('state', ident)))
        return sorted(out, key=lambda one: one['name'])

    def aptitudes(self):
        solution = self.solution
        groups = collections.OrderedDict()
        for ident, points in sorted(solution.aptitudes.items()):
            if ident not in self.structure.aptitude_abilities:
                continue
            category = self.structure.aptitude_abilities[ident][0]
            groups.setdefault(category, []).append({
                'name': self.text('ability_names', 'ability', ident), 'points': points,
                'picture': self.picture('ability', ident, 'abilities')})
        return [{'name': self.text('ability_category_names', 'category', category),
                 'rows': groups.get(category, []),
                 'spent': sum(one['points'] for one in groups.get(category, ())),
                 'left': solution.unspent.get(category, 0)}
                for category in sorted(set(groups) | {
                    key for key, left in solution.unspent.items() if left})]

    def spell(self, ident):
        return {'name': self.text('client_spell_texts', 'spell', ident)
                or self.text('spell_names', 'spell', ident),
                'picture': self.picture('spell', ident, 'spells')}

    def passives(self):
        out = []
        for ident in self.solution.passives:
            lines = self.effect_lines('SPELL', ident, self.solution.level)
            out.append(dict(self.spell(ident), lines=lines,
                            uncounted=self.not_fully_counted('passive', ident, lines),
                            first_turn=self.counted_for_the_first_turn('passive', ident)))
        return out

    def lowered(self):
        """The names of what takes a stat away at the start of the fight and of what reads that
        stat then, where the block keeps the lower figure of the two orders."""
        held = {}
        for ident, name, entries in (
                [(ident, self.source.state_name(ident), 'STATES')
                 for kind, ident in self.state_reports if kind == 'state']
                + [(ident, self.spell(ident)['name'], 'PASSIVES')
                   for ident in self.solution.passives]):
            entry = getattr(self.block, entries, {}).get(ident)
            if entry:
                held[name] = (
                    {entry['lines'][number][1] for number in entry.get('lowered', ())},
                    {one[1] for one in entry['conditions'] if one[0] == 'GetCharac'})
        return sorted(name for name, (taken, read) in held.items()
                      if any(taken & asked or read & lost for lost, asked in held.values()))

    def turn(self, found):
        return [dict(self.spell(ident), count=count) for ident, count in
                wakfu_page_turn.in_a_row(found.turn.casts if found else ())]

    def number(self, key, fight):
        solution = self.solution
        if key == 'hp':
            return _whole(solution.life if fight else solution.sheet_life)
        totals = solution.totals if fight else solution.sheet_totals
        shared = totals.get('dmg_in_percent', 0) if key in ELEMENT_MASTERIES else 0
        return _whole(totals.get(key, 0) + solution.base.get(key, 0) + shared)

    def stat_rows(self, keys):
        rows = []
        for key in keys:
            sheet, fight = self.number(key, False), self.number(key, True)
            if sheet or fight:
                name, is_game = self.label(key)
                rows.append({'key': key, 'name': name, 'is_game': is_game,
                             'sheet': sheet, 'fight': fight})
        return rows

    def headline(self):
        """The main totals of a fight, each with its sheet value when it differs."""
        rows = []
        for key in MAIN:
            sheet, fight = self.number(key, False), self.number(key, True)
            name, is_game = self.label(key)
            rows.append({'key': key, 'name': name, 'is_game': is_game, 'fight': fight,
                         'sheet': sheet if sheet != fight else None})
        return rows

    def resistances(self):
        rows = []
        for key in RESISTANCES:
            row = {'key': key, 'is_game': True, 'name': self.label(key)[0]}
            for column, totals in (('sheet', self.solution.sheet_totals),
                                   ('fight', self.solution.totals)):
                raw = totals.get(key, 0) + totals.get('res_in_percent', 0)
                row[column] = _whole(raw)
                row[column + '_percent'] = int(wakfu_defense.resistance_percent(raw))
            rows.append(row)
        return rows

    def resistance_range(self):
        """The least and the greatest resistance percent of a fight, as one text."""
        shares = [row['fight_percent'] for row in self.resistances()]
        least, most = min(shares), max(shares)
        if least == most:
            return '%d%%' % most
        return ('%d-%d%%' if least >= 0 else '%d / %d%%') % (least, most)

    def stats(self):
        """The stats in groups; a resistance and a mastery of one element holds the part every
        element gets."""
        shown = set(MAIN) | set(MASTERIES) | set(RESISTANCES) | {
            'dmg_in_percent', 'res_in_percent', 'hp_percent'}
        keys = (set(self.solution.totals) | set(self.solution.sheet_totals)
                | set(self.solution.base)) - shown
        others = sorted(keys, key=lambda key: self.label(key)[0].strip('% '))
        return [
            {'name': gettext('Main characteristics'), 'rows': self.stat_rows(MAIN)},
            {'name': gettext('Masteries'), 'rows': self.stat_rows(MASTERIES)},
            {'name': pgettext('wakfu', 'Resistances'), 'rows': self.resistances()},
            {'name': gettext('Other characteristics'), 'rows': self.stat_rows(others)},
        ]

    def left_out(self):
        held = self.solution.left_out
        return {
            'spells': [self.spell(ident)['name'] for ident in held.get('spells', ())],
            'aptitudes': [self.text('ability_names', 'ability', ident)
                          for ident in held.get('aptitudes', ())],
            'systems': [str(LEFT_OUT_SYSTEMS[name]) for name in held.get('systems', ())],
            **self.summons(),
            'battleground': self.battleground_bonuses(),
        }

    def summons(self):
        """The names of the creatures no figure counts, and of those only the spells' own
        texts count."""
        spells, creatures = self.summoned
        return {
            'summons': [self.spell(ident)['name'] for ident in spells],
            'creatures': list(dict.fromkeys(filter(None, (
                self.text('client_monster_names', 'monster', ident) for ident in creatures)))),
        }

    def battleground_bonuses(self):
        """The names of the sets whose bonus the worn pieces reach and only a battleground
        gives, when the build does not count them."""
        if self.solution.battleground:
            return []
        table = wakfu_aptitudes.table(self.structure, self.solution.level, True)
        reached = wakfu_aptitudes.tiers_reached(table, self.solution.item_per_slot.values())
        return [self.source.set_name(ident) for ident in dict.fromkeys(one for one, _ in reached)]

    def unlocks(self):
        out = []
        for ident, _needs in self.solution.unlocks:
            piece = self.pieces.get(ident)
            if piece is not None:
                out.append(dict(piece_card(self.source, piece), conditions=[
                    one.text for one in data._conditions(self.source, piece.criteria)
                    if one.text]))
        return out

    def shortfalls(self):
        return [dict(zip(('name', 'is_game'), self.label(key)), asked=asked,
                     reached=_whole(reached))
                for key, asked, reached in self.solution.shortfalls]


def limited_kind(structure, ident):
    """'relic' or 'epic' for a piece that counts toward the limit of one, else None."""
    item = structure.get_item_by_id(ident)
    flags = (item.flags or ()) if item is not None else ()
    return next((kind for kind in EXCLUSIVE_PROPERTIES.values() if kind in flags), None)


def unlimited_kind(structure, piece):
    """'relic' or 'epic' for a piece of that rarity the game's data does not limit, else None."""
    kind = RARITIES.get(piece.rarity)
    if kind in EXCLUSIVE_PROPERTIES.values() and limited_kind(structure, piece.id) != kind:
        return kind
    return None


def past_limit(structure, pieces):
    """[{kind, names}] of the relics, then of the epics, that a set wears beside another one
    because they do not count toward the limit."""
    out = []
    for kind in EXCLUSIVE_PROPERTIES.values():
        free = [one.name for one in pieces if unlimited_kind(structure, one) == kind]
        counted = sum(limited_kind(structure, one.id) == kind for one in pieces)
        if free and len(free) + counted > 1:
            out.append({'kind': kind, 'names': free})
    return out


def named(idents, language):
    """[{id, name}] of items, the ones removed from the game included."""
    if not idents:
        return []
    with contextlib.closing(data.connect()) as conn:
        source = game_text.TextSource(conn, language)
        return [{'id': ident, 'name': source.item_name(ident) or str(ident)}
                for ident in idents]


def candidates(conn, language, position, level):
    """[Piece] a character of that level may wear in a slot, the highest first; a pet and a
    mount have no level to reach."""
    names = {}
    for held in (game_text.FALLBACK_LANGUAGE, language):
        names.update(conn.execute(
            'SELECT n.item, n.name FROM item_names n JOIN items i ON i.id = n.item'
            ' JOIN item_type_position p ON p.item_type = i.type'
            ' WHERE p.position = ? AND n.language = ?', (position, held)))
    found = [Piece(row[0], names.get(row[0]) or '', *row[1:]) for row in conn.execute(
        'SELECT i.id, i.level, i.type, r.rarity, p.gfx, c.criteria'
        ' FROM items i JOIN item_type_position t ON t.item_type = i.type'
        ' LEFT JOIN item_rarity r ON r.item = i.id'
        ' LEFT JOIN item_picture p ON p.item = i.id'
        ' LEFT JOIN item_criteria c ON c.item = i.id'
        ' WHERE t.position = ? AND i.removed = 0 AND (i.level <= ? OR ?)',
        (position, level, position in COMPANION_SLOTS))]
    return sorted(found, key=lambda one: (-one.level, -(one.rarity or 0),
                                          data._normalized(one.name), one.id))


def _whole(number):
    return int(number) if float(number).is_integer() else round(number, 1)


def search_state(solution):
    """A key of SEARCH_SENTENCES."""
    if solution.origin in (EDITED, CLOSEST, IMPORTED):
        return solution.origin
    return 'finished' if is_finished(solution) else 'open'


def can_go_on(solution):
    """Whether a longer search from the set may still find a better one."""
    return search_state(solution) == 'open'


def _in_columns(slots):
    by_key = {slot['key']: slot for slot in slots}
    return [[[by_key[key] for key in column] for column in pair] for pair in SLOT_COLUMNS]


def build(structure, solution, language, locked=(), *, include_turn=True):
    with contextlib.closing(data.connect()) as conn:
        turn = wakfu_page_turn.turn_of_set(solution) if include_turn else None
        page = _Page(conn, structure, solution, language, turn)
        states, passives, left_out = page.states(), page.passives(), page.left_out()
        left_out['sources'] = [one['name'] for one in states + passives if one['uncounted']]
        left_out['lowered'] = page.lowered()
        left_out['first_turn'] = [one['name'] for one in states + passives if one['first_turn']]
        slots = page.slots(frozenset(locked))
        state = search_state(solution)
        return {
            'slots': slots, 'slot_columns': _in_columns(slots),
            'past_limit': past_limit(structure, [
                page.pieces[ident] for ident in solution.item_per_slot.values()
                if ident in page.pieces]),
            'states': states,
            'aptitude_groups': page.aptitudes(),
            'passives': passives, 'passive_slots': solution.passive_slots,
            'turn': page.turn(turn), 'turn_gauge': wakfu_page_turn.gauge(turn),
            'turn_damage': (wakfu_page_turn.whole(turn) or None
                            if turn and wakfu_page_turn.shows_damage(solution.preset)
                            else None),
            'turn_goal': ({'name': str(wakfu_page_turn.GOALS[turn.goal]),
                           'value': wakfu_page_turn.whole(turn)}
                          if turn and turn.turn.casts
                          and solution.preset in wakfu_page_turn.GOAL_OF_PRESET else None),
            'turn_comes_first': wakfu_page_turn.comes_first(solution.preset),
            'resistance_range': page.resistance_range(),
            'headline': page.headline(), 'stat_groups': page.stats(),
            'left_out': left_out,
            'unlocks': page.unlocks(), 'unlock_count': solution.unlock_count,
            'shortfalls': page.shortfalls(),
            'enchanted': solution.enchanted, 'search_state': state,
            'search_sentence': SEARCH_SENTENCES[state], 'can_go_on': can_go_on(solution),
            'seconds': int(round(solution.seconds or 0)),
            'order_unsure': solution.order_unsure,
            'class_name': page.source.breed_name(solution.class_id) or '',
            'class_picture': static('chardata/classes/wakfu/portrait80/%d.webp'
                                    % (solution.class_id * 10)),
            'role': role_label(solution.preset),
            'elements': [str(ELEMENTS[name]) for name in solution.elements],
            'level': solution.level,
            'data_version': solution.data_version,
            'data_moved': solution.data_version != current_data_version(KIND),
            'credits': FORMULA_CREDITS,
            'game_text_lang': text_language(language),
        }
