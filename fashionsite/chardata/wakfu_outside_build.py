# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A Draft and the player's answers, made into a build of ours.

What the rules of the game refuse is left out one part at a time, each with its reason."""

import collections
import contextlib
import dataclasses
import itertools
import re

from django.utils.translation import gettext

from chardata import (wakfu_build_file, wakfu_build_options, wakfu_deck, wakfu_enchant,
                      wakfu_enchant_view, wakfu_encyclopedia_data, wakfu_items,
                      wakfu_spells_data)
from chardata.fashionista_build import NAME_LENGTH
from chardata.wakfu_game_text import TextSource
from chardata.wakfu_solution_page import ELEMENTS, RUNE_COLOURS, SLOT_NAMES
from fashionistapulp import (wakfu_legality, wakfu_presets, wakfu_runes, wakfu_sublimations,
                             wakfu_value)
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import get_supported_language
from fashionistapulp.wakfu_slots import SOLVED_SLOTS
from fashionistapulp.wakfu_stats import SPREAD_FAMILIES

GAME = wakfu_build_file.GAME

Row = collections.namedtuple('Row', 'card slot lines')
Pick = collections.namedtuple('Pick', 'field written options')

# Read on the finished build: the runes, the points and the other pieces decide them
FINISHED_RULES = (wakfu_legality.CONDITION, wakfu_legality.WORN_WITH, wakfu_legality.NOT_WORN_WITH,
                  wakfu_legality.STATE, wakfu_legality.CAP)
# The parts of a build, the first ones being the least to lose
PASSIVE, SUBLIMATION, SPECIAL, PIECE = 'passive', 'sublimation', 'special', 'piece'
# A piece the finished build cannot wear gives its place to another one this many times
MAX_ROUNDS = 4
_FAILS_IN = re.compile(r' in ([A-Z_0-9]+) fails ')


@dataclasses.dataclass
class Answers:
    """What the player filled in under a build already read, None where nothing was sent."""
    class_id: int = None
    level: int = None
    preset: str = None
    elements: tuple = None
    picks: dict = dataclasses.field(default_factory=dict)


@dataclasses.dataclass
class Outcome:
    class_id: int = None
    level: int = None
    preset: str = None
    elements: tuple = ()
    # What wakfu_build_options still asks before a build can be made
    missing: list = dataclasses.field(default_factory=list)
    reading: wakfu_build_file.Reading = None
    picks: list = dataclasses.field(default_factory=list)
    rows: list = dataclasses.field(default_factory=list)
    aptitudes: list = dataclasses.field(default_factory=list)
    points_title: str = ''
    sublimations: list = dataclasses.field(default_factory=list)
    actives: list = dataclasses.field(default_factory=list)
    passives: list = dataclasses.field(default_factory=list)
    # The builds of the file, by name, when it holds several, and the one read
    builds: tuple = ()
    build: int = 0
    # [(what was written, why it is left out)]
    left: list = dataclasses.field(default_factory=list)
    # What we chose where the text says nothing
    notes: list = dataclasses.field(default_factory=list)


def _rule_reason(rule):
    return {
        wakfu_legality.LEVEL: gettext('This item is above the level of the build.'),
        wakfu_legality.SAME_ITEM: gettext('The game does not let you wear this item twice.'),
        wakfu_legality.TWO_HANDED: gettext(
            'A two-handed weapon leaves no room for a second hand.'),
        wakfu_legality.RELIC: gettext('A build wears only one relic.'),
        wakfu_legality.EPIC: gettext('A build wears only one epic item.'),
        wakfu_legality.REMOVED: gettext('This item is no longer in the game.'),
        wakfu_legality.CLASS: gettext('This class cannot wear this item.'),
    }.get(rule) or gettext('With it, the build breaks a rule of the game.')


def _enchant_reason(rule):
    legality = wakfu_legality
    return {
        legality.RUNE_COLOUR: gettext('The colour of the socket does not match this rune.'),
        legality.RUNE_TIER: gettext('This rune level asks for a higher level item.'),
        legality.SUBLIMATION_PATTERN: gettext(
            'The sockets do not follow the colour order of this sublimation.'),
        legality.SUBLIMATION_SOCKETS: gettext('This item has too few sockets for it.'),
        legality.RELIC_SUBLIMATION: gettext('A build holds only one sublimation of this kind.'),
        legality.EPIC_SUBLIMATION: gettext('A build holds only one sublimation of this kind.'),
        legality.APTITUDE_CAP: gettext('More points than this characteristic can take.'),
        legality.APTITUDE_BUDGET: gettext('More points than this level gives.'),
    }.get(rule) or gettext('It cannot go there.')


class _Assembler:
    def __init__(self, draft, answers):
        self.draft, self.answers = draft, answers
        self.structure = get_structure(GAME)
        self.language = get_supported_language()
        self.texts = wakfu_enchant_view._texts(
            wakfu_enchant_view.data._stamp(), wakfu_enchant_view._game_language())
        self.spells = wakfu_spells_data.index(self.language)
        self.sublimations = wakfu_sublimations.load().SUBLIMATIONS
        self.places = collections.defaultdict(list)
        for kind, position in sorted(self.structure.get_type_positions(),
                                     key=lambda one: SOLVED_SLOTS.index(one[1])):
            self.places[kind].append(position)
        self.out = Outcome(left=list(draft.left))
        self.known_cards = {}
        # {number of a piece in the text: why the finished build cannot wear it}
        self.turned_down = {}

    def leave(self, what, reason):
        self.out.left.append((what, reason))

    def item(self, ident):
        return self.structure.get_item_by_id(ident)

    def cards(self, idents):
        new = [one for one in idents if one not in self.known_cards]
        self.known_cards.update({**dict.fromkeys(new), **wakfu_items.cards(new)})
        return {one: self.known_cards[one] for one in idents if self.known_cards[one]}

    def item_name(self, ident):
        found = self.cards([ident]).get(ident)
        return found['name'] if found else str(ident)

    def rune_name(self, ident):
        names = self.structure.shards[ident].names
        return names.get(self.language) or names.get('en') or str(ident)

    def sublimation_name(self, ident):
        return self.texts.sublimations.get(ident) or str(ident)

    def ability_name(self, ident):
        names = self.structure.aptitude_ability_names
        return names.get((ident, self.language)) or names.get((ident, 'en')) or str(ident)

    def spell_name(self, ident):
        return self.spells.spells[ident].name

    # The build itself

    def settle(self):
        out, draft, answers = self.out, self.draft, self.answers
        out.class_id = draft.class_id if answers.class_id is None else answers.class_id
        if out.class_id is None:
            breeds = collections.Counter(
                self.spells.spells[idents[0]].breed for idents, _text in draft.spells
                if len({self.spells.spells[one].breed for one in idents}) == 1)
            breeds.pop(wakfu_spells_data.EVERY_CLASS, None)
            if len(breeds) == 1:
                out.class_id = min(breeds)
                out.notes.append(gettext('The class comes from the spells.'))
        out.level = draft.level if answers.level is None else answers.level
        out.preset = answers.preset
        if out.preset is None and out.class_id in self.structure.get_breed_names():
            out.preset = wakfu_presets.default_preset(out.class_id)
            out.notes.append(gettext('Nothing here says what role you play: check the one '
                                     'chosen below.'))
        out.elements = (draft.elements if answers.elements is None else answers.elements)
        if answers.elements is None and not out.elements:
            out.elements = self.elements_of_the_pieces()
            if out.elements:
                out.notes.append(gettext('Your elements come from the lines of your items: '
                                         'check them below.'))

    def elements_of_the_pieces(self):
        seen = collections.Counter(one for piece in self.draft.pieces for one in piece.elements)
        most = max(seen.values(), default=0)
        return tuple(one for one in wakfu_value.ELEMENTS if most and seen[one] == most)

    # The pieces

    def choose_pieces(self):
        """[(piece, item id)], a name several items bear being asked for."""
        chosen = []
        for number, piece in enumerate(self.draft.pieces):
            idents = [one for one in piece.idents
                      if self.item(one) is not None and self.places.get(self.item(one).type)]
            if not idents:
                self.leave(piece.source or self.item_name(piece.idents[0]),
                           gettext('This item is not worn in a slot we know.'))
                continue
            chosen.append((number, piece, idents))
        if self.out.level is None and chosen:
            self.out.level = max(self.item(one).level for _number, _piece, idents in chosen
                                 for one in idents)
            self.out.notes.append(gettext('No level is written: we take the one of your highest '
                                          'item.'))
        return [(piece, self.pick(number, piece, idents)) for number, piece, idents in chosen]

    def pick(self, number, piece, idents):
        level = self.out.level or 0

        def rank(ident):
            item = self.item(ident)
            return (item.level <= level, item.level if item.level <= level else -item.level,
                    wakfu_sublimations.special_kind(item) is None, item.rarity, -ident)
        best = max(idents, key=rank)
        asked = self.answers.picks.get(number)
        chosen = asked if asked in idents else best
        if len(idents) > 1:
            cards = self.cards(idents)
            self.out.picks.append(Pick(
                'pick_%d' % number, piece.source or self.item_name(best),
                [dict(cards[one], checked=one == chosen)
                 for one in sorted(idents, key=rank, reverse=True) if one in cards]))
        return chosen

    def place(self, chosen):
        self.worn, self.levels, self.spread, self.pieces, self.numbers = {}, {}, {}, {}, {}
        self.runes, self.held_sublimations, self.specials = {}, {}, {}
        self.crowded = self.unsaid = False
        for number, (piece, ident) in enumerate(chosen):
            item = self.item(ident)
            reason = self.turned_down.get(number) or (
                _rule_reason(wakfu_legality.LEVEL) if item.level > self.out.level
                else _rule_reason(wakfu_legality.REMOVED) if item.removed else None)
            if reason:
                self.leave(self.item_name(ident), reason)
                self.drop_enchantment(piece)
                continue
            wanted = self.places[item.type]
            free = [one for one in ((piece.slot,) if piece.slot in wanted else wanted)
                    if one not in self.worn]
            if not free:
                self.crowded = True
                self.leave(self.item_name(ident), gettext(
                    'The slot already holds %(name)s.')
                    % {'name': self.item_name(self.worn[wanted[-1]])})
                self.drop_enchantment(piece)
                continue
            self.worn[free[0]] = ident
            self.pieces[free[0]], self.numbers[free[0]] = piece, number
            if piece.level is not None:
                self.levels[ident] = piece.level

    def drop_enchantment(self, piece, special=None):
        lost = [self.rune_name(rune) for _colour, rune, _tier in piece.runes
                if rune in self.structure.shards]
        lost += [self.sublimation_name(max(piece.sublimations))] if piece.sublimations else []
        lost += [self.sublimation_name(special)] if special is not None else []
        if lost:
            self.leave(', '.join(dict.fromkeys(lost)), gettext('Its item is left out.'))

    def broken(self, worn):
        """[(rule, text)] of what the pieces break by themselves."""
        found = wakfu_legality.violations(
            self.structure, self.out.level, {slot: self.item(one) for slot, one in worn.items()},
            class_id=self.out.class_id,
            levels={ident: level for ident, level in self.levels.items()
                    if ident in worn.values()})
        return [one for one in found if one[0] not in FINISHED_RULES]

    def unwear(self, position, reason):
        ident = self.worn.pop(position)
        self.levels.pop(ident, None)
        self.leave(self.item_name(ident), reason)
        for held in (self.runes, self.spread, self.held_sublimations):
            held.pop(position, None)
        self.drop_enchantment(self.pieces.pop(position), self.specials.pop(position, None))

    def obey(self):
        found = self.broken(self.worn)
        while found and self.worn:
            rest = {position: self.broken({slot: ident for slot, ident in self.worn.items()
                                           if slot != position})
                    for position in reversed(self.worn)}
            position = min(rest, key=lambda one: len(rest[one]))
            left = {rule for rule, _text in rest[position]}
            rule = next((rule for rule, _text in found if rule not in left), found[0][0])
            self.unwear(position, _rule_reason(rule))
            self.crowded = True
            found = rest[position]

    # Runes, sublimations and lines spread over elements

    def enchant(self):
        for position, piece in self.pieces.items():
            item = self.item(self.worn[position])
            sublimation = self.normal_sublimation(position, piece)
            self.runes[position] = self.sockets(item, piece, sublimation)
            if sublimation is not None:
                self.held_sublimations[position] = sublimation
            lines = self.lines_of(item, piece)
            if lines:
                self.spread[position] = lines
        for ident in self.draft.specials:
            self.special(ident)

    def known_sublimation(self, idents):
        known = [one for one in idents if one in self.sublimations]
        if not known:
            self.leave(self.sublimation_name(idents[0]),
                       gettext('We do not hold this sublimation.'))
            return None
        chosen = max(known, key=lambda one: self.sublimations[one][1])
        if len(known) > 1:
            self.out.notes.append(gettext('%(name)s: its level is not written, we take the '
                                          'highest.') % {'name': self.sublimation_name(chosen)})
        return chosen

    def normal_sublimation(self, position, piece):
        if not piece.sublimations:
            return None
        ident = self.known_sublimation(piece.sublimations)
        if ident is not None and self.sublimations[ident][2] != wakfu_sublimations.KIND_NORMAL:
            self.special(ident)
            return None
        return ident

    def special(self, ident):
        ident = self.known_sublimation((ident,))
        if ident is None:
            return
        kind = self.sublimations[ident][2]
        if kind == wakfu_sublimations.KIND_NORMAL:
            self.leave(self.sublimation_name(ident), _enchant_reason(None))
            return
        place = next((position for position, worn in self.worn.items()
                      if wakfu_sublimations.special_kind(self.item(worn)) == kind
                      and position not in self.specials), None)
        if place is None:
            self.leave(self.sublimation_name(ident), gettext(
                'It goes on a relic, and this build wears none free for it.')
                if kind == wakfu_sublimations.KIND_RELIC else gettext(
                'It goes on an epic item, and this build wears none free for it.'))
        else:
            self.specials[place] = ident

    def tier(self, item, ident, tier):
        most = wakfu_runes.allowed_tier(self.structure.shards[ident], item.level)
        if tier is None or tier > most:
            self.lowered.add((tier is None, item.id))
            return most
        return tier

    def sockets(self, item, piece, sublimation):
        """[[colour, rune, tier]] of a piece, coloured where the text says no colour."""
        most = wakfu_runes.sockets_of(item)
        self.lowered = set()
        given = []
        for colour, ident, tier in piece.runes:
            if ident not in self.structure.shards:
                self.leave(str(ident), gettext('The game has no rune with this number.'))
            elif len(given) == most:
                self.leave('%s, %s' % (self.item_name(item.id), self.rune_name(ident)),
                           gettext('This item has no socket left for this rune.'))
            else:
                given.append((colour, ident, self.tier(item, ident, tier)))
        for unwritten, ident in sorted(self.lowered):
            name = {'name': self.item_name(ident)}
            self.out.notes.append(
                gettext('%(name)s: the level of its runes is not written, we take the highest '
                        'it allows.') % name if unwritten else
                gettext('%(name)s: its runes come down to the highest level it allows.') % name)
        pattern = self.sublimations[sublimation][3] if sublimation is not None else ()
        colours = [one[0] for one in given]
        if None not in colours and (not pattern or wakfu_sublimations.pattern_fits(
                pattern, colours)):
            return [list(one) for one in given]
        if len(pattern) > most:
            pattern = ()
        rows = given + [(None, None, None)] * (most - len(given))
        found = self.arranged(rows, tuple(pattern)) if pattern else [
            [self.colour(row), row[1], row[2]] for row in given]
        if pattern:
            self.out.notes.append(gettext(
                '%(item)s: we chose the order and the colours of its sockets so that %(name)s '
                'counts.') % {'item': self.item_name(item.id),
                              'name': self.sublimation_name(sublimation)})
        return found

    def colour(self, row):
        colour, ident, _tier = row
        if colour is not None or ident is None:
            return colour
        own = self.structure.shards[ident].colour
        return own if own in wakfu_runes.RUNE_COLOURS else wakfu_runes.WHITE

    def arranged(self, rows, pattern):
        """The order of the sockets that holds a pattern with the fewest white ones."""
        white = wakfu_runes.WHITE

        def tried(order):
            out, whites = [], 0
            for at, row in enumerate(order):
                wanted = pattern[at] if at < len(pattern) else 0
                colour = self.colour(row)
                if wanted and colour is None:
                    colour = wanted
                elif wanted and colour not in (wanted, white):
                    colour, whites = white, whites + 1
                out.append([colour, row[1], row[2]])
            return whites, out
        return min((tried(order) for order in itertools.permutations(rows)),
                   key=lambda one: one[0])[1]

    def lines_of(self, item, piece):
        first = dict.fromkeys((*piece.elements, *self.out.elements, *wakfu_value.ELEMENTS))
        lines = []
        for stat, _value, count in item.element_spread or ():
            key = getattr(self.structure.get_stat_by_id(stat), 'key', None)
            if key not in SPREAD_FAMILIES:
                continue
            family = {name.split('_')[1]: name for name in SPREAD_FAMILIES[key]}
            lines.append([family[one] for one in first if one in family][:count])
            if len(piece.elements) < count:
                self.unsaid = True
        return lines

    def judge(self):
        """Leaves out the runes, sublimations and points that break a rule of their own."""
        snap = {'worn': self.worn, 'level': self.out.level}
        kept, problems = wakfu_enchant.judge(self.structure, snap, wakfu_enchant.Choices(
            {position: tuple(map(tuple, sockets)) for position, sockets in self.runes.items()},
            self.held_sublimations, self.specials, self.points))
        for one in problems:
            what = (self.ability_name(one.ident) if one.position is None else '%s, %s' % (
                self.item_name(self.worn[one.position]),
                self.rune_name(one.ident) if one.index is not None
                else self.sublimation_name(one.ident)))
            self.leave(what, _enchant_reason(one.rule))
        self.runes = {position: [list(one) for one in sockets]
                      for position, sockets in kept.runes.items()}
        self.held_sublimations, self.specials = kept.sublimations, kept.specials
        self.points = kept.aptitudes

    def legal_points(self):
        self.points = {}
        kept, broken = wakfu_enchant._kept(self.draft.aptitudes, lambda some: (
            wakfu_legality.aptitude_violations(self.structure, self.out.level, some)))
        self.points = kept
        for ident, rule in broken:
            self.leave(self.ability_name(ident), _enchant_reason(rule))

    # The spells

    def deck(self):
        spells, breeds = self.spells.spells, (self.out.class_id, wakfu_spells_data.EVERY_CLASS)
        actives, passives = [], []
        for idents, text in self.draft.spells:
            mine = [one for one in idents if spells[one].breed in breeds]
            if not mine:
                self.leave(self.spell_name(idents[0]) if text.isdigit() else text,
                           gettext('This spell is not one of this class.'))
                continue
            (passives if spells[mine[0]].passive else actives).append(mine[0])
        asked = wakfu_deck.Deck(tuple(dict.fromkeys(actives)), tuple(dict.fromkeys(passives)))
        unlocks = wakfu_spells_data.active_unlocks(self.spells, self.out.class_id)
        kept = wakfu_deck.playable(asked, self.out.class_id, self.out.level, unlocks)
        for ident in (*asked.actives, *asked.passives):
            if ident not in (*kept.actives, *kept.passives):
                self.leave(self.spell_name(ident), gettext(
                    'This spell comes at level %(level)d.') % {'level': spells[ident].unlock}
                    if spells[ident].unlock > self.out.level else gettext(
                    'No slot is left for this spell at this level.'))
        return kept

    # The end

    def given(self, passives, out=()):
        """The set section of the build, without the parts out."""
        worn = {position: ident for position, ident in self.worn.items()
                if (PIECE, position) not in out}

        def on_worn(held, kind=None):
            return {position: one for position, one in held.items()
                    if position in worn and (kind, position) not in out}
        return {
            'level': self.out.level, 'class_id': self.out.class_id, 'preset': self.out.preset,
            'elements': self.out.elements, 'battleground': False, 'worn': worn,
            'levels': {ident: level for ident, level in self.levels.items()
                       if ident in worn.values()},
            'runes': on_worn(self.runes),
            'sublimations': on_worn(self.held_sublimations, SUBLIMATION),
            'specials': on_worn(self.specials, SPECIAL), 'aptitudes': self.points,
            'passives': tuple(one for one in passives if (PASSIVE, one) not in out),
            'spread': on_worn(self.spread)}

    def broken_finished(self, choices, passives, out):
        """[(rule, text)] of what the finished build breaks without the parts out."""
        given = self.given(passives, out)
        if not given['worn']:
            return []
        try:
            return wakfu_build_file.finished(self.structure, choices, given).broken
        except (ValueError, KeyError) as problem:
            return [(None, str(problem))]

    def parts_out(self, choices, passives):
        """{part: rule} of the parts to leave out so that the finished build is a legal one."""
        fights = [(PASSIVE, one) for one in reversed(passives)]
        fights += [(SUBLIMATION, one) for one in reversed(self.held_sublimations)]
        fights += [(SPECIAL, one) for one in reversed(self.specials)]
        pieces = [(PIECE, one) for one in reversed(self.worn)]
        out = {}

        def broken(parts):
            return self.broken_finished(choices, passives, parts)
        found = broken(out)
        while found:
            # What holds without the effects of the fight is broken by one of them
            on_sheet = broken([*out, *fights])
            rules = {}
            for rule, text in on_sheet or found:
                at = _FAILS_IN.search(text)
                if at:
                    rules.setdefault((PIECE, at.group(1)), rule)
            tried = [one for one in fights if one not in out and (PIECE, one[1]) not in out
                     ] if not on_sheet else []
            tried += [one for one in pieces if one in rules] or [
                one for one in pieces if one not in out]
            rest = {one: broken([*out, one]) for one in tried}
            worst = min(tried, key=lambda one: len(rest[one]))
            out[worst] = rules.get(worst)
            found = rest[worst]
        back = True
        while back:
            back = next((one for one in out if not broken([part for part in out if part != one])),
                        None)
            out.pop(back, None)
        return out

    def solved(self, choices, passives):
        """(the solution, its passives), without the parts the finished build cannot hold;
        None when a piece turned down leaves its place to one refused for want of room."""
        out = self.parts_out(choices, passives)
        turned_down = {self.numbers[one]: self.condition_reason(self.worn[one])
                       for (kind, one), rule in out.items()
                       if kind == PIECE and rule in FINISHED_RULES}
        if turned_down and self.crowded and self.rounds < MAX_ROUNDS:
            self.turned_down.update(turned_down)
            return None
        for (kind, one), rule in out.items():
            if kind == PIECE:
                self.unwear(one, self.condition_reason(self.worn[one])
                            if rule in FINISHED_RULES else _rule_reason(rule))
            elif kind == PASSIVE:
                self.leave(self.spell_name(one), _rule_reason(rule))
            elif one in self.worn:
                held = self.specials if kind == SPECIAL else self.held_sublimations
                self.leave('%s, %s' % (self.item_name(self.worn[one]),
                                       self.sublimation_name(held.pop(one))), _rule_reason(rule))
        passives = tuple(one for one in passives if (PASSIVE, one) not in out)
        if not self.worn:
            return None, passives
        return wakfu_build_file.solution_of(
            self.structure, choices, self.given(passives)), passives

    def condition_reason(self, ident):
        """Says a condition of the item is not met, and lists its conditions as the game does."""
        criteria = getattr(self.item(ident), 'criteria', None)
        with contextlib.closing(wakfu_encyclopedia_data.connect()) as conn:
            lines = [one.text for one in wakfu_encyclopedia_data._conditions(
                TextSource(conn, self.language), criteria) if one.text]
        return gettext('The game does not let this build wear it: one of its conditions is not '
                       'met (%(conditions)s).') % {'conditions': ', '.join(lines)} if lines \
            else gettext('The game does not let this build wear it: one of its conditions '
                         'is not met.')

    def run(self):
        out = self.out
        self.rounds = 0
        self.settle()
        chosen = self.choose_pieces()
        choices = wakfu_build_options.WakfuChoices(
            class_id=out.class_id, preset=out.preset, elements=tuple(out.elements))
        out.missing = [one.code for one in wakfu_build_options.problems(
            self.structure, out.level, choices)]
        if out.missing:
            if out.class_id is None:
                out.missing = [one for one in out.missing if one != wakfu_build_options.ROLE]
            self.describe_unchecked(chosen)
            out.reading = wakfu_build_file.Reading(
                name=self.draft.name.strip()[:NAME_LENGTH], char_name='', level=out.level,
                choices=choices, problems=out.missing)
            return out
        left, notes, found = out.left, out.notes, None
        while found is None:
            self.rounds += 1
            out.left, out.notes = list(left), list(notes)
            self.legal_points()
            self.place(chosen)
            self.obey()
            self.enchant()
            if self.unsaid:
                out.notes.append(gettext('Some lines spread over several elements do not say '
                                         'which ones: we put yours first.'))
            self.judge()
            deck = self.deck()
            found = self.solved(choices, deck.passives)
        solution, passives = found
        if solution is None and self.points:
            choices = dataclasses.replace(choices, aptitudes=dict(self.points))
        deck = deck._replace(passives=passives)
        out.reading = wakfu_build_file.Reading(
            name=self.draft.name.strip()[:NAME_LENGTH], char_name='', level=out.level,
            choices=choices, problems=[], solution=solution, current=solution is not None,
            deck=deck if deck.actives or deck.passives else None)
        self.describe(deck)
        return out

    def describe_unchecked(self, chosen):
        """What the text says, for a build that still lacks an answer of the player."""
        out = self.out
        for piece, ident in chosen:
            card = self.cards([ident]).get(ident)
            runes = collections.Counter((rune, tier) for _colour, rune, tier in piece.runes
                                        if rune in self.structure.shards)
            lines = [' '.join(filter(None, ('%d x' % count, self.rune_name(rune),
                                            str(tier or ''))))
                     for (rune, tier), count in runes.items()]
            lines += [self.sublimation_name(one) for one in piece.sublimations[-1:]]
            if card:
                out.rows.append(Row(card, '', lines))
        out.sublimations = [self.sublimation_name(one) for one in self.draft.specials]
        out.aptitudes = ['%s %d' % (self.ability_name(ident), points)
                         for ident, points in sorted(self.draft.aptitudes.items())]
        out.points_title = self.texts.characteristics
        for idents, _text in self.draft.spells:
            mine = next((one for one in idents
                         if self.spells.spells[one].breed == out.class_id), idents[0])
            (out.passives if self.spells.spells[mine].passive else out.actives).append(
                self.spell_name(mine))

    def describe(self, deck):
        cards = self.cards(self.worn.values())
        for position in SOLVED_SLOTS:
            ident = self.worn.get(position)
            if ident not in cards:
                continue
            groups = collections.Counter(
                (rune, colour, tier) for colour, rune, tier in self.runes.get(position, ())
                if rune is not None)
            lines = [gettext('%(count)d x %(rune)s, level %(level)d (%(colour)s)') % {
                'count': count, 'rune': self.rune_name(rune), 'level': tier,
                'colour': RUNE_COLOURS[colour][1]}
                for (rune, colour, tier), count in groups.items()]
            lines += [self.sublimation_name(held[position])
                      for held in (self.held_sublimations, self.specials) if position in held]
            if ident in self.levels:
                lines.append(gettext('Level %(level)s') % {'level': self.levels[ident]})
            if self.spread.get(position):
                lines.append(', '.join(dict.fromkeys(
                    str(ELEMENTS[key.split('_')[1]]) for line in self.spread[position]
                    for key in line)))
            self.out.rows.append(Row(cards[ident], SLOT_NAMES[position], lines))
        self.out.aptitudes = ['%s %d' % (self.ability_name(ident), points)
                              for ident, points in sorted(self.points.items())]
        self.out.points_title = self.texts.characteristics
        self.out.actives = [self.spell_name(one) for one in deck.actives]
        self.out.passives = [self.spell_name(one) for one in deck.passives]


def assemble(draft, answers=None):
    return _Assembler(draft, answers or Answers()).run()
