#!/usr/bin/env python3
"""Write fashionistapulp/fashionistapulp/wakfu_special_items.py: the states of the
sublimations and gear, the class passives and the casts each spell allows, read from the
decoded Wakfu client.

    python itemscraper/generate_wakfu_special_items.py
    python itemscraper/generate_wakfu_special_items.py --counts
    python itemscraper/generate_wakfu_special_items.py --show 5073
    python itemscraper/generate_wakfu_special_items.py --show 6989 --passive

The generator walks the roots of every state (table 67) through the effect groups (29) and
the states they apply (action 304), carrying the triggers (table 68's seven arrays) and the
criteria met on the way. A leaf is an effect that names a characteristic, or a non stat
action. Each leaf belongs to one family and a state to the first family present in
PRIMARY_ORDER:

    A  a fixed stat at the start of combat, no criterion
    B  a stat at the start of combat under a criterion about the build only
    C  a conversion of one stat into others at the start of combat
    D  a criterion about the turn, at the start of combat or on a turn trigger
    E  everything the fight settles, damage lines, subtrees the client recomputes
    F  healing, G armor and resistance, H action points under a trigger or a criterion
    I  an action that is not a stat   J  a state that has no leaf at all

Only A, B and C are counted by the solver; every other leaf is listed with its reason.
The block is Ankama data, so it is ignored by git and never edited by hand. A failure
leaves the previous block in place.

The state changes of the 1.92 and 1.93 update notes were read from
    https://www.wakfu.com/en/mmorpg/news/patch-notes/1770254-haven-paddocks/details
    https://www.wakfu.com/en/mmorpg/news/patch-notes/1771828-update-1-93/details
"""

from __future__ import annotations

import argparse
import collections
import io
import json
import os
import pprint
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'fashionistapulp'))
from fashionistapulp import wakfu_aptitudes, wakfu_criteria, wakfu_sublimations  # noqa: E402
import wakfu_client  # noqa: E402
import wakfu_fight_criteria  # noqa: E402
from fashionistapulp.wakfu_stats import WAKFU_STATS  # noqa: E402

BLOCK = ROOT / 'fashionistapulp' / 'fashionistapulp' / 'wakfu_special_items.py'
CLIENT_DIR = ROOT / 'itemscraper' / 'wakfu_client'
RAW_DIR = ROOT / 'itemscraper' / 'wakfu_raw'

SUBLIMATION_TYPE = 812
APPLY_STATE = 304
CONVERSION = 913
CONVERSION_SOURCE_PARAM = 12
# With a third param of 1 these read their value as a percent of the characteristic itself
OWN_PERCENT_ACTIONS = frozenset((120, 122, 123, 124, 125, 130, 132, 133, 134, 135,
                                 173, 174, 175, 176))
OWN_PERCENT_PARAM = 2
# The breed the client gives the passives every class can take
GENERIC_BREED = -2
# A source kept, a share of it added to a target, up to a share of the level: the child
# (source, target and share in percent) and the cap, as the parent effect's percent of level
RECOMPUTED = 999
ADD_SHARE = 1038
# A recomputed effect whose plain children each take a share of the character level: the
# share is param 14 plus param 15 times the state level, in percent, and a child's second
# value is its factor
LEVEL_SHARE_BASE_PARAM = 14
LEVEL_SHARE_PER_PARAM = 15
# The trigger the client gives the recomputed effect of a share added to another stat
RECOMPUTE_TRIGGER = ('V', 1001)
ADD_SHARE_SOURCE, ADD_SHARE_TARGET, ADD_SHARE_PERCENT = 0, 2, 6
ADD_SHARE_CAP_PARAM = 14
# Param 4 of the child is 0 in the shape read here; any other value is another shape
ADD_SHARE_KEPT_PARAM = 4
# 913 params that shape the converted amount: an offset and a factor, each a base plus so much
# per state level, then two that are not understood. A short list holds the factor alone.
SHAPE_PARAM = 16
PLAIN_SHAPE = ((0, 0), (1, 0))
# A stat small enough for a conversion with an offset to be written out point by point
POINT_STATS = frozenset(('ap', 'mp', 'wp', 'range'))
MOST_POINTS = 20
# The sign the spell table gives what a cast takes of a class resource. The client's texts settle
# it: Resonance "costs an extra 25 QB per rune possessed" and holds -25 to -100, Hot Wheels makes
# the Microbot spell cost "1 SP" and that spell holds 1.
COST_SIGNS = {'HUPPERMAGE_RESOURCE': -1, 'SP': 1}
# {class resource: (breed, state the class always holds)}: that state fills the gauge from the WP
GAUGE_STATES = {'huppermage_resource': (19, 4069), 'sp': (16, 7675)}
GAIN_BREEZE = 1085
GAIN_CHARACTERISTIC = 39
CHARACTERISTIC_PARAM = 4
WP_GAINED = 67
ELEMENT_OF_CODE = {1: 'fire', 2: 'water', 3: 'earth', 4: 'air'}
# The elements a client action deals or heals in, by its id
ELEMENT_ACTIONS = {2: 'fire', 3: 'earth', 4: 'water', 5: 'air', 1083: 'light', 1084: 'light'}
FAMILIES = 'ABCDEFGHIJ'
PRIMARY_ORDER = 'EHGFDCBAIJ'
COUNTED = 'ABC'
KINDS = ('normal', 'relic', 'epic', 'gear', 'passives')

# Trigger arrays of table 68, in field order (ints_esQ to ints_esW)
TRIGGER_LETTERS = 'QRSTUVW'
TURN_LETTERS = 'QRST'
START_OF_COMBAT = ('V', 1028)
# V1003 fires at the start of each round, so the client's texts read it as the start of the
# fight too, and V1001 as the start of each turn, which comes after both.
ROUND_START = ('V', 1003)
FIGHT_START = frozenset((START_OF_COMBAT, ROUND_START))
TURN_START = ('V', 1001)
TURN_END = ('V', 1002)
# The ends that come once the first turn of the bearer is over: of the round, of their turn
ROUND_END = ('S', 1004)
AFTER_THE_TURN = frozenset((ROUND_END, ('S', 1002)))
# Ends the effects of a list, by their id
REMOVE_EFFECT = 421
REMOVE_STATE = 321
FIRST_TURN_CALL = 'GetFightCurrentTableTurn'
FIRST_ROUND = re.compile(FIRST_TURN_CALL + r'\(\)\s*==\s*1(?!\d)')
NO_TOP_LEVEL = 32767
# A test the live game always passes
LIVE_GAME = 'not GetBooleanSystemConfiguration("beta.mode")'
# Every hit the site computes is a direct one
INDIRECT_CALL = 'IsTriggeredByIndirectEffect'
LATE_FUNCTION = 'GetCharacLate'
STATE_LEVEL = 'StateLevel'
# Said of the leaves that wait for another turn than the first
ANOTHER_TURN = 'holds on later turns only'
# Tests a hit or a turn settles, whose usual answer is known: at full health, and closer than
# the distance asked. A penalty is counted under them, a bonus is not.
USUAL_TESTS = {'GetTotalHpInPercent': ('>', '>='), 'GetCharacInPct': ('>', '>='),
               'GetDistanceBetweenCasterAndTarget': ('<', '<=')}

# Calls a criterion can hold, by what they say. Anything else makes the leaf E. A stat call
# names the build whatever its target argument says: at the start of combat the effect target
# is the state bearer (the text of state 7256 reads its "target" masteries as the bearer's).
BUILD_CALLS = frozenset(wakfu_criteria.STAT_FUNCTIONS) | frozenset(
    wakfu_criteria.LEVEL_FUNCTIONS) | {'GetLevel', 'IsBreed', 'HasWeaponType'}
TURN_CALLS = frozenset((
    'IsTriggeredByMeleeEffect', 'IsTriggeredByIndirectEffect', 'IsTriggeredByZoneEffect',
    'IsActivatedByElement', 'IsActivatedBySpell', 'IsBackstabbed', 'IsFacestabbed',
    'IsSidestabbed', 'GetDistanceBetweenCasterAndTarget', 'IsTriggeringEffectCritical',
    'IsInDiagonal', 'HasLineOfSight', 'IsTriggeredByEffectWithREP'))
# A negated test of these holds: it guards the effect against a second application
WEAPON_CALL = 'HasWeaponType'
STATE_TESTS = frozenset(('HasState', 'HasStateFromLevel', 'HasStateFromUser'))

# Reviewed arbitrations. The generator counts the leaves each one decided (ARBITRATIONS).
ACTION_POINT_KEYS = frozenset(('AP', 'MP', 'WP'))
HEAL_KEYS = frozenset(('FINAL_HEAL_IN_PERCENT', 'HEAL_IN_PERCENT'))
GUARD_KEYS = frozenset((
    'ARMOR', 'ARMOR_GIVEN', 'ARMOR_RECEIVED', 'ARMOR_GIVEN_PERCENT',
    'ARMOR_RECEIVED_PERCENT', 'BLOCK', 'RES_IN_PERCENT', 'CRITICAL_RES', 'RES_BACKSTAB',
    'RES_FIRE_PERCENT', 'RES_WATER_PERCENT', 'RES_EARTH_PERCENT', 'RES_AIR_PERCENT'))
HEAL_ACTIONS = (24, 25)
ARMOR_ACTIONS = (1011, 1013)
DAMAGE_ACTIONS = (1, 1083)
# Rescales the damage, heal or bonus its carrier has just received
RESCALE = 430
# "Mise a jour du modificateur final de l'effet declencheur (HPLoss, HPGain ou ArmorGain)" in
# the client, whose damage and heal formulas add it to the damage inflicted and the heals
# performed percent. The trigger names what is changed, and the side byte of the effect that
# carries the trigger who does it: 1 the state bearer, 2 somebody else, on the bearer.
FINAL_SHARE = 1093
FINAL_SHARE_KEYS = {('Q', 2): 'final_dmg_in_percent', ('Q', 1): 'final_heal_in_percent',
                    ('Q', 5): 'final_dmg_fire_percent', ('Q', 6): 'final_dmg_water_percent',
                    ('Q', 7): 'final_dmg_air_percent', ('Q', 8): 'final_dmg_earth_percent'}
