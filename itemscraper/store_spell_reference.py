#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Store a version's class spells in chardata/spell_reference/<version>.json.

    python itemscraper/store_spell_reference.py --game-version dofus3
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

CURRENT_DIRECTORY = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CURRENT_DIRECTORY)
for path in (PROJECT_ROOT, CURRENT_DIRECTORY,
             os.path.join(PROJECT_ROOT, 'fashionistapulp')):
    if path not in sys.path:
        sys.path.append(path)

import fashionista_version  # noqa: E402
from default_damage_spells import DEFAULT_DAMAGE_SPELL_SPECS  # noqa: E402
from fashionistapulp.game_versions import dofus_versions  # noqa: E402
from untranslated_tag import clean_description  # noqa: E402

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
OUTPUT_DIR = os.path.join(PROJECT_ROOT, 'fashionsite', 'chardata',
                          'spell_reference')

# Shared spells the game triggers itself: the item card says what they cost
NEVER_CAST_BY_THE_PLAYER = frozenset(
    spec.ankama_id for spec in DEFAULT_DAMAGE_SPELL_SPECS
    if spec.item_effect is not None and not spec.item_effect.cast_by_the_player)
CAST_NUMBERS = ('ap', 'range', 'per_turn', 'per_target', 'cooldown',
                'initial_cooldown', 'crit')
# Bit of a spell level's flags the Dofus 2 tables call rangeCanBeBoosted
RANGE_CAN_BE_BOOSTED = 64


def _shared_block(entries):
    """The default block, without a cast line for spells the player never casts."""
    out = []
    for entry in entries:
        if entry.get('id') in NEVER_CAST_BY_THE_PLAYER:
            entry = {key: value for key, value in entry.items()
                     if key not in CAST_NUMBERS}
        out.append(entry)
    return out

# Dofus 2 and Retro class ids
CLASS_ID_TO_NAME = {
    1: 'Feca', 2: 'Osamodas', 3: 'Enutrof', 4: 'Sram', 5: 'Xelor',
    6: 'Ecaflip', 7: 'Eniripsa', 8: 'Iop', 9: 'Cra', 10: 'Sadida',
    11: 'Sacrier', 12: 'Pandawa', 13: 'Rogue', 14: 'Masqueraider',
    15: 'Foggernaut', 16: 'Eliotrope', 17: 'Huppermage', 18: 'Ouginak',
    # breeds.json skips 19
    20: 'Forgelance',
}


# Client markup: {{spell,id,rank::label}} (one brace on Dofus 2), <sprite name="terre"> and Unity rich text
_SPELL_REFERENCE = re.compile(r'\{\{?\s*spell\s*,[^:}]*::(.*?)\}\}?', re.S)
_SPRITE = re.compile(r'<sprite[^>]*>')
_RICH_TEXT = re.compile(r'</?(?:b|i|u|strong|em|color|size|font|br)\b[^>]*>', re.I)
_SPACES = re.compile(r'[ \t]{2,}')


def clean_text(text):
    if not text:
        return ''
    cleaned = clean_description(text)
    cleaned = _SPELL_REFERENCE.sub(lambda match: match.group(1), cleaned)
    cleaned = _SPRITE.sub('', cleaned)
    cleaned = _RICH_TEXT.sub('', cleaned)
    cleaned = _SPACES.sub(' ', cleaned)
    return '\n'.join(line.strip() for line in cleaned.split('\n')).strip()


def _clean_map(values):
    return {lang: clean_text(text) for lang, text in (values or {}).items()}


def _rank_values(levels, key, transform=None):
    """One value per rank, or None if never set."""
    out = []
    for level in levels:
        value = level.get(key)
        out.append(transform(value) if transform else value)
    return out if any(value not in (None, 0) for value in out) else None


def _drop_empty(spell):
    for key in ('name', 'description', 'kind'):
        if key in spell:
            spell[key] = _clean_map(spell[key])
    return {key: value for key, value in spell.items() if value not in (None, {})}


# Push effects: 1103 deals no damage, the others do
PUSH_EFFECT_IDS = {5: True, 1021: True, 4002: True, 1103: False}


def _state_requirement(target_mask):
    """'*E5282' needs state 5282, '*e5282' needs it absent."""
    for token in (target_mask or '').split(','):
        token = token.strip()
        if len(token) < 3 or not token.startswith('*'):
            continue
        flag, digits = token[1], token[2:]
        if flag not in 'Ee' or not digits.isdigit():
            continue
        return {'state': int(digits), 'present': flag == 'E'}
    return None


# Effect 417 removes pushback resistance from the target
PUSHBACK_RESIST_REMOVED = 417


def _target_pushback_resist_per_rank(levels):
    """Pushback resistance the target loses, per rank, or None."""
    out = []
    for level in levels:
        worst = 0
        for effect in level.get('effects') or []:
            if effect.get('effect_id') != PUSHBACK_RESIST_REMOVED:
                continue
            worst = max(worst, (effect.get('dice') or {}).get('min') or 0)
        out.append(worst or None)
    return out if any(out) else None


def _needs_target_state(target_mask):
    """True when the mask asks the target to be in a state ('E807')."""
    for token in (target_mask or '').split(','):
        token = token.strip()
        if len(token) > 1 and token[0] == 'E' and token[1:].isdigit():
            return True
    return False


# Pandawa, Drunk and Sober: one of the two is always on
ONE_OR_THE_OTHER = frozenset((498, 3531))


def _needs_a_portal(target_mask):
    return 'R' in [token.strip() for token in (target_mask or '').split(',')]


def _asks_a_caster_state(target_mask):
    return any(token.startswith('*') and not token.startswith('*e') for token in _mask_tokens(target_mask))


def _push_per_rank(levels):
    """[{'cells': n, 'damaging': bool, 'needs': {...}, 'otherwise': n}] per rank, or None; otherwise is the cells pushed for certain without the state 'needs' names."""
    out = []
    for level in levels:
        candidates = []
        otherwise = {}
        for effect in level.get('effects') or []:
            damaging = PUSH_EFFECT_IDS.get(effect.get('effect_id'))
            if damaging is None:
                continue
            cells = (effect.get('dice') or {}).get('min') or 0
            if not cells:
                continue
            candidate = {'cells': cells, 'damaging': bool(damaging)}
            needs = _state_requirement(effect.get('target_mask'))
            if needs:
                candidate['needs'] = needs
            gated = _needs_target_state(effect.get('target_mask')) or _needs_a_portal(effect.get('target_mask'))
            candidates.append((gated, candidate))
            if damaging and needs and not gated and not effect.get('random'):
                if not _asks_a_caster_state(effect.get('target_mask')):
                    otherwise[None] = max(cells, otherwise.get(None, 0))
                elif needs['present'] and needs['state'] in ONE_OR_THE_OTHER:
                    other, = ONE_OR_THE_OTHER - {needs['state']}
                    otherwise[other] = max(cells, otherwise.get(other, 0))
        # A push that needs a portal or the target in a state loses to one that does not
        plain = [item for item in candidates if not item[0]]
        best = None
        for _gated, candidate in plain or candidates:
            if best is None:
                best = candidate
            elif candidate['damaging'] and not best['damaging']:
                best = candidate
            elif candidate['damaging'] == best['damaging'] \
                    and candidate['cells'] > best['cells']:
                best = candidate
        alike = {found['needs']['state'] for _gated, found in candidates
                 if found.get('needs', {}).get('present') and dict(found, needs=None) == dict(best, needs=None)}
        if ONE_OR_THE_OTHER <= alike:
            best = {key: value for key, value in best.items() if key != 'needs'}
        if (best or {}).get('needs') and best['damaging']:
            without = otherwise.get(best['needs']['state'] if best['needs']['present'] else None,
                                    otherwise.get(None))
            if without:
                best = dict(best, otherwise=without)
        out.append(best)
    return out if any(out) else None


# Pushes that never move the enemy the cast hits, with the French words saying so
PUSHES_OFF_THE_TARGET_FROM_THE_CARD = {
    14589: "sur un allié : repousse la cible",   # Eliotrope, Odyssey
    25860: "repousse les entités au contact de la cible",   # Eniripsa, Turbulent Word
    13873: "sur un allié : repousse les cibles",   # Foggernaut, Sonar
    13710: "si la case est ou devient libre",   # Huppermage, Manifestation
}
DOFUS2_PUSHES_OFF_THE_TARGET_FROM_THE_CARD = {
    25860: "à la fin du tour de la cible, repousse les entités à son contact",   # Eniripsa, Turbulent Word
    13873: "sur un allié : repousse les cibles",   # Foggernaut, Sonar
    13710: "si la case est ou devient libre",   # Huppermage, Manifestation
}


def _pushes_its_target(spell_id, card, listed):
    quote = (listed or {}).get(spell_id)
    if quote is not None and quote not in (card or '').lower():
        raise ValueError('spell %s no longer says %r' % (spell_id, quote))
    return quote is None