# Light damage, which takes the element its caster has the most mastery in: the share an element
# gets there under that test is the one of its key, read on both.
LIGHT_HIT = ('Q', 11)
HIGHEST_MASTERY = re.compile(
    r'GetCharac\("DMG_([A-Z]+)_PERCENT"\)\s*>=?\s*GetCharac\("DMG_([A-Z]+)_PERCENT"\)')
SECOND_APPLICATION = 'not HasState(6500)'
ELEMENT_SHARES = {'final_dmg_%s_percent' % element: element
                  for element in ('fire', 'water', 'earth', 'air')}
NO_TRIGGER = 'on the damage, heals or armor of a trigger that is not modelled'
# The ones a test about the hit itself settles keep the hits it names: a hit is a critical one or
# not, and element 6 of the client is Light.
HIT_KEYS = {
    ('final_dmg_in_percent', 'IsTriggeringEffectCritical()'): 'final_dmg_critical_percent',
    ('final_dmg_in_percent', 'not IsTriggeringEffectCritical()'): 'final_dmg_normal_percent',
    ('final_dmg_in_percent', 'IsActivatedByElement(6)'): 'final_dmg_light_percent',
    ('final_heal_in_percent', 'IsTriggeringEffectCritical()'): 'final_heal_critical_percent',
    ('final_heal_in_percent', 'not IsTriggeringEffectCritical()'): 'final_heal_normal_percent'}
GIVEN_SIDE = 1
OWN_CASTER = 2
STRUCTURE_ACTIONS = (330, 400, 304, RESCALE, FINAL_SHARE)

# The caps the descriptions of a sublimation item give
CAP_PATTERNS = (
    ('en', 'en', re.compile(r'stack up to level (\d+)')),
    ('fr', 'fr', re.compile(r'un niveau de (\d+)')),
    ('max_stacking', 'en', re.compile(r'Max Stacking: (\d+)')),
)

# States the official 1.92 and 1.93 notes change, by the title of their sublimation
NOTE_192 = 'https://www.wakfu.com/en/mmorpg/news/patch-notes/1770254-haven-paddocks/details'
NOTE_193 = 'https://www.wakfu.com/en/mmorpg/news/patch-notes/1771828-update-1-93/details'
NOTED_SUBLIMATIONS = (
    ('AP Return', '1.93', NOTE_193), ('AP Rupture', '1.93', NOTE_193),
    ('Dimensionality II', '1.92', NOTE_192), ('Recklessness', '1.92', NOTE_192),
    ('Secondary Burn', '1.92', NOTE_192), ('About-Turn', '1.92', NOTE_192))
# Activations per turn the 1.93 notes give AP Return and AP Rupture by sublimation level
NOTE_ACTIVATIONS = {2: 1, 4: 2, 6: 3}
CONCORDANT = 'CONCORDANT'
NOT_READ = 'NOT_READ'
ACTIVATION_TEST = re.compile(
    r'GetStateLevel\((\d+)\)\s*>\s*\(GetStateLevel\((\d+)\)\s*\*\s*(\d+)\)')


class GeneratorError(ValueError):
    pass


class Leaf:
    """One effect of a walk that names a characteristic or a non stat action."""

    def __init__(self, effect, action, key, p0, p1, triggers, criteria, source, levels,
                 shaped=False):
        self.effect = effect
        self.action = action
        self.key = key
        self.p0 = p0
        self.p1 = p1
        self.triggers = triggers
        self.criteria = criteria
        self.source = source
        self.levels = levels
        # Whether a conversion is above the leaf, which reads the amount it moves
        self.shaped = shaped
        self.family = None
        self.reason = ''
        self.atoms = ()
        self.added = False
        self.cap = None
        self.share = False
        self.late = False
        self.grows = False
        self.path = frozenset()
        self.within = frozenset()
        self.state_levels = None
        self.shape = None
        self.first_turn = False
        self.light_of = None


def number(value):
    return int(value) if value == int(value) else value


def alias(name):
    return wakfu_aptitudes.TEMPLATE_ALIASES.get(name, name)


def lower_key(name):
    """The stats table's spelling of a characteristic name."""
    return alias(name).lower()


class Naming:
    """Names the characteristic of an effect with the aptitude walker's own rules."""

    def __init__(self, action_texts, characteristics):
        self.texts = {int(action): text for action, text in action_texts.items()}
        self.by_id = {ident: name for name, ident in characteristics.items()}

    def characteristic(self, ident):
        name = self.by_id.get(int(ident))
        return None if name is None else alias(name)

    def leaf_key(self, effect):
        """(key, sign) for an effect that names a characteristic, else (None, reason)."""
        action = effect['action_id']
        sign = wakfu_aptitudes.CHARACTERISTIC_IN_PARAM.get(action)
        if sign is not None:
            named = int(effect['params'][4]) if len(effect['params']) > 4 else None
            key = self.characteristic(named) if named is not None else None
            if key is None:
                return None, 'characteristic %s is not in the client code' % named
            return key, sign
        shim = type('Structure', (), {'aptitude_action_texts': self.texts})()
        stand_in = type('Effect', (), {
            'action': action, 'params': effect['params'], 'id': effect['id']})()
        try:
            return wakfu_aptitudes._characteristic(shim, stand_in)
        except ValueError:
            return None, 'no characteristic'


def trigger_pairs(effect):
    return tuple((TRIGGER_LETTERS[index], int(code))
                 for index, codes in enumerate(effect.get('triggers') or ())
                 for code in codes)


class Analysis:
    """What a conjunction of criteria says: calls met, whether an `or` is in it, and the
    comparisons (function, key, operator, value) it holds."""

    def __init__(self):
        self.names = set()
        self.has_or = False
        self.turn_read = False
        self.atoms = []
        self.parsed = True


def _atom_key(call):
    if call.name in wakfu_criteria.STAT_FUNCTIONS and call.args:
        return str(call.args[0]).lower()
    return None


def _walk_tree(node, analysis):
    tree = wakfu_criteria
    if isinstance(node, tree.And):
        for child in node.children:
            _walk_tree(child, analysis)
    elif isinstance(node, tree.Or):
        analysis.has_or = True
        for child in node.children:
            _walk_tree(child, analysis)
    elif isinstance(node, tree.Hidden):
        _walk_tree(node.child, analysis)
    elif isinstance(node, tree.Not):
        inner = node.child
        call = inner.call if isinstance(inner, tree.Compare) else inner
        if isinstance(call, tree.Call) and call.name in STATE_TESTS | {INDIRECT_CALL}:
            return
        if isinstance(call, tree.Call) and call.name == WEAPON_CALL and call.args:
            analysis.names.add(call.name)
            analysis.atoms.append((call.name, None, '!=', tuple(call.args)))
            return
        analysis.names.add('not %s' % (call.name if isinstance(call, tree.Call) else '?'))
    elif isinstance(node, tree.Compare):
        if node.call.name == FIRST_TURN_CALL and node.op == '==' and node.value == 1:
            return
        analysis.names.add(node.call.name)
        analysis.atoms.append((node.call.name, _atom_key(node.call), node.op, node.value))
    elif isinstance(node, tree.Call):
        analysis.names.add(node.name)
        if node.name == WEAPON_CALL and node.args:
            analysis.atoms.append((node.name, None, '==', tuple(node.args)))
            return
        argument = node.args[0] if node.args else None
        analysis.atoms.append((node.name, None if argument is None else str(argument),
                               '==', 1))
    elif isinstance(node, tree.Const):
        if not node.value:
            analysis.names.add('False')


_CALL = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)\s*\(([^()]*)\)')
_OR = re.compile(r'\|\||\bor\b')
_NEGATED = re.compile(r'^\s*(?:not\s+|!)\s*[A-Za-z_]')


def _stat_atoms(text, breeds):
    """The conditions of a criterion that compares stats in a way the plain tree does not carry
    (an `or`, a sum, a remainder, the level), or None."""
    found = wakfu_fight_criteria.alternatives(text, breeds)
    if found is None:
        return None
    return list(found[0]) if len(found) == 1 else [
        (wakfu_fight_criteria.ANY, None, '', tuple(found))]


def on_some_hits(key, criteria):
    """(key, criteria left) of a FINAL_SHARE value: the key of the hits one of its tests names
    and the other tests, or the two as they came when none does."""
    tests = [re.split(r'\s+and\s+', text.strip()) if not re.search(r'\sor\s', text) else [text]
             for text in criteria]
    named = [one for one in {part for parts in tests for part in parts}
             if (key, one) in HIT_KEYS]
    if len(named) != 1:
        return key, criteria
    left = (' and '.join(part for part in parts if part != named[0]) for parts in tests)
    return HIT_KEYS[key, named[0]], tuple(text for text in left if text)


def share_text(base, per_level):
    return ' + '.join([str(number(base))] * bool(base or not per_level)
                      + ['%s x level' % number(per_level)] * bool(per_level)) + '% '


def highest_mastery(criteria):
    """The element, as the keys spell it, that criteria ask to be the highest elemental mastery
    of the build and nothing else, or None."""
    text = ' '.join(criteria)
    pairs = HIGHEST_MASTERY.findall(text)
    left = HIGHEST_MASTERY.sub('', text).replace(SECOND_APPLICATION, '')
    if (len({one for one, _other in pairs}) == 1 and len({other for _one, other in pairs}) == 3
            and not re.sub(r'\band\b|[()\s]', '', left)):
        return pairs[0][0].lower()
    return None