ADD_STATE, REMOVE_STATE = 950, 951
# Effects 1160 and 2960 cast a spell: dice min is its id, dice max its grade
CASTS_A_SPELL = (1160, 2960)
CHILD_SPELL_DEPTH = 3
# A state applied for -1 turns stays for the fight
FOR_THE_FIGHT = -1


def _mask_tokens(target_mask):
    return [token.strip() for token in (target_mask or '').split(',') if token.strip()]


def _target_states_in(target_mask, flag):
    """States the mask wants the target in ('E') or out of ('e')."""
    return frozenset(int(token[1:]) for token in _mask_tokens(target_mask)
                     if len(token) > 1 and token[0] == flag and token[1:].isdigit())


def _on_cast_at_an_enemy(effect):
    return ('A' in _mask_tokens(effect.get('target_mask'))
            and (effect.get('triggers') or 'I') == 'I' and not effect.get('delay'))


def _push_by_target_state_per_rank(levels):
    """[{'state': id, 'with': cells, 'without': cells}] per rank, or None."""
    out = []
    for level in levels:
        found = []
        for effect in level.get('effects') or []:
            mask = effect.get('target_mask')
            if (not PUSH_EFFECT_IDS.get(effect.get('effect_id'))
                    or not _on_cast_at_an_enemy(effect) or _state_requirement(mask)):
                continue
            cells = (effect.get('dice') or {}).get('min') or 0
            if cells:
                found.append((_target_states_in(mask, 'E'), _target_states_in(mask, 'e'), cells))
        states = frozenset().union(*[needs for needs, _lacks, _cells in found])
        if len(states) > 1:
            raise ValueError('a push needs two target states: %s' % sorted(states))
        if not states:
            out.append(None)
            continue
        state = next(iter(states))
        held = max([cells for needs, lacks, cells in found
                    if needs == states or (not needs and state not in lacks)] or [0])
        bare = max([cells for needs, _lacks, cells in found if not needs] or [0])
        if held < bare:
            raise ValueError('a push moves less on state %s than without it' % state)
        out.append({'state': state, 'with': held, 'without': bare})
    return out if any(out) else None


# "Base damage of the #1 spell +#3", the spell id in dice min
RAISES_ITS_BASE_DAMAGE = 293

# The card says the spell grows per enemy in a state; the turn reads its Stack 1 on such a target
GROWS_ON_A_TARGET_STATE_FROM_THE_CARD = {
    13569: "augmente les dommages du sort pour chaque ennemi infecté",   # Sadida, Inoculation
    13253: "les dommages du sort sont augmentés pour chaque entité téléfrag dans la zone",   # Xelor, Dark Ray
}

# Mask token of the fighters a teleport made swap places; the turn has no board to tell
SWAPPED_BY_A_TELEPORT = 'T'


def _damage_by_target_state_per_rank(spell_id, levels, levels_of, card='', listed=None):
    """[{'state': id}] per rank when a child cast on each enemy in that state raises the spell's
    base damage before its hit, for the spells listed with their card sentence, or None."""
    quote = (listed or {}).get(spell_id)
    if quote is None:
        return None
    if quote not in (card or '').lower():
        raise ValueError('spell %s no longer says %r' % (spell_id, quote))
    out = []
    for level in levels:
        found = set()
        for effect in level.get('effects') or []:
            states = _target_states_in(effect.get('target_mask'), 'E')
            if (effect.get('effect_id') not in CASTS_A_SPELL or not _on_cast_at_an_enemy(effect)
                    or len(states) != 1):
                continue
            dice = effect.get('dice') or {}
            child = [graded for graded in levels_of(dice.get('min')) or []
                     if graded.get('grade') == dice.get('max')]
            if any(row.get('effect_id') == RAISES_ITS_BASE_DAMAGE
                   and (row.get('dice') or {}).get('min') == spell_id
                   and 'C' in _mask_tokens(row.get('target_mask'))
                   for row in (child[0].get('effects') if child else None) or []):
                found |= states
        if len(found) > 1:
            raise ValueError('spell %s grows on two target states: %s' % (spell_id, sorted(found)))
        out.append({'state': next(iter(found))} if found else None)
    if not any(out):
        raise ValueError('spell %s: no child cast on an enemy in a state raises its base damage'
                         % spell_id)
    return out


def _target_state_moves(effects, gates, levels_of, needed=frozenset(), depth=0):
    """(given, taken, lasting) gate states of these effects and of the spells they cast."""
    given, taken, lasting = set(), set(), set()
    for effect in effects:
        if (not _on_cast_at_an_enemy(effect)
                or SWAPPED_BY_A_TELEPORT in _mask_tokens(effect.get('target_mask'))):
            continue
        needs = needed | _target_states_in(effect.get('target_mask'), 'E')
        effect_id, value = effect.get('effect_id'), effect.get('value')
        if effect_id in (ADD_STATE, REMOVE_STATE) and value in gates:
            # Rows that need another target state are skipped, and so is a state given only where it stands
            if needs <= {value} and not (effect_id == ADD_STATE and value in needs):
                (given if effect_id == ADD_STATE else taken).add(value)
                if effect_id == ADD_STATE and effect.get('duration') == FOR_THE_FIGHT:
                    lasting.add(value)
        elif effect_id in CASTS_A_SPELL and depth < CHILD_SPELL_DEPTH:
            dice = effect.get('dice') or {}
            child = levels_of(dice.get('min')) or []
            graded = [level for level in child if level.get('grade') == dice.get('max')]
            level = graded[0] if graded else (child[0] if child else {})
            more = _target_state_moves(level.get('effects') or [], gates, levels_of,
                                       needs, depth + 1)
            given |= more[0]
            taken |= more[1]
            lasting |= more[2]
    return given, taken, lasting


def _add_target_states(out, levels_of, state_names=None, grows=None):
    """Target-state pushes, and the casts that move those states, on every class entry."""
    entries = [entry for class_name, block in out.items() if class_name != 'default'
               for entry in block]
    gates = set()
    for entry in entries:
        ranks = _push_by_target_state_per_rank(levels_of(entry['id']) or [])
        if ranks:
            entry['push_by_target_state'] = ranks
            gates |= {rank['state'] for rank in ranks if rank}
        ranks = _damage_by_target_state_per_rank(entry['id'], levels_of(entry['id']) or [],
                                                 levels_of,
                                                 (entry.get('description') or {}).get('fr'), grows)
        if ranks:
            entry['damage_by_target_state'] = ranks
            gates |= {rank['state'] for rank in ranks if rank}
    if not gates:
        return
    for entry in entries:
        moved = []
        gated = entry.get('push_by_target_state') or []
        for index, level in enumerate(levels_of(entry['id']) or []):
            given, taken, lasting = _target_state_moves(level.get('effects') or [], gates, levels_of)
            gate = gated[index] if index < len(gated) else None
            if gate and gate['state'] in given:
                raise ValueError('%s pushes on a state its own cast gives' % entry['id'])
            moved.append({'gives': sorted(given), 'lasting': sorted(lasting),
                          'takes': sorted(taken)} if given or taken else None)
        if any(moved):
            entry['target_states'] = moved
        if state_names and gated:
            entry['target_state_names'] = {
                str(state): state_names(state)
                for state in sorted({rank['state'] for rank in gated if rank})}


from version_tags import latest_tag  # noqa: E402

SUMMON_EFFECT_ID = 181


def _monsters_by_id(raw_dir):
    """{monster id: entry}"""
    path = os.path.join(raw_dir, 'monsters.json')
    if not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as handle:
        return _monsters_in(json.load(handle))


def _monsters_in(data):
    """{monster id: entry} from a monster table of any shape."""
    found = {}

    def walk(node):
        if isinstance(node, dict):
            if isinstance(node.get('id'), int) and 'spells' in node:
                found[node['id']] = node
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(data)
    return found


def _spell_ids_of(monster):
    array = (monster.get('spells') or {})
    if isinstance(array, str):
        return []
    # Dofus 2 and Touch store a plain list
    if isinstance(array, dict):
        array = array.get('Array') or []
    return [int(value) for value in array if isinstance(value, int)]


def _summon_push_per_rank(levels, monsters, pushes_by_spell):
    """{'least': n, 'most': n} cells the summon can push, per rank."""
    out = []
    for level in levels:
        least = most = 0
        for effect in level.get('effects') or []:
            if effect.get('effect_id') != SUMMON_EFFECT_ID:
                continue
            monster = monsters.get((effect.get('dice') or {}).get('min'))
            if not monster:
                continue
            for spell_id in _spell_ids_of(monster):
                spread = pushes_by_spell.get(spell_id)
                if not spread:
                    continue
                least = min(least or spread[0], spread[0])
                most = max(most, spread[1])
        out.append({'least': least, 'most': most} if most else None)
    return out if any(out) else None