def with_their_light(leaves):
    """The leaves with the share of one element and the same share on Light told once, by the key
    of the element, which reads both. A share with no such twin is not a line."""
    lit = {(leaf.light_of, leaf.reason) for leaf in leaves if leaf.light_of}
    told = set()
    for leaf in leaves:
        if leaf.key in ELEMENT_SHARES:
            twin = (ELEMENT_SHARES[leaf.key], share_text(leaf.p0, leaf.p1) + NO_TRIGGER)
            if twin in lit:
                told.add(twin)
            else:
                leaf.key, leaf.p0, leaf.p1 = '', 0, 0
                leaf.reason = twin[1]
    return [leaf for leaf in leaves if (leaf.light_of, leaf.reason) not in told]


def analyse(texts, breeds=None, own=None):
    """The Analysis of criteria that all hold (a conjunction of the texts).

    With `breeds` ({client name: id}) the turn number is read as on the first turn, and `own`
    is the spell the character has in the deck."""
    analysis = Analysis()
    for text in texts:
        if breeds is not None:
            read = wakfu_fight_criteria.at_turn(text, wakfu_fight_criteria.FIRST_TURN)
            analysis.turn_read = analysis.turn_read or read != text
            text = re.sub(r'IsSpellInDeck\(%s, "caster"\)' % own, 'True', read)
        try:
            tree = wakfu_criteria.parse(text)
        except wakfu_criteria.CriteriaError:
            tree = None
        if breeds is not None and (_OR.search(text) if tree is not None
                                   else wakfu_sublimations.text_clauses(
                                       ' '.join(text.split())) is None):
            atoms = _stat_atoms(text, breeds)
            if atoms is not None:
                analysis.names.add('GetCharac')
                analysis.atoms.extend(atoms)
                continue
        if tree is not None:
            _walk_tree(tree, analysis)
            continue
        analysis.parsed = False
        found = _CALL.findall(text)
        names = {name for name, _args in found}
        if _OR.search(text):
            analysis.has_or = True
        elif breeds is not None and re.search(r'\bFalse\b', text):
            analysis.names.add('False')
        if names and names <= STATE_TESTS and _NEGATED.match(text):
            continue
        analysis.names.update(names)
        analysis.atoms.append(('text', ' '.join(text.split()), '', 0))
        if not found:
            analysis.names.add('unreadable')
    return analysis


def is_penalty(leaf):
    return min(leaf.p0, leaf.p1) < 0 >= max(leaf.p0, leaf.p1)


def is_late(leaf, analysis):
    """True for a leaf of each turn's start that holds while some stat totals are not above
    zero ("the secondary masteries are 0 or less"): the first turn reads them once the start
    of the fight has been applied. So does a penalty for the bearer's own armor."""
    others = {pair for pair in leaf.triggers if pair != START_OF_COMBAT}
    if others == {TURN_START} and is_penalty(leaf) \
            and analysis.atoms == [('GetCharac', 'armor', '>', 0)]:
        return True
    return (others == {TURN_START} and not analysis.has_or and analysis.names <= BUILD_CALLS
            and any(atom[0] == 'GetCharac' for atom in analysis.atoms)
            and all(atom[0] not in wakfu_criteria.STAT_FUNCTIONS
                    or atom[:1] + atom[2:] == ('GetCharac', '<=', 0) for atom in analysis.atoms))


def on_first_turn(leaf, analysis):
    """True for a leaf that is there during the bearer's whole first turn although it comes with
    the start of the turn or goes with its end."""
    others = {pair for pair in leaf.triggers if pair not in FIGHT_START}
    if not others or not others <= AFTER_THE_TURN | {TURN_START} \
            or not set(leaf.triggers) & (FIGHT_START | {TURN_START}):
        return False
    if TURN_START in others:
        return ((leaf.key or '').upper() not in ACTION_POINT_KEYS
                and not any(atom[0] in wakfu_criteria.STAT_FUNCTIONS or atom[0] in (
                    'text', wakfu_fight_criteria.SUM, wakfu_fight_criteria.ANY)
                    for atom in analysis.atoms))
    return True


def is_usual(leaf, analysis):
    """True for a penalty behind the one test of USUAL_TESTS that a turn meets as a rule."""
    return (is_penalty(leaf) and len(analysis.atoms) == 1 and len(analysis.names) == 1
            and analysis.atoms[0][2] in USUAL_TESTS.get(analysis.atoms[0][0], ()))


def keyed_family(key, triggers, analysis, convert, late=False):
    """(family, reason) of a leaf that names a characteristic; the match order is the
    design's: C, H, A, B, D, F, G, E. late: the leaf is there on the whole first turn, so its
    triggers do not matter."""
    if 'False' in analysis.names:
        return 'E', '%s %s' % (key.upper(), ANOTHER_TURN)
    others = set() if late else {pair for pair in triggers if pair not in FIGHT_START}
    names = analysis.names
    build_only = names <= BUILD_CALLS
    if analysis.has_or and not others:
        return 'E', 'an or criterion'
    if convert and not others and build_only:
        return 'C', 'conversion at the start of combat'
    upper = key.upper()
    if upper in ACTION_POINT_KEYS and (others or not build_only):
        return 'H', '%s under a trigger or a criterion' % upper
    if not others:
        if not names:
            return 'A', 'fixed at the start of combat'
        if build_only:
            return 'B', 'a criterion about the build'
        if names <= BUILD_CALLS | TURN_CALLS:
            return 'D', 'a criterion about the turn'
        return 'E', 'a criterion the fight settles'
    if upper in HEAL_KEYS:
        return 'F', '%s under a trigger' % upper
    if upper in GUARD_KEYS:
        return 'G', '%s under a trigger' % upper
    if names and names <= BUILD_CALLS | TURN_CALLS \
            and all(letter in TURN_LETTERS for letter, _code in others):
        return 'D', 'a turn trigger with a criterion about the turn'
    return 'E', '%s under a trigger' % upper


def share_family(leaf, analysis):
    """(family, reason) of a share of a stat added to another, the source kept."""
    others = {pair for pair in leaf.triggers
              if pair not in (START_OF_COMBAT, RECOMPUTE_TRIGGER)}
    if others or analysis.has_or or not analysis.names <= BUILD_CALLS:
        return 'E', 'a share of a stat added to another under a trigger or a criterion'
    return 'C', 'a share of a stat added to another, recomputed in the fight'


def shape_of(effect):
    """((base, per level) of the offset, (base, per level) of the factor) of a conversion, None
    when a parameter is not understood."""
    values = [round(value, 6) for value in effect['params'][SHAPE_PARAM:]]
    if len(values) == 2:
        # A short list with no factor moves the whole stat ("reduces Dodge to 0")
        values = [0, 0] + (values if any(values) else [1, 0])
    if len(values) < 4 or any(values[4:]) or not any(values[2:4]) or min(values[2:4]) < 0:
        return None
    return (values[0], values[1]), (values[2], values[3])


def reads_shape(leaf, state, cap):
    """Whether the block can carry what a leaf under a conversion gives."""
    if leaf.shape is None:
        return False
    offset, factor = leaf.shape
    if any(offset):
        return state and bool(cap) and leaf.source in POINT_STATS
    low, high = leaf.levels
    return (not leaf.p0 and bool(leaf.p1) and (low or 0) <= 1
            and (state or not factor[1])
            and (leaf.shape == PLAIN_SHAPE or high is None or high >= NO_TOP_LEVEL)
            and (leaf.shape == PLAIN_SHAPE or leaf.p1 == int(leaf.p1)))


def point_lines(leaves, cap):
    """{(level, points): value} the leaves of conversions with an offset add together, each
    pair being what one more point of the source gives at a state level."""
    out = {}
    for level in range(1, cap + 1):
        before = 0
        for points in range(MOST_POINTS + 1):
            value = 0
            for leaf in leaves:
                (base, per), (factor, more) = leaf.shape
                amount = max(0, int(round(base + per * level + (factor + more * level) * points,
                                          6)))
                low, high = leaf.levels
                if (low or 0) <= amount <= (NO_TOP_LEVEL if high is None else high):
                    value += leaf.p0 + leaf.p1 * amount
            if value != before:
                out[(level, points)] = number(value - before)
                before = value
    return out


def ranged_family(leaf, levels):
    """(family, reason) of a counted leaf that holds for some effect levels only."""
    reason = 'the effect holds for levels %s to %s only' % levels
    return ('H' if (leaf.key or '').upper() in ACTION_POINT_KEYS else 'E'), reason


def action_family(action, triggers, analysis):
    """(family, reason) of a leaf that names no characteristic."""
    if action in wakfu_aptitudes.SUBTREE_DROPPED:
        return 'E', 'the client recomputes the subtree in the fight'
    if action in HEAL_ACTIONS:
        return 'F', 'heal action %d' % action
    if action in ARMOR_ACTIONS:
        return 'G', 'armor action %d' % action
    if action in DAMAGE_ACTIONS:
        return 'E', 'damage action %d' % action
    return 'I', 'action %d is not a stat' % action