def _pushes_by_spell(spells):
    """{spell id: (least, most)} cells of damaging push"""
    out = {}
    for spell in spells:
        cells = []
        for level in spell.get('levels') or []:
            for effect in level.get('effects') or []:
                if not PUSH_EFFECT_IDS.get(effect.get('effect_id')):
                    continue
                value = (effect.get('dice') or {}).get('min') or 0
                if value:
                    cells.append(value)
        if cells:
            out[spell.get('ankama_id')] = (min(cells), max(cells))
    return out


def _push_keys(levels, monsters, pushes_by_spell):
    """The push, stripped pushback resistance and summon push of a spell's levels."""
    return {
        'push': _push_per_rank(levels),
        'strips_pushback_resist': _target_pushback_resist_per_rank(levels),
        'summon_push': _summon_push_per_rank(levels, monsters, pushes_by_spell),
    }


def _d2o_levels(ranks):
    """Dofus 2 and Touch spell levels in the transform's effect shape."""
    return [{'grade': rank.get('grade'),
             'effects': [{'effect_id': effect.get('effectId'),
                          'dice': {'min': effect.get('diceNum'),
                                   'max': effect.get('diceSide')},
                          'target_mask': effect.get('targetMask'),
                          'value': effect.get('value'),
                          'duration': effect.get('duration'),
                          'triggers': effect.get('triggers'),
                          'delay': effect.get('delay'),
                          'random': effect.get('random')}
                         for effect in rank.get('effects') or []]}
            for rank in ranks]


def _d2o_pushes_by_spell(spells, levels):
    """{spell id: (least, most)} cells of damaging push, from d2o spell rows."""
    return _pushes_by_spell([
        {'ankama_id': spell.get('id'),
         'levels': _d2o_levels([levels.get(str(level_id)) or {}
                                for level_id in spell.get('spellLevels') or []])}
        for spell in spells])


def read_modern(path, tag=None, dump_name='transformed_spells.json'):
    """dofus3 and beta, from the transformed class-spell dump."""
    with open(path, encoding='utf-8') as handle:
        classes = json.load(handle)
    # A summon's push is on the summon's own spell
    raw_root = os.path.join(CURRENT_DIRECTORY, 'raw')
    raw_dir = os.path.join(raw_root, tag or latest_tag(raw_root))
    monsters = _monsters_by_id(raw_dir)
    every_spell = []
    dump = os.path.join(CURRENT_DIRECTORY, dump_name)
    if os.path.exists(dump):
        with open(dump, encoding='utf-8') as handle:
            every_spell = json.load(handle)
    pushes_by_spell = _pushes_by_spell(every_spell if monsters else [])
    levels_by_id = {spell.get('ankama_id'): spell.get('levels') or [] for spell in every_spell}
    del every_spell
    for block in classes.values():
        for spell in block.get('spells') or []:
            levels_by_id[spell.get('ankama_id')] = spell.get('levels') or []
    out = {}
    for class_name, block in classes.items():
        spells = []
        for spell in block.get('spells') or []:
            levels = spell.get('levels') or []
            variant = (spell.get('variant_group') or {}).get('variant_id')
            spells.append(_drop_empty({
                'id': spell.get('ankama_id'),
                'name': {lang: spell.get('name_%s' % lang) or ''
                         for lang in LANGUAGES},
                'description': {lang: spell.get('description_%s' % lang) or ''
                                for lang in LANGUAGES},
                'kind': {lang: spell.get('type_name_%s' % lang) or ''
                         for lang in LANGUAGES},
                'levels': spell.get('level_requirements') or [],
                'ap': _rank_values(levels, 'ap_cost'),
                'range': [[(level.get('range') or {}).get('min'),
                           (level.get('range') or {}).get('max')]
                          for level in levels] or None,
                'modifiable_range': _rank_values(
                    levels, 'flags', lambda flags: bool((flags or 0) & RANGE_CAN_BE_BOOSTED)),
                'per_turn': _rank_values(levels, 'max_cast_per_turn'),
                'per_target': _rank_values(levels, 'max_cast_per_target'),
                'cooldown': _rank_values(levels, 'min_cast_interval'),
                'initial_cooldown': _rank_values(levels, 'initial_cooldown'),
                'crit': _rank_values(levels, 'critical_hit_probability'),
                'stacks': _rank_values(levels, 'max_stack'),
                **_push_keys(levels, monsters, pushes_by_spell),
                **({} if _pushes_its_target(spell.get('ankama_id'), spell.get('description_fr'),
                                            PUSHES_OFF_THE_TARGET_FROM_THE_CARD)
                   else {'push': None}),
                'variant': variant,
            }))
        if spells:
            out[class_name] = (_shared_block(spells) if class_name == 'default'
                               else spells)
    _add_target_states(out, levels_by_id.get, grows=GROWS_ON_A_TARGET_STATE_FROM_THE_CARD)
    return out


def read_dofus2(tag):
    """The 2.73 archive; spell_levels.json comes from download_d2o_tables.py."""
    root = os.path.join(CURRENT_DIRECTORY, 'raw', tag)

    def load(name):
        with open(os.path.join(root, name), encoding='utf-8') as handle:
            return json.load(handle)

    def load_optional(name):
        try:
            return load(name)
        except FileNotFoundError:
            return None

    texts = {}
    for lang in LANGUAGES:
        entries = load('%s.json' % lang)
        table = entries.get('texts', entries) if isinstance(entries, dict) else {}
        texts[lang] = {str(key): value for key, value in table.items()}
    spells = {str(row['id']): row for row in load('spells.json')}
    types = {str(row['id']): row for row in load('spell_types.json')}
    rows = load_optional('spell_levels.json') or []
    levels = {str(row['id']): row for row in rows}
    monsters = _monsters_by_id(root)
    pushes_by_spell = (_d2o_pushes_by_spell(spells.values(), levels)
                       if monsters else {})

    # breeds.json lists only the first spell of each variant pair
    partners = {}
    for row in (load_optional('spell_variants.json') or []):
        ids = row.get('spellIds') or []
        if len(ids) >= 2:
            partners.setdefault(row.get('breedId'), {})[ids[0]] = list(ids[1:])

    def text(lang, text_id):
        return texts.get(lang, {}).get(str(text_id)) or ''

    def entry_for(spell_id):
        spell = spells.get(str(spell_id))
        if spell is None:
            return None
        type_row = types.get(str(spell.get('typeId'))) or {}
        # Same field names as Touch
        ranks = [levels.get(str(level_id)) or {}
                 for level_id in (spell.get('spellLevels') or [])]
        return _drop_empty({
            'id': spell.get('id'),
            'name': {lang: text(lang, spell.get('nameId'))
                     for lang in LANGUAGES},
            'description': {lang: text(lang, spell.get('descriptionId'))
                            for lang in LANGUAGES},
            'kind': {lang: text(lang, type_row.get('longNameId'))
                     for lang in LANGUAGES},
            'levels': _rank_values(ranks, 'minPlayerLevel') or [],
            'ap': _rank_values(ranks, 'apCost'),
            'range': [[rank.get('minRange'), rank.get('range')]
                      for rank in ranks] or None,
            'per_turn': _rank_values(ranks, 'maxCastPerTurn'),
            'per_target': _rank_values(ranks, 'maxCastPerTarget'),
            'cooldown': _rank_values(ranks, 'minCastInterval'),
            'initial_cooldown': _rank_values(ranks, 'initialCooldown'),
            'crit': _rank_values(ranks, 'criticalHitProbability'),
            'stacks': _rank_values(ranks, 'maxStack'),
            **_push_keys(_d2o_levels(ranks), monsters, pushes_by_spell),
            **({} if _pushes_its_target(spell.get('id'), text('fr', spell.get('descriptionId')),
                                        DOFUS2_PUSHES_OFF_THE_TARGET_FROM_THE_CARD)
               else {'push': None}),
        })

    out = {}
    for breed in load('breeds.json'):
        class_name = CLASS_ID_TO_NAME.get(breed.get('id'))
        if not class_name:
            continue
        wanted = list(breed.get('breedSpellsId') or [])
        for_this_breed = partners.get(breed.get('id')) or {}
        for base in list(wanted):
            for extra in for_this_breed.get(base, []):
                if extra not in wanted:
                    wanted.append(extra)
        found = [entry for entry in map(entry_for, wanted) if entry]
        if found:
            out[class_name] = found
    # The item spells every class casts, the ids the transform picked
    defaults = [entry for entry in map(entry_for, _default_spell_ids(
        os.path.join(CURRENT_DIRECTORY, 'transformed_class_spells_dofus2.json')))
        if entry]
    if defaults:
        out['default'] = _shared_block(defaults)

    def levels_of(spell_id):
        return _d2o_levels([levels.get(str(level_id)) or {}
                            for level_id in (spells.get(str(spell_id)) or {}).get('spellLevels') or []])

    _add_target_states(out, levels_of)
    return out


def _default_spell_ids(class_map_path):
    """Ids of the transform's default block, the same pick as the generator's."""
    if not os.path.exists(class_map_path):
        raise SystemExit('no %s: run get_spells.py for this version first'
                         % class_map_path)
    with open(class_map_path, encoding='utf-8') as handle:
        classes = json.load(handle)
    return [spell.get('ankama_id')
            for spell in (classes.get('default') or {}).get('spells') or []
            if spell.get('ankama_id') is not None]