class Tables:
    """The decoded client tables a walk reads."""

    def __init__(self, tables, texts, code):
        self.effects = {record['id']: record for record in tables['effects']}
        self.groups = {record['id']: record['effect_ids'] for record in tables['groups']}
        self.states = {record['id']: record for record in tables['states']}
        self.spells = {record['id']: record for record in tables['spells']}
        families = texts['texts']
        self.state_names = families['state_names']['en']
        self.state_texts = families['state_descriptions']['en']
        self.spell_names = families['spell_names']['en']
        self.effect_texts = families['effect_texts']['en']
        self.naming = Naming(families['action_texts']['en'], code['characteristics'])
        self.breeds = {name.split('{')[0].upper(): int(ident) for ident, name in
                       texts['texts'].get('breed_names', {}).get('en', {}).items()}
        self.ranged = collections.Counter()
        self.dropped = collections.Counter()
        if not self.effects or 'triggers' not in next(iter(self.effects.values())):
            raise GeneratorError('tables.json has no trigger arrays: decode the client again')

    def share_children(self, effect):
        """[(source, target, share, cap)] of a recomputed effect whose children each add a
        share of one characteristic to another, the source kept; None for any other shape.

        cap is the parent's limit as a share of the level, None when it names none."""
        children = [self.effects.get(member) for member in self.groups.get(effect['id'], ())]
        if not children or any(child is None or child['action_id'] != ADD_SHARE
                               or len(child['params']) <= ADD_SHARE_PERCENT
                               or (child.get('criterion') or '').strip()
                               or any(child.get('triggers') or ())
                               or (len(child['params']) > ADD_SHARE_KEPT_PARAM
                                   and child['params'][ADD_SHARE_KEPT_PARAM])
                               for child in children):
            return None
        params = effect['params']
        cap = params[ADD_SHARE_CAP_PARAM] / 100 if len(params) > ADD_SHARE_CAP_PARAM else 0
        found = []
        for child in children:
            values = child['params']
            source = self.naming.characteristic(values[ADD_SHARE_SOURCE])
            target = self.naming.characteristic(values[ADD_SHARE_TARGET])
            if source is None or target is None or not values[ADD_SHARE_PERCENT]:
                return None
            found.append((lower_key(source), lower_key(target),
                          number(round(values[ADD_SHARE_PERCENT] / 100, 6)),
                          number(cap) if cap else None))
        return found

    def level_shares(self, effect):
        """([(key, base, per level)], rest) of a recomputed effect: its plain children, or the
        plain effects of a state it applies, each take a share of the character level, in
        percent. rest: another child waits for a trigger. None for any other shape."""
        params = effect['params']
        if len(params) <= LEVEL_SHARE_PER_PARAM:
            return None
        base, per = params[LEVEL_SHARE_BASE_PARAM], params[LEVEL_SHARE_PER_PARAM]
        children = [self.effects.get(member) for member in self.groups.get(effect['id'], ())]
        if not (base or per) or not children:
            return None
        waiting = [child for child in children
                   if child and not set(trigger_pairs(child)) <= AFTER_THE_TURN]
        children = [child for child in children if child not in waiting]
        if len(children) == 1 and children[0] and children[0]['action_id'] == APPLY_STATE \
                and not (children[0].get('criterion') or '').strip() \
                and tuple(children[0]['params'][2:4]) == (0, 1):
            state = self.states.get(int(children[0]['params'][0]), {})
            children = [self.effects.get(member) for member in state.get('effect_ids', ())]
        found = []
        for child in children:
            if (child is None or (child.get('criterion') or '').strip() not in ('', LIVE_GAME)
                    or not set(trigger_pairs(child)) <= AFTER_THE_TURN
                    or self.groups.get(child['id'])
                    or child['action_id'] in STRUCTURE_ACTIONS + (CONVERSION, RECOMPUTED)
                    or len(child['params']) < 2 or child['params'][0] or not child['params'][1]):
                return None
            key, sign = self.naming.leaf_key(child)
            if not key or not isinstance(sign, int):
                return None
            factor = sign * child['params'][1]
            found.append((lower_key(key), number(round(base * factor, 6)),
                          number(round(per * factor, 6)), trigger_pairs(child)))
        return (found, bool(waiting)) if found else None

    def final_shares(self, effect, event, triggers, criteria, convert, levels, shaped):
        """[Leaf] of a FINAL_SHARE effect: one per kind of value the bearer deals that it
        changes for every hit or heal, else one that says why it is not counted.

        event: (carrier, triggers and criteria met above it) of the nearest trigger."""
        effect_id, params = effect['id'], effect['params']
        carrier, armed, asked = event or (None, triggers, criteria)
        pairs = trigger_pairs(carrier) if carrier else ()
        met = ' '.join(criteria[len(asked):])
        percent = share_text(params[0], params[1])
        refused = None
        if not pairs or not set(pairs) <= set(FINAL_SHARE_KEYS):
            refused = NO_TRIGGER
        elif carrier['trigger_side'] != GIVEN_SIDE:
            refused = 'on the damage or heals received'
        elif convert is not None or trigger_pairs(effect):
            refused = 'on the damage or heals dealt, in a shape the model does not carry'
        elif 'arget"' in met or ('GetCharac' in met
                                 and carrier['trigger_caster'] != OWN_CASTER):
            refused = 'on the damage or heals dealt, under a criterion about the target'
        if refused:
            leaf = Leaf(effect_id, FINAL_SHARE, '', 0, 0, triggers, criteria, convert, levels,
                        shaped)
            leaf.reason = percent + refused
            if pairs == (LIGHT_HIT,) and carrier['trigger_side'] == GIVEN_SIDE:
                leaf.light_of = highest_mastery(criteria)
            return [leaf]
        found = []
        for pair in sorted(set(pairs)):
            key, left = on_some_hits(FINAL_SHARE_KEYS[pair], criteria)
            found.append(Leaf(effect_id, FINAL_SHARE, key, number(params[0]),
                              number(params[1]), armed, left, convert, levels, shaped))
        return found

    def walk(self, roots, seen):
        """[Leaf] under the effect ids `roots`, in walk order."""
        leaves = []
        worn = frozenset(seen)

        def place(before, path, at_level, shape, states):
            for leaf in leaves[before:]:
                leaf.within = leaf.within or states - worn
                leaf.shape = leaf.shape or shape
                leaf.path = leaf.path or path
                leaf.state_levels = leaf.state_levels or at_level

        def visit(effect_id, triggers, criteria, convert, states, path, shaped=False,
                  event=None, within=None, at_level=None, shape=None):
            effect = self.effects.get(effect_id)
            if effect is None or effect_id in path:
                return
            text = (effect.get('criterion') or '').strip()
            if text == 'False':
                self.dropped['False'] += 1
                return
            if 'False' in analyse((text,)).names:
                self.dropped['and False'] += 1
                return
            if any(letter in TURN_LETTERS for letter, _code in trigger_pairs(effect)):
                event = (effect, triggers, criteria)
            triggers = triggers + trigger_pairs(effect)
            criteria = criteria + ((text,) if text else ())
            action = effect['action_id']
            levels = (effect.get('min_level'), effect.get('max_level'))
            before, trail = len(leaves), path | {effect_id}
            if worn and states == worn and convert is None \
                    and (levels[1] or NO_TOP_LEVEL) < NO_TOP_LEVEL:
                at_level, levels = levels, (0, NO_TOP_LEVEL)
            if (levels[1] or NO_TOP_LEVEL) < NO_TOP_LEVEL:
                within = levels
            elif within:
                levels = within
            shares = self.share_children(effect) if action == RECOMPUTED else None
            if shares:
                for source, target, share, cap in shares:
                    leaves.append(Leaf(effect_id, action, target, share, 0, triggers,
                                       criteria, source, levels, shaped))
                    leaves[-1].added = True
                    leaves[-1].cap = cap
                place(before, trail, at_level, shape, states)
                return
            level_shares = self.level_shares(effect) \
                if action == RECOMPUTED and convert is None else None
            if level_shares:
                for key, base, per, ends in level_shares[0]:
                    leaves.append(Leaf(effect_id, action, key, base, per, triggers + ends,
                                       criteria, convert, levels, shaped))
                    leaves[-1].share = True
                if level_shares[1]:
                    leaves.append(Leaf(effect_id, action, None, 0, 0, triggers, criteria,
                                       convert, levels, shaped))
                place(before, trail, at_level, shape, states)
                return
            if action in wakfu_aptitudes.SUBTREE_DROPPED:
                leaves.append(Leaf(effect_id, action, None, 0, 0, triggers, criteria, convert,
                                   levels, shaped))
                return
            if action == CONVERSION:
                params = effect['params']
                named = (self.naming.characteristic(params[CONVERSION_SOURCE_PARAM])
                         if len(params) > CONVERSION_SOURCE_PARAM else None)
                convert = lower_key(named) if named else '?'
                shaped, shape = True, shape_of(effect)
            elif action == APPLY_STATE:
                inner = int(effect['params'][0])
                if inner in self.states and inner not in states:
                    first = len(leaves)
                    for root in self.states[inner]['effect_ids']:
                        visit(root, triggers, criteria, convert, states | {inner}, path, shaped,
                              event, within, at_level, shape)
                    if ROUND_START in triggers:
                        self.apply_level(effect, criteria, leaves[first:])
            elif action == FINAL_SHARE:
                leaves.extend(self.final_shares(effect, event, triggers, criteria, convert,
                                                levels, shaped))
            elif action == RESCALE:
                leaves.append(Leaf(effect_id, action, '', 0, 0, triggers, criteria, convert,
                                   levels, shaped))
                leaves[-1].reason = 'a change of the damage, heal or bonus just received'
            elif action not in STRUCTURE_ACTIONS:
                key, sign = self.naming.leaf_key(effect)
                params = effect['params']
                first = params[0] if params else 0
                second = params[1] if len(params) > 1 else 0
                if isinstance(sign, int):
                    source = convert
                    if (action in OWN_PERCENT_ACTIONS and convert is None
                            and len(params) > OWN_PERCENT_PARAM
                            and params[OWN_PERCENT_PARAM] == 1):
                        source = lower_key(key)
                        first, second = first / 100, second / 100
                    leaves.append(Leaf(effect_id, action, lower_key(key), number(sign * first),
                                       number(sign * second), triggers, criteria, source,
                                       levels, shaped))
                elif sign.startswith('characteristic'):
                    leaves.append(Leaf(effect_id, action, '', 0, 0, triggers, criteria,
                                       convert, levels, shaped))
                    leaves[-1].reason = sign
                else:
                    leaves.append(Leaf(effect_id, action, None, number(first), number(second),
                                       triggers, criteria, convert, levels, shaped))
            place(before, trail, at_level, shape, states)
            for member in self.groups.get(effect_id, ()):
                visit(member, triggers, criteria, convert, states, trail, shaped,
                      event, within, at_level, shape)

        for root in roots:
            visit(root, (), (), None, frozenset(seen), frozenset())
        return leaves

    def apply_level(self, effect, criteria, leaves):
        """Read the leaves of a state applied at the start of a round at the level the effect
        gives it, base plus per level of its own; one that stacks grows from round to round."""
        inner, params = self.states[int(effect['params'][0])], effect['params']
        first_only = any(FIRST_ROUND.search(text) for text in criteria)
        base, per = params[2:4] if len(params) > 3 else (0, 1)
        for leaf in leaves:
            leaf.grows = leaf.grows or bool(inner.get('cumulable')) and not first_only
            leaf.p0, leaf.p1 = number(leaf.p0 + leaf.p1 * base), number(leaf.p1 * per)

    def classify(self, leaf, own=None, ended=frozenset(), given=frozenset(), cap=None,
                 lost=frozenset()):
        """Set the family, the reason and the comparisons of a leaf.

        ended: the effects something in the fight takes away; given: the keys the source
        already gives for good at the start of the fight, which a turn's start repeats; cap:
        the most levels a sublimation counts; lost: the states a later moment takes away."""
        analysis = analyse(leaf.criteria, self.breeds, own)
        leaf.atoms = analysis.atoms
        if leaf.added:
            leaf.family, leaf.reason = share_family(leaf, analysis)
        elif leaf.key == '':
            leaf.family = 'E'
        elif leaf.key is None:
            leaf.family, leaf.reason = action_family(leaf.action, leaf.triggers, analysis)
        else:
            late = is_late(leaf, analysis)
            turn = on_first_turn(leaf, analysis) and not (
                TURN_START in leaf.triggers and (leaf.key in given or ended & leaf.path))
            leaf.family, leaf.reason = keyed_family(
                leaf.key, leaf.triggers, analysis, leaf.source, late or turn)
            if leaf.family not in COUNTED and is_usual(leaf, analysis) and (
                    turn or set(leaf.triggers) <= FIGHT_START):
                leaf.family, leaf.reason = 'A', 'a penalty under the usual state of a turn'
                leaf.atoms = analysis.atoms = []
            if leaf.family in COUNTED and (
                    analysis.turn_read and not any(
                        FIRST_ROUND.search(text) for text in leaf.criteria)
                    or leaf.grows or ROUND_END in leaf.triggers or leaf.within & lost):
                leaf.first_turn = True
        if leaf.family in COUNTED and leaf.key and not leaf.added and is_late(leaf, analysis):
            leaf.late = True
            analysis.atoms = [(LATE_FUNCTION,) + atom[1:] if atom[0] == 'GetCharac' else atom
                              for atom in analysis.atoms]
            leaf.atoms = analysis.atoms
        if leaf.family == 'C' and leaf.shaped:
            if not reads_shape(leaf, own is None, cap):
                leaf.family = 'E'
                leaf.reason = 'a conversion with an offset or a factor the model does not carry'
            elif leaf.shape == PLAIN_SHAPE and (leaf.levels[1] or NO_TOP_LEVEL) < NO_TOP_LEVEL:
                analysis.atoms = leaf.atoms = analysis.atoms + [
                    ('GetCharac', leaf.source, '<=', leaf.levels[1])]
        elif leaf.levels not in ((0, NO_TOP_LEVEL), (0, 2 ** 31 - 1), (None, None), (0, None)):
            self.ranged[leaf.family] += 1
            if leaf.family in COUNTED:
                leaf.family, leaf.reason = ranged_family(leaf, leaf.levels)
        if leaf.family in COUNTED and leaf.state_levels:
            low, high = leaf.state_levels
            leaf.family = 'B' if leaf.family == 'A' else leaf.family
            if (leaf.key or '').upper() in ACTION_POINT_KEYS:
                leaf.family, leaf.reason = ranged_family(leaf, leaf.state_levels)
            analysis.atoms = leaf.atoms = analysis.atoms + [
                (STATE_LEVEL, None, '>=', low), (STATE_LEVEL, None, '<=', high)]
        return analysis

    def entry(self, roots, seen, cap=None, own=None):
        """The block entry of an effect tree: family, lines, conditions, conversions and
        uncounted leaves, plus the Leaf list for display.

        cap: the most levels a sublimation counts; own: the spell id of a passive."""
        leaves = self.walk(roots, seen)
        leaves = with_their_light(leaves)
        ended = {int(leaf.p0) for leaf in leaves if leaf.action == REMOVE_EFFECT
                 and not set(leaf.triggers) <= FIGHT_START | {TURN_START, TURN_END}}
        given = {leaf.key for leaf in leaves if leaf.key and set(leaf.triggers) <= FIGHT_START
                 and not leaf.criteria}
        lost = {int(leaf.p0) for leaf in leaves if leaf.action == REMOVE_STATE
                and not set(leaf.triggers) <= FIGHT_START}
        analyses = [self.classify(leaf, own, ended, given, cap, lost) for leaf in leaves]
        conditions = []
        points = collections.defaultdict(list)
        lines, shares, conversions, left_out, placed, losses = [], [], [], [], [], []
        for leaf, analysis in zip(leaves, analyses):
            if leaf.family in 'AB':
                guards = guard_indexes(conditions, analysis)
                if not (leaf.triggers or leaf.share or guards):
                    placed.append(len(lines))
                elif (set(leaf.triggers) == {START_OF_COMBAT} and not leaf.share and not guards
                      and max(leaf.p0, leaf.p1) <= 0):
                    losses.append(len(lines))
                (shares if leaf.share else lines).append(
                    (leaf.family, leaf.key, leaf.p0, leaf.p1, guards))
            elif leaf.family == 'C':
                if leaf.shaped and any(leaf.shape[0]):
                    points[(leaf.source, leaf.key, tuple(analysis.atoms))].append(leaf)
                    continue
                guards = guard_indexes(conditions, analysis)
                sign = -1 if (leaf.p0 < 0 or leaf.p1 < 0) else 1
                share, times = (abs(leaf.p0), abs(leaf.p1)), 1
                if leaf.shaped and leaf.shape == PLAIN_SHAPE:
                    share = (abs(leaf.p1), 0)
                elif leaf.shaped:
                    share, times = leaf.shape[1], int(abs(leaf.p1))
                conversions += [(leaf.source, leaf.key) + share + (sign, guards)
                                + (() if leaf.cap is None else (leaf.cap,))] * times
            else:
                left_out.append(leaf)
        held = {line[1:4] for line in lines if not line[4]}
        uncounted = [(leaf.family, leaf.action,
                      '%s: %s' % (leaf.key or 'a%d' % leaf.action, leaf.reason))
                     for leaf in left_out if (leaf.key, leaf.p0, leaf.p1) not in held]
        for (source, key, atoms), group in points.items():
            for (level, at), value in point_lines(group, cap).items():
                analysis = Analysis()
                analysis.atoms = list(atoms) + [('GetCharac', source, '>=', at),
                                                (STATE_LEVEL, None, '==', level)]
                lines.append(('B', key, value, 0, guard_indexes(conditions, analysis)))
        present = {leaf.family for leaf in leaves}
        family = next((one for one in PRIMARY_ORDER if one in present), 'J')
        return {'family': family, 'lines': lines, 'shares': shares, 'conditions': conditions,
                'conversions': conversions, 'uncounted': uncounted, 'placed': tuple(placed),
                'losses': tuple(losses), 'first_turn': any(leaf.first_turn for leaf in leaves)}, leaves