def read_retro(raw_dir):
    """The 1.29 lang files, one per language."""
    def load(name):
        with open(os.path.join(raw_dir, name), encoding='utf-8') as handle:
            return json.load(handle)

    per_lang = {}
    for lang in LANGUAGES:
        path = os.path.join(raw_dir, 'spells_%s.json' % lang)
        per_lang[lang] = load('spells_%s.json' % lang)['S'] \
            if os.path.exists(path) else {}
    classes = load('classes_fr.json')['G']
    french = per_lang['fr']

    # Slots of the 21-wide level array
    SLOTS = {'cooldown': 6, 'per_target': 7, 'per_turn': 8, 'crit': 15,
             'range_max': 16, 'range_min': 17, 'ap': 18}
    RANKS = ('l1', 'l2', 'l3', 'l4', 'l5', 'l6')

    import get_spells_retro
    masteries = {entry['id']: entry for entry in get_spells_retro.weapon_masteries(french)}
    taught = get_spells_retro.read_taught_spells(french, raw_dir)
    common = get_spells_retro.common_spell_ids(french, taught)
    classes = get_spells_retro.with_special_spells(classes, taught)
    listed = [(class_name, (classes.get(str(class_id)) or {}).get('s'))
              for class_id, class_name in CLASS_ID_TO_NAME.items()]
    out = {}
    for class_name, spell_ids in listed + [('default', sorted(masteries) + common)]:
        if not spell_ids:
            continue
        found = []
        for spell_id in spell_ids:
            spell = french.get(str(spell_id))
            if not isinstance(spell, dict) or not spell.get('n'):
                continue
            ranks = [spell.get(key) for key in RANKS]
            ranks = [rank for rank in ranks if isinstance(rank, list)
                     and len(rank) >= 21]

            def per_rank(slot):
                values = [rank[SLOTS[slot]] for rank in ranks]
                values = [value if isinstance(value, int) else None
                          for value in values]
                return values if any(values) else None

            names, descriptions = {}, {}
            for lang, table in per_lang.items():
                localized = table.get(str(spell_id)) or {}
                names[lang] = localized.get('n') or spell.get('n') or ''
                descriptions[lang] = localized.get('d') or spell.get('d') or ''
            ranges = [[rank[SLOTS['range_min']], rank[SLOTS['range_max']]]
                      for rank in ranks]
            found.append(_drop_empty({
                'id': spell_id,
                'name': names,
                'description': descriptions,
                'levels': (masteries[spell_id]['level_reqs'] if spell_id in masteries
                           else [max(rank[2], 1) for rank in ranks if isinstance(rank[2], int)]),
                'ap': per_rank('ap'),
                'range': ranges or None,
                'per_turn': per_rank('per_turn'),
                'per_target': per_rank('per_target'),
                'cooldown': per_rank('cooldown'),
                # The X of 1/X, not a percentage
                'crit': per_rank('crit'),
                'duration': (masteries.get(spell_id) or {}).get('weapon_boost', {}).get('turns'),
            }))
        if found:
            out[class_name] = found
    return out