def keep_the_lower_figure(entries):
    """Settle the lines the start of the fight takes away, `losses`, on a stat that conditions of
    the start of the fight read: which comes first is not known, so the loss is counted first
    where that can only give less, the stat being read by nothing but a least value asked."""
    asked, other = collections.defaultdict(set), set()
    for entry in entries:
        for condition in entry['conditions']:
            function, key, operator = condition[:3]
            if function == 'GetCharac':
                asked[key].add(operator)
            elif function != 'GetCharacLate':
                other.update(re.findall(r'\w+', repr(condition[1:])))
        other.update(conversion[0] for conversion in entry['conversions'])
    for entry in entries:
        entry['lowered'] = tuple(
            number for number in entry.pop('losses')
            if asked[entry['lines'][number][1]] == {'>='} and entry['lines'][number][1] not in other)
        entry['placed'] = tuple(sorted(entry['placed'] + entry['lowered']))


def guard_indexes(conditions, analysis):
    """Indexes into the state's condition list of the comparisons a leaf needs."""
    found = []
    for atom in analysis.atoms:
        if atom not in conditions:
            conditions.append(atom)
        found.append(conditions.index(atom))
    return tuple(found)


def find_client(client_dir, game_version=None):
    """The folder of the newest decoded client (or that of `game_version`)."""
    found = []
    for path in sorted(Path(client_dir).glob('*/client_code.json')):
        payload = json.loads(path.read_text(encoding='utf-8'))
        if game_version is None or payload.get('game_version') == game_version:
            found.append((path.parent, payload))
    if not found:
        raise GeneratorError('no decoded client with client_code.json under %s' % client_dir)
    return found[-1]