def read_touch(game_version='touch'):
    """Dofus Touch from the channel's proxy, one pass per language."""
    import requests

    sys.path.insert(0, CURRENT_DIRECTORY)
    import get_spells_touch as touch  # noqa: E402
    import touch_channels  # noqa: E402

    channel = touch_channels.channel_of(game_version)

    config = requests.get(touch_channels.config_url(channel) + '?lang=fr',
                          headers={'User-Agent': touch.UA}, timeout=30).json()
    data_url = config.get('dataUrl') or touch_channels.fallback_data_url(channel)
    breeds = touch.fetch_table(data_url, 'Breeds', 'fr')
    levels = touch.fetch_table(data_url, 'SpellLevels', 'fr')
    spells_by_lang = {lang: touch.fetch_table(data_url, 'Spells', lang)
                      for lang in LANGUAGES}
    types_by_lang = {lang: touch.fetch_table(data_url, 'SpellTypes', lang)
                     for lang in LANGUAGES}
    french = spells_by_lang['fr']
    monsters = _monsters_in(touch.fetch_table(data_url, 'Monsters', 'fr'))
    pushes_by_spell = _d2o_pushes_by_spell(french.values(), levels)
    states_by_lang = {lang: touch.fetch_table(data_url, 'SpellStates', lang)
                      for lang in LANGUAGES}

    boosts = {entry['id']: entry for entry in touch.weapon_boosts(french, levels)}
    common = touch.common_spell_ids(french, levels, touch.fetch_table(data_url, 'Items', 'fr'))
    listed = [(class_name, (breeds.get(str(breed_id)) or {}).get('breedSpellsId') or [])
              for breed_id, class_name in touch.CLASS_ID_TO_NAME.items()
              if breeds.get(str(breed_id))]
    out = {}
    for class_name, spell_ids in listed + [('default', sorted(boosts) + common)]:
        found = []
        for spell_id in spell_ids:
            spell = french.get(str(spell_id))
            if not spell:
                continue
            ranks = [levels.get(str(level_id)) or {}
                     for level_id in (spell.get('spellLevels') or [])]
            names, descriptions, kinds = {}, {}, {}
            for lang in LANGUAGES:
                localized = (spells_by_lang.get(lang) or {}).get(str(spell_id)) or {}
                names[lang] = localized.get('nameId') or ''
                descriptions[lang] = localized.get('descriptionId') or ''
                type_row = ((types_by_lang.get(lang) or {})
                            .get(str(spell.get('typeId'))) or {})
                kinds[lang] = type_row.get('longNameId') or ''
            found.append(_drop_empty({
                'id': spell.get('id'),
                'name': names,
                'description': descriptions,
                'kind': kinds,
                'levels': ([rank.get('minPlayerLevel') or 1 for rank in ranks] if class_name == 'default'
                           else _rank_values(ranks, 'minPlayerLevel') or []),
                'ap': _rank_values(ranks, 'apCost'),
                'range': [[rank.get('minRange'), rank.get('range')]
                          for rank in ranks] or None,
                'per_turn': _rank_values(ranks, 'maxCastPerTurn'),
                'per_target': _rank_values(ranks, 'maxCastPerTarget'),
                'cooldown': _rank_values(ranks, 'minCastInterval'),
                'initial_cooldown': _rank_values(ranks, 'initialCooldown'),
                'crit': _rank_values(ranks, 'criticalHitProbability'),
                'stacks': _rank_values(ranks, 'maxStack'),
                'duration': (boosts.get(spell_id) or {}).get('weapon_boost', {}).get('turns'),
                **_push_keys(_d2o_levels(ranks), monsters, pushes_by_spell),
            }))
        if found:
            out[class_name] = found

    def levels_of(spell_id):
        return _d2o_levels([levels.get(str(level_id)) or {}
                            for level_id in (french.get(str(spell_id)) or {}).get('spellLevels') or []])

    def state_names(state):
        return {lang: clean_text(((states_by_lang.get(lang) or {}).get(str(state)) or {})
                                 .get('nameId') or '')
                for lang in LANGUAGES}

    _add_target_states(out, levels_of, state_names)
    return out


def build(game_version, tag=None):
    if game_version == 'dofus3':
        return read_modern(
            os.path.join(CURRENT_DIRECTORY, 'transformed_class_spells.json'),
            tag or fashionista_version.FASHIONISTA_VERSION)
    if game_version == 'beta':
        return read_modern(
            os.path.join(CURRENT_DIRECTORY, 'transformed_class_spells_beta.json'),
            tag or fashionista_version.FASHIONISTA_BETA_VERSION,
            'transformed_spells_beta.json')
    if game_version == 'dofus2':
        return read_dofus2(tag or fashionista_version.FASHIONISTA_DOFUS2_VERSION)
    import retro_release
    release = retro_release.release_of(game_version)
    if release:
        return read_retro(str(retro_release.raw_dir(release)))
    if game_version in ('touch', 'touchbeta'):
        return read_touch(game_version)
    raise SystemExit('unknown version %s' % game_version)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game-version', default='dofus3',
                        choices=tuple(dofus_versions()))
    parser.add_argument('--tag', default=None)
    args = parser.parse_args()

    classes = build(args.game_version, args.tag)
    if not classes:
        raise SystemExit('%s: no class spell found' % args.game_version)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = os.path.join(OUTPUT_DIR, '%s.json' % args.game_version)
    with open(path, 'w', encoding='utf-8', newline='') as handle:
        json.dump(classes, handle, ensure_ascii=False, indent=1,
                  sort_keys=True)
    total = sum(len(spells) for spells in classes.values())
    with_numbers = sum(1 for spells in classes.values()
                       for spell in spells if spell.get('ap'))
    print('%s: %d spells across %d classes, %d with their cast numbers'
          % (args.game_version, total, len(classes), with_numbers))


if __name__ == '__main__':
    main()