def find_raw(raw_dir, game_version):
    """The newest build's data folder whose version starts with `game_version`."""
    found = [path for path in Path(raw_dir).iterdir()
             if path.is_dir() and path.name.startswith(game_version + '.')
             and path.name[len(game_version) + 1:].isdigit()
             and (path / 'items.json').exists()]
    if not found:
        raise GeneratorError('no data folder for game version %s under %s'
                             % (game_version, raw_dir))
    return max(found, key=lambda path: int(path.name[len(game_version) + 1:]))


def load_inputs(client_dir, raw_dir):
    folder, code = find_client(client_dir)
    tables = json.loads((folder / 'tables.json').read_text(encoding='utf-8'))
    texts = json.loads((folder / 'texts.json').read_text(encoding='utf-8'))
    decoded = json.loads((folder / 'decoded.json').read_text(encoding='utf-8'))
    raw = find_raw(raw_dir, code['game_version'])
    spells = folder / ('%s.jar' % wakfu_client.SPELL_TABLE)
    items = json.loads((raw / 'items.json').read_text(encoding='utf-8'))
    positions = {record['definition']['id']: record['definition'].get('equipmentPositions') or []
                 for record in json.loads(
                     (raw / 'equipmentItemTypes.json').read_text(encoding='utf-8'))}
    return {'code': code, 'tables': tables, 'texts': texts, 'items': items,
            'positions': positions, 'breeds': {row['id'] for row in decoded['breeds']},
            'client_items': {int(ident) for ident in decoded['items']},
            'costs': wakfu_client.read_spell_costs(spells) if spells.exists() else [],
            'data_version': raw.name}


def item_state_lines(items, positions):
    """[(item, kind, state, level, title)]: sublimations (normal, relic, epic) and gear."""
    lines = []
    for record in items:
        definition = record['definition']
        item = definition['item']
        type_id = item['baseParameters']['itemTypeId']
        for effect in definition.get('equipEffects') or ():
            detail = effect['effect']['definition']
            if detail['actionId'] != APPLY_STATE:
                continue
            params = detail['params']
            if type_id == SUBLIMATION_TYPE:
                flags = item['sublimationParameters']
                kind = 'epic' if flags['isEpic'] else 'relic' if flags['isRelic'] else 'normal'
            elif positions.get(type_id):
                kind = 'gear'
            else:
                continue
            lines.append((item['id'], kind, int(params[0]), int(params[2]),
                          record['title'].get('en') or ''))
    return lines


def item_shares(items, positions, tables):
    """{item: ((stat key, percent), ...)}: the lines of the worn items that are a share of the
    level of the character who wears them."""
    found = {}
    for record in items:
        definition = record['definition']
        if not positions.get(definition['item']['baseParameters']['itemTypeId']):
            continue
        rows = []
        for one in definition.get('equipEffects') or ():
            effect = tables.effects.get(one['effect']['definition']['id'])
            if (effect is None or effect['action_id'] != RECOMPUTED or trigger_pairs(effect)
                    or (effect.get('criterion') or '').strip() not in ('', LIVE_GAME)):
                continue
            shares, waiting = tables.level_shares(effect) or ((), True)
            if not waiting:
                rows.extend((key, base) for key, base, per, armed in shares
                            if base and not per and not armed)
        if rows:
            found[definition['item']['id']] = tuple(rows)
    return found


def read_caps(items, state_of_item):
    """{state: {source: lowest cap read}} from the descriptions of the sublimation items,
    each state's items together."""
    caps = collections.defaultdict(dict)
    for record in items:
        item = record['definition']['item']
        state = state_of_item.get(item['id'])
        if state is None or item['baseParameters']['itemTypeId'] != SUBLIMATION_TYPE:
            continue
        for source, language, pattern in CAP_PATTERNS:
            found = pattern.search((record.get('description') or {}).get(language) or '')
            if found:
                caps[state][source] = min(int(found.group(1)),
                                          caps[state].get(source, int(found.group(1))))
    return caps


def activations(tables, state, level):
    """How many times the counter test of a state's tree passes at `level`, or None when the
    tree holds no such test."""
    for effect in tables.effects.values():
        found = ACTIVATION_TEST.search(effect.get('criterion') or '')
        if found and int(found.group(1)) == state:
            factor = int(found.group(3))
            return sum(1 for counter in range(level + 1) if level > factor * counter)
    return None


def changed_by_notes(data, tables, sublimations):
    """{state: (note, status, source)} for the sublimations the 1.92 and 1.93 notes change.

    A state is CONCORDANT only where the client's own tree gives the numbers of the notes."""
    by_title = collections.defaultdict(set)
    for item, (state, _level, _kind, _pattern) in sublimations.items():
        by_title[data['titles'][item]].add(state)
    changed = {}
    for title, note, source in NOTED_SUBLIMATIONS:
        states = set()
        for name, found in by_title.items():
            if name == title or re.fullmatch(re.escape(title) + r' [IVX]+', name):
                states |= found
        for state in sorted(states):
            status = NOT_READ
            if title in ('AP Return', 'AP Rupture'):
                read = {level: activations(tables, state, level) for level in NOTE_ACTIVATIONS}
                if read == NOTE_ACTIVATIONS:
                    status = CONCORDANT
            changed[state] = (note, status, source)
    return changed


def spell_casts(tables, breeds):
    """{class spell id: (casts per turn, casts per target, turns of cooldown)}, 0 for no limit.
    A class spell without an AP, MP or WP cost is a passive unless it holds a limit."""
    casts = {}
    for ident, spell in sorted(tables.spells.items()):
        if spell['breed'] not in breeds and spell['breed'] != GENERIC_BREED:
            continue
        limits = spell['casts_per_turn'], spell['casts_per_target'], spell['cooldown']
        if not (spell['ap'] or spell['mp'] or spell['wp']
                or spell['breed'] in breeds and any(limits)):
            continue
        if any(one < 0 or one != int(one) for one in limits):
            raise GeneratorError('spell %d has cast limits %r' % (ident, limits))
        casts[ident] = tuple(int(one) for one in limits)
    return casts


def spell_costs(records, characteristics):
    """{spell id: ((class resource, least, most),)}: what a cast takes of it, over the cases of
    the spell and the cost it has when none holds."""
    names = {number: name for name, number in characteristics.items()}
    costs = {}
    for record in records:
        found = []
        for number in sorted({one[0] for case in (record.base, *record.cases) for one in case}):
            name, taken = names.get(number), []
            for case in (record.base, *record.cases):
                value, per_level = next((one[1:] for one in case if one[0] == number), (0, 0))
                taken.append(value * COST_SIGNS.get(name, 0))
                if per_level or taken[-1] < 0 or value and not taken[-1]:
                    raise GeneratorError('spell %d takes %r of %s, which is not read'
                                         % (record.id, (value, per_level), name or number))
            found.append((name.lower(), min(taken), max(taken)))
        costs[record.id] = tuple(found)
    return costs


def _leaves_below(tables, roots, path=()):
    """(effect, criteria and triggers of the groups above it and its own) of every leaf."""
    for root in roots:
        effect = tables.effects.get(root)
        if effect is None:
            continue
        above = path + ((' '.join((effect.get('criterion') or '').split()),
                         tuple(number for _letter, number in trigger_pairs(effect))),)
        members = tables.groups.get(root, ())
        if members:
            yield from _leaves_below(tables, members, above)
        else:
            yield effect, above


def _only(found, what):
    if len(set(found)) != 1:
        raise GeneratorError('%s: %r where one value was expected' % (what, sorted(set(found))))
    return found[0]


def _runes(tables, state):
    """{rune state: element} of the class state that makes a rune of the element of a cast."""
    runes = {}
    for effect, above in _leaves_below(tables, tables.states[state]['effect_ids']):
        if effect['action_id'] != APPLY_STATE:
            continue
        rune = int(effect['params'][0])
        text = ' '.join(criterion for criterion, _triggers in above)
        found = re.search(r'IsActivatedByElement\((\d)\) and not HasState\((\d+)\)', text)
        if found and int(found[2]) == rune:
            runes[rune] = ELEMENT_OF_CODE[int(found[1])]
    if sorted(runes.values()) != sorted(ELEMENT_OF_CODE.values()):
        raise GeneratorError('state %d makes the runes %r' % (state, runes))
    return runes


def _given_back(tables, spell, runes):
    """((element of the rune held, or how many are held, what the cast gives back),) of the
    runes a spell takes."""
    levels = '(%s)' % '+'.join('GetStateLevel(%d)' % rune for rune in sorted(runes))
    given = collections.defaultdict(list)
    for effect, above in _leaves_below(tables, tables.spells[spell]['effect_ids']):
        if effect['action_id'] != GAIN_BREEZE or any(triggers for _text, triggers in above):
            continue
        asked = []
        for text, _triggers in above:
            held = re.match(r'HasState\((\d+)(?:, "caster")?\)$', text)
            counted = re.search(re.escape(levels) + r' == (-?\d+)$', text)
            if held:
                asked.append(runes[int(held[1])])
            elif counted:
                asked.append((int(counted[1]) + len(runes)) // 2)
        given[_only(asked, 'runes asked by spell %d' % spell)].append(number(effect['params'][0]))
    return tuple((asked, _only(found, 'gain of spell %d' % spell))
                 for asked, found in sorted(given.items(), key=str))


def _acts_in(tables, spell):
    """The element of a spell's own damage and heal, light before any other, None without."""
    found = {ELEMENT_ACTIONS[effect['action_id']] for effect, _above in _leaves_below(
        tables, tables.spells[spell]['effect_ids']) if effect['action_id'] in ELEMENT_ACTIONS}
    if 'light' in found:
        return 'light'
    own = ELEMENT_OF_CODE.get(tables.spells[spell]['element'])
    if found and own not in found:
        raise GeneratorError('spell %d of %s acts in %r' % (spell, own, sorted(found)))
    return own if found else None


def class_gauges(tables, characteristics):
    """{class resource: what fills it}, read from the state its class always holds."""
    gauges = {}
    for resource, (breed, state) in GAUGE_STATES.items():
        ident = characteristics[resource.upper()]
        leaves = list(_leaves_below(tables, tables.states[state]['effect_ids']))
        runes, gain, shares, filled = {}, 0, [], None
        for effect, above in leaves:
            events = {event for _text, triggers in above for event in triggers}
            params = effect['params']
            if resource == 'sp':
                if (effect['action_id'] == GAIN_CHARACTERISTIC
                        and params[CHARACTERISTIC_PARAM] == ident
                        and START_OF_COMBAT[1] in events):
                    shares.append(number(params[1]))
            elif effect['action_id'] == GAIN_BREEZE and WP_GAINED in events:
                shares.append(number(params[1]))
        per_wp = _only(shares, '%s for one WP' % resource)
        if resource != 'sp':
            filled = _only([number(effect['params'][0]) for effect, above in leaves
                            if effect['action_id'] == GAIN_BREEZE and ROUND_START[1] in {
                                event for _text, triggers in above for event in triggers}],
                           'start of %s' % resource)
            runes = _runes(tables, state)
            gain = _only([number(effect['params'][0]) for rune in runes
                          for effect, above in _leaves_below(
                              tables, tables.states[rune]['effect_ids'])
                          if effect['action_id'] == GAIN_BREEZE], 'gain of a rune')
        own = [spell_id for spell_id, spell in sorted(tables.spells.items())
               if spell['breed'] == breed and spell['kind'] == 0]
        gauges[resource] = {
            'breed': breed, 'per_wp': per_wp, 'takes_wp': resource == 'sp', 'most': filled,
            'rune': gain,
            'spells': {spell: (_acts_in(tables, spell) if runes else None,
                               _given_back(tables, spell, runes) if runes else ())
                       for spell in own}}
    return gauges


def build(inputs):
    """The whole block as a dict of constants."""
    tables = Tables(inputs['tables'], inputs['texts'], inputs['code'])
    code = inputs['code']
    lines = item_state_lines(inputs['items'], inputs['positions'])
    titles = {item: title for item, _kind, _state, _level, title in lines}
    kind_of_state = {}
    for _item, kind, state, _level, _title in lines:
        if kind_of_state.setdefault(state, kind) != kind:
            raise GeneratorError('state %d is on items of two kinds' % state)
    state_of_item = {item: state for item, kind, state, _level, _title in lines
                     if kind != 'gear'}
    caps = read_caps(inputs['items'], state_of_item)
    items_of_state = collections.defaultdict(list)
    for item, _kind, state, _level, _title in lines:
        items_of_state[state].append(item)

    states = {}
    leaves_of = {}
    for state in sorted(kind_of_state):
        record = tables.states.get(state)
        roots = record['effect_ids'] if record else []
        kind = kind_of_state[state]
        read = dict(caps.get(state, {}))
        if record and record['max_level']:
            read['table'] = record['max_level']
        entry, leaves = tables.entry(
            roots, {state}, min(read.values()) if kind == 'normal' and read else None)
        if kind == 'normal' and not read:
            raise GeneratorError('normal sublimation state %d has no stack cap' % state)
        if any(len(conversion) > 6 for conversion in entry['conversions']):
            raise GeneratorError('state %d has a capped conversion, but the cap is a share of '
                                 'the character level and a state is read at its own' % state)
        name = tables.state_names.get(str(state)) or titles[items_of_state[state][0]]
        states[state] = dict(
            name=name, family=entry['family'], kind=kind,
            cap=min(read.values()) if kind == 'normal' else None,
            caps=read if kind == 'normal' else {}, lines=entry['lines'],
            shares=entry['shares'],
            conditions=entry['conditions'], conversions=entry['conversions'],
            uncounted=entry['uncounted'], placed=entry['placed'], losses=entry['losses'],
            first_turn=entry['first_turn'])
        leaves_of[('state', state)] = leaves

    sublimations, gear = {}, collections.defaultdict(list)
    for item, kind, state, level, title in lines:
        if kind == 'gear':
            gear[item].append((state, level))
        else:
            definition = next_definition(inputs, item)
            pattern = tuple(int(colour) for colour in
                            definition['sublimationParameters']['slotColorPattern'])
            sublimations[item] = (state, level, kind, pattern)
    data = dict(titles=titles)
    notes = changed_by_notes(data, tables, sublimations)

    passive_kinds = {value for name, value in code['spell_kinds'].items() if name != 'ACTIVE'}
    passives = {}
    for spell, record in sorted(tables.spells.items()):
        if record['kind'] not in passive_kinds or (
                record['breed'] not in inputs['breeds'] and record['breed'] != GENERIC_BREED):
            continue
        entry, leaves = tables.entry(record['effect_ids'], set(), own=spell)
        passives[spell] = dict(
            name=tables.spell_names.get(str(spell)) or '', breed=record['breed'],
            unlock=record['unlock_level'], family=entry['family'], lines=entry['lines'],
            shares=entry['shares'], conditions=entry['conditions'], conversions=entry['conversions'],
            uncounted=entry['uncounted'], placed=entry['placed'], losses=entry['losses'],
            first_turn=entry['first_turn'])
        leaves_of[('passive', spell)] = leaves
    keep_the_lower_figure(list(states.values()) + list(passives.values()))

    arbitrations = collections.defaultdict(collections.Counter)
    for leaves in leaves_of.values():
        for leaf in leaves:
            for group, actions in (('heal', HEAL_ACTIONS), ('armor', ARMOR_ACTIONS),
                                   ('damage', DAMAGE_ACTIONS),
                                   ('untagged', tuple(wakfu_aptitudes.REVIEWED_UNTAGGED))):
                if leaf.action in actions:
                    arbitrations[group][leaf.action] += 1
    counts = family_counts(states, passives)
    return {
        'GAME_VERSION': code['game_version'], 'CLIENT_VERSION': code['client_version'],
        'DATA_VERSION': inputs['data_version'],
        'RARITY_RELIC': code['rarities']['RELIC'], 'RARITY_EPIC': code['rarities']['RELIC2'],
        'PASSIVE_KIND_ACTIVE': code['spell_kinds']['ACTIVE'], 'GENERIC_BREED': GENERIC_BREED,
        'PASSIVE_SLOT_LEVELS': tuple(code['passive_slot_levels']),
        'ACTIVE_SLOT_LEVELS': tuple(code['active_slot_levels']),
        'STATES': {state: {key: value for key, value in entry.items() if key != 'kind'}
                   for state, entry in states.items()},
        'SUBLIMATIONS': sublimations,
        'UNRECORDED_SCROLLS': tuple(sorted(set(sublimations) - inputs['client_items'])),
        'GEAR_STATES': {item: tuple(pairs) for item, pairs in sorted(gear.items())},
        'ITEM_SHARES': item_shares(inputs['items'], inputs['positions'], tables),
        'PASSIVES': passives, 'SPELL_CASTS': spell_casts(tables, inputs['breeds']),
        'SPELL_COSTS': spell_costs(
            [record for record in inputs.get('costs', ())
             if tables.spells.get(record.id, {}).get('breed') in inputs['breeds']],
            code['characteristics']),
        'GAUGES': class_gauges(tables, code['characteristics']),
        'CHANGED_BY_NOTES': notes, 'COUNTS': counts,
        'ARBITRATIONS': {group: dict(sorted(found.items()))
                         for group, found in sorted(arbitrations.items())},
    }, tables, states, leaves_of


def next_definition(inputs, item):
    index = inputs.get('_index')
    if index is None:
        index = inputs['_index'] = {
            record['definition']['item']['id']: record['definition']['item']
            for record in inputs['items']}
    return index[item]


def family_counts(states, passives):
    """{kind: {'states': n, family: n, 'with_counted_leaf': n}} as the --counts table."""
    counts = {kind: collections.Counter() for kind in KINDS}
    for entry in list(states.values()) + list(passives.values()):
        kind = entry.get('kind', 'passives')
        counts[kind]['states'] += 1
        counts[kind][entry['family']] += 1
        if entry['lines'] or entry['shares'] or entry['conversions']:
            counts[kind]['with_counted_leaf'] += 1
    return {kind: {name: found[name] for name in
                   ('states',) + tuple(FAMILIES) + ('with_counted_leaf',)}
            for kind, found in counts.items()}


HEADER = '''# Generated by itemscraper/generate_wakfu_special_items.py
# from client {client} and data {data}; edit the generator, never this file.
#
# STATES {{state: {{'name', 'family', 'cap', 'caps', 'lines', 'shares', 'conditions',
#   'conversions', 'uncounted', 'placed', 'lowered', 'first_turn'}}}}. A line is (family, key, p0, p1,
#   guards) and a conversion (source key, target key, p0, p1, sign, guards[, cap]); the value
#   at state level L is p0 + p1 * L (a conversion's, the share of the source). A share has a line's shape and
#   reads p0 + p1 * L as a percent of the character's level. A conversion may end with a cap,
#   the most it moves as a share of the character's level. guards index the state's own
#   'conditions', each (function, key, operator, value); GetCharacLate reads the totals once
#   the start of the fight has been applied, StateLevel the level the state is counted at,
#   GetCharacSum a sum of stats, each with its count ('character level' is one of them), and
#   'any' holds alternatives, one of which must hold whole. placed: the indexes of
#   the lines with no trigger, on as soon as the state is, before the start of the fight sets
#   off the others. lowered: those of placed that the start of the fight takes away, counted first
#   because the order is not known and that gives the lower figure. first_turn: a value counted is the one of the first turn, another turn has
#   another.
# SUBLIMATIONS {{item: (state, level, kind, slot colour pattern)}}.
# UNRECORDED_SCROLLS: the items of SUBLIMATIONS the client has no record of.
# GEAR_STATES {{item: ((state, level), ...)}}.
# ITEM_SHARES {{item: ((stat key, percent of its wearer's level), ...)}}.
# PASSIVES {{spell: {{'name', 'breed', 'unlock', 'family', 'lines', 'shares', 'conditions',
#   'conversions', 'uncounted', 'placed', 'lowered', 'first_turn'}}}}; the breed of a passive any class can
#   take is GENERIC_BREED.
# SPELL_COSTS {{spell: ((class resource, least, most of it a cast takes),)}}.
# GAUGES {{class resource: {{'breed', 'per_wp': what one WP is worth in it, 'takes_wp': whether the
#   WP turned into it are gone, 'most': the most the start of the fight fills or None, 'rune':
#   what making a rune gives back, 'spells': {{spell: (element it deals or heals in, ((element
#   of the rune it takes or how many it takes, what that gives back),))}}}}}}.
# CHANGED_BY_NOTES {{state: (note, status, source)}}; COUNTS {{kind: {{family: n}}}}.
'''

BLOCK_NAMES = ('GAME_VERSION', 'CLIENT_VERSION', 'DATA_VERSION', 'RARITY_RELIC', 'RARITY_EPIC',
               'PASSIVE_KIND_ACTIVE', 'GENERIC_BREED', 'PASSIVE_SLOT_LEVELS',
               'ACTIVE_SLOT_LEVELS', 'STATES', 'SUBLIMATIONS', 'UNRECORDED_SCROLLS',
               'GEAR_STATES', 'ITEM_SHARES', 'PASSIVES',
               'SPELL_CASTS', 'SPELL_COSTS', 'GAUGES', 'CHANGED_BY_NOTES', 'COUNTS', 'ARBITRATIONS')


def render(constants):
    """The text of the block."""
    out = [HEADER.format(client=constants['CLIENT_VERSION'], data=constants['DATA_VERSION'])]
    for name in BLOCK_NAMES:
        text = pprint.pformat(constants[name], width=98, sort_dicts=False)
        out.append('\n%s = %s\n' % (name, text))
    return ''.join(out).encode('ascii', 'backslashreplace').decode('ascii')


def write_block(constants, path):
    """Write the block beside its place and swap it in, so a failure keeps the old one."""
    text = render(constants)
    compile(text, str(path), 'exec')
    temp = Path(str(path) + '.tmp.%d' % os.getpid())
    try:
        with io.open(temp, 'w', encoding='ascii', newline='\r\n') as handle:
            handle.write(text)
        os.replace(str(temp), str(path))
    finally:
        if temp.exists():
            temp.unlink()


def counts_report(constants, tables, states, inputs):
    """The lines --counts prints."""
    lines = ['%-9s %6s %s  with a counted leaf' % (
        'kind', 'states', ' '.join('%4s' % family for family in FAMILIES))]
    for kind in KINDS:
        row = constants['COUNTS'][kind]
        lines.append('%-9s %6d %s  %d' % (
            kind, row['states'], ' '.join('%4d' % row[family] for family in FAMILIES),
            row['with_counted_leaf']))
    gear = {state for state, entry in states.items() if entry['kind'] == 'gear'}
    sublimation = {state for state, entry in states.items() if entry['kind'] != 'gear'}
    lines.append('gear states sharing a state with a sublimation: %d'
                 % len(gear & sublimation))
    return lines


def audit_report(constants, tables, states, leaves_of):
    """The lines --audit prints: cap conflicts, epic B and C, or criteria, stats keys."""
    out = []
    for state, entry in sorted(states.items()):
        if entry['kind'] == 'normal' and len(set(entry['caps'].values())) > 1:
            out.append('cap conflict %d %s: %s -> %d' % (
                state, entry['name'], entry['caps'], entry['cap']))
    for family in 'BC':
        found = [state for state, entry in sorted(states.items())
                 if entry['kind'] == 'epic' and entry['family'] == family]
        out.append('epic %s: %s' % (family, ' '.join(map(str, found))))
        leaves = [state for state, entry in sorted(states.items())
                  if entry['kind'] == 'epic' and entry['family'] != family
                  and any(leaf.family == family for leaf in leaves_of[('state', state)])]
        out.append('epic %s leaves under another primary family: %s' % (
            family, ' '.join(map(str, leaves))))
    wanted = turned = 0
    for leaves in leaves_of.values():
        for leaf in leaves:
            found = analyse(leaf.criteria)
            if leaf.key and found.has_or:
                wanted += 1
                if set(leaf.triggers) <= {START_OF_COMBAT} and found.names <= BUILD_CALLS:
                    turned += 1
    out.append('keyed leaves with an or criterion: %d, of which %d would be A to C '
               'without the or rule' % (wanted, turned))
    stats = {name.lower() for name in WAKFU_STATS}
    for kind in KINDS:
        entries = (constants['PASSIVES'].values() if kind == 'passives'
                   else [entry for entry in states.values() if entry['kind'] == kind])
        found = 0
        for entry in entries:
            keys = {line[1] for line in entry['lines']} | {
                conv[1] for conv in entry['conversions']} | {
                conv[0] for conv in entry['conversions']}
            if keys & stats:
                found += 1
        out.append('%-9s states with a counted leaf on a stats table key: %d' % (kind, found))
    return out


def tree_lines(tables, effect_id, indent, path=()):
    effect = tables.effects.get(effect_id)
    if effect is None or effect_id in path:
        return []
    key, sign = tables.naming.leaf_key(effect) \
        if effect['action_id'] not in STRUCTURE_ACTIONS + (CONVERSION,) else (None, '')
    named = key if isinstance(sign, int) else None
    triggers = ' '.join('%s%d' % pair for pair in trigger_pairs(effect))
    text = ' '.join((effect.get('criterion') or '').split())
    label = '%s%d a%d %s %s%s%s' % (
        ' ' * indent, effect_id, effect['action_id'], named or '',
        [number(value) for value in effect['params'][:2]],
        (' trig[%s]' % triggers) if triggers else '', (' if %s' % text) if text else '')
    lines = [label]
    if effect['action_id'] == APPLY_STATE and effect['params']:
        inner = int(effect['params'][0])
        lines[0] += ' -> state %d' % inner
        for root in tables.states.get(inner, {}).get('effect_ids', ()):
            lines.extend(tree_lines(tables, root, indent + 2, path + (effect_id,)))
    for member in tables.groups.get(effect_id, ()):
        lines.extend(tree_lines(tables, member, indent + 2, path + (effect_id,)))
    return lines


def show(constants, tables, ident, passive):
    """The lines --show prints for one state or passive."""
    table = constants['PASSIVES'] if passive else constants['STATES']
    if ident not in table:
        raise GeneratorError('%d is not a %s of the block' % (ident, 'passive' if passive
                                                              else 'state'))
    entry = table[ident]
    out = ['%s %d %s: family %s' % ('passive' if passive else 'state', ident, entry['name'],
                                    entry['family'])]
    if passive:
        out.append('breed %d unlock %d' % (entry['breed'], entry['unlock']))
    else:
        out.append('cap %s from %s' % (entry['cap'], entry['caps']))
        text = tables.state_texts.get(str(ident))
        if text:
            out.append('text: %s' % ' '.join(text.split())[:200])
    roots = (tables.spells[ident]['effect_ids'] if passive
             else tables.states.get(ident, {}).get('effect_ids', ()))
    out.append('tree:')
    for root in roots:
        out.extend(tree_lines(tables, root, 2))
    out.append('lines: %s' % (entry['lines'],))
    out.append('conditions: %s' % (entry['conditions'],))
    out.append('conversions: %s' % (entry['conversions'],))
    out.append('uncounted: %s' % (entry['uncounted'],))
    if not passive:
        for item, (state, level, kind, pattern) in constants['SUBLIMATIONS'].items():
            if state == ident:
                out.append('sublimation item %d level %d %s %s' % (item, level, kind, pattern))
        for item, pairs in constants['GEAR_STATES'].items():
            for state, level in pairs:
                if state == ident:
                    out.append('gear item %d level %d' % (item, level))
        if ident in constants['CHANGED_BY_NOTES']:
            out.append('changed by notes: %s' % (constants['CHANGED_BY_NOTES'][ident],))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--client', default=str(CLIENT_DIR))
    parser.add_argument('--raw', default=str(RAW_DIR))
    parser.add_argument('--out', default=str(BLOCK))
    parser.add_argument('--show', type=int, metavar='ID',
                        help='print the tree, family, cap and text of a state')
    parser.add_argument('--passive', action='store_true', help='--show reads a passive spell')
    parser.add_argument('--audit', action='store_true', help='print the review lists')
    parser.add_argument('--counts', action='store_true', help='print the family table')
    args = parser.parse_args(argv)
    try:
        inputs = load_inputs(args.client, args.raw)
        constants, tables, states, _leaves = build(inputs)
        if args.show is not None:
            print('\n'.join(show(constants, tables, args.show, args.passive)))
            return 0
        if args.audit:
            print(chr(10).join(audit_report(constants, tables, states, _leaves)))
            return 0
        if args.counts:
            print('\n'.join(counts_report(constants, tables, states, inputs)))
            return 0
        write_block(constants, Path(args.out))
    except (GeneratorError, OSError, ValueError, KeyError) as error:
        print('the special items block could not be written: %s' % error)
        return 1
    print('wrote %s' % args.out)
    for kind in KINDS:
        row = constants['COUNTS'][kind]
        print('   %-9s %4d' % (kind, row['states']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
