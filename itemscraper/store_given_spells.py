#!/usr/bin/env python
# coding=utf-8

"""Store the spells a worn item or set lets its bearer cast into fashionistapulp/given_spell_tables/<version>.json.

    python itemscraper/store_given_spells.py --game-version dofus3|beta --raw-dir itemscraper/raw/<client version>

The client gives such a spell with effect 722 ("Add a temporary spell") on an item, or on a set for one number
of pieces. The rows and the names of each spell are read from the transformed spells of the same client version.
"""

import argparse
import json
import os
import sys

CURRENT_DIRECTORY = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CURRENT_DIRECTORY)
for path in (PROJECT_ROOT, CURRENT_DIRECTORY, os.path.join(PROJECT_ROOT, 'fashionistapulp')):
    if path not in sys.path:
        sys.path.append(path)

from get_spells import (BOMB_EFFECT_ID, CAST_EFFECT_IDS, ELEMENT_ID_TO_TOKEN, PLACED_BY_EFFECT,  # noqa: E402
                        effect_id_of)
from item_effect_texts import _array, _read, _records  # noqa: E402
from store_spell_reference import RANGE_CAN_BE_BOOSTED, _mask_tokens, _state_requirement, _target_states_in  # noqa: E402

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
OUTPUT_DIR = os.path.join(PROJECT_ROOT, 'fashionistapulp', 'fashionistapulp', 'given_spell_tables')
SITE_DIR = {'dofus3': '', 'beta': 'beta'}
TRANSFORMED_SPELLS = {'dofus3': 'transformed_spells.json', 'beta': 'transformed_spells_beta.json'}

GIVES_A_SPELL = 722
DAMAGE_CATEGORY = 2
# Rows that hide what the cast does: another spell run, something laid on the map
RUNS_ANOTHER_SPELL = frozenset(CAST_EFFECT_IDS) | frozenset(PLACED_BY_EFFECT) | {BOMB_EFFECT_ID}
CHUNK = 1 << 20


def given_rows(effects):
    """[(spell id, grade)] of the rows of an item or of one set bonus that give a spell; the client leaves the grade of a set row at 0."""
    found = []
    for effect in effects:
        if effect_id_of(effect) == GIVES_A_SPELL and effect.get('value'):
            found.append((int(effect['value']), int(effect.get('diceSide') or 0) or 1))
    return found


def read_sources(items, item_sets, site_items, site_sets):
    """({item id: [(spell id, grade)]}, {set id: {pieces: [(spell id, grade)]}}) for the items and sets the site holds; items and item_sets are (records, references) of the client tables."""
    records, refs = items
    by_item = {}
    for item_id in sorted(site_items):
        rows = given_rows(_array((records.get(item_id) or {}).get('possibleEffects'), refs))
        if rows:
            by_item[item_id] = rows
    records, refs = item_sets
    by_set = {}
    for set_id in sorted(site_sets):
        for pieces, bonus in enumerate(_array((records.get(set_id) or {}).get('effects'), refs), 1):
            rows = given_rows(_array(bonus.get('values') if 'values' in bonus else bonus, refs))
            if rows:
                by_set.setdefault(set_id, {})[pieces] = rows
    return by_item, by_set


def _hits_now(effect):
    """Whether a damage row lands on an enemy with the cast."""
    mask = str(effect.get('target_mask') or '')
    if _state_requirement(mask) or _target_states_in(mask, 'E') or _target_states_in(mask, 'e'):
        return False
    return (effect.get('triggers') == 'I' and not effect.get('duration') and not effect.get('delay')
            and not effect.get('random') and not effect.get('group') and 'A' in _mask_tokens(mask))


def read_grade(spell, grade):
    """The cast line and the rows of one grade; 'unread' names what the rows hold that this reading cannot count."""
    level = next((one for one in spell.get('levels') or [] if int(one.get('grade') or 0) == grade), None)
    if level is None:
        return None
    reach = level.get('range') or {}
    entry = {'spell_id': int(spell['ankama_id']), 'grade': grade,
             'name': {language: spell.get('name_%s' % language) for language in LANGUAGES},
             'ap': level.get('ap_cost'), 'crit': level.get('critical_hit_probability') or 0,
             'per_turn': level.get('max_cast_per_turn') or 0, 'per_target': level.get('max_cast_per_target') or 0,
             'cooldown': level.get('min_cast_interval') or 0, 'range': [reach.get('min'), reach.get('max')],
             'modifiable_range': bool((level.get('flags') or 0) & RANGE_CAN_BE_BOOSTED),
             'rows': [], 'unread': []}
    hits = {'effects': [], 'critical_effects': []}
    for key in hits:
        for effect in level.get(key) or []:
            metadata = effect.get('effect_metadata') or {}
            if metadata.get('category') == DAMAGE_CATEGORY:
                element = ELEMENT_ID_TO_TOKEN.get(metadata.get('element_id'))
                dice = effect.get('dice') or {}
                if element is None or not _hits_now(effect) or not dice.get('min'):
                    entry['unread'].append(effect.get('effect_id'))
                    continue
                hits[key].append((element, '%d-%d' % (dice['min'], max(dice['min'], dice.get('max') or 0))))
            elif effect.get('effect_id') in RUNS_ANOTHER_SPELL:
                entry['unread'].append(effect.get('effect_id'))
    normal, critical = hits['effects'], hits['critical_effects']
    if critical and [element for element, _hit in critical] != [element for element, _hit in normal]:
        entry['unread'].append('critical')
        critical = []
    for place, (element, hit) in enumerate(normal):
        entry['rows'].append({'element': element, 'normal': hit,
                              'critical': critical[place][1] if critical else None})
    entry['unread'] = sorted({str(code) for code in entry['unread']})
    return entry


def spells_by_id(path, wanted):
    """{spell id: record} of the wanted spells, read one record at a time from the transformed spells."""
    decoder = json.JSONDecoder()
    found = {}
    with open(path, encoding='utf-8') as handle:
        buffer = handle.read(CHUNK)
        position = buffer.index('[') + 1
        ended = False
        while len(found) < len(wanted):
            while position < len(buffer) and buffer[position] in ' \t\r\n,':
                position += 1
            if position < len(buffer) and buffer[position] == ']':
                break
            try:
                record, position = decoder.raw_decode(buffer, position)
            except ValueError:
                if ended:
                    raise
                more = handle.read(CHUNK)
                ended = not more
                buffer = buffer[position:] + more
                position = 0
                continue
            if record.get('ankama_id') in wanted:
                found[int(record['ankama_id'])] = record
            if position > CHUNK:
                buffer, position = buffer[position:], 0
    return found


def effect_label(raw_dir):
    """{language: the client's own words for effect 722}."""
    effects, _refs = _records(_read(os.path.join(raw_dir, 'effects.json')), 'effects.json')
    text_id = str(effects[GIVES_A_SPELL]['descriptionId'])
    label = {}
    for language in LANGUAGES:
        with open(os.path.join(raw_dir, '%s.json' % language), encoding='utf-8') as handle:
            texts = json.load(handle)
        texts = texts.get('entries') or texts.get('texts') or {}
        label[language] = texts[text_id]
        del texts
    return label


def build(by_item, by_set, spells, label, client_version):
    """The stored table. A spell the transformed spells do not hold stops the run; a source naming a grade its spell does not have is left out and told."""
    grades = {}

    def keys(source, rows):
        found = {}
        for spell_id, grade in rows:
            if spell_id not in spells:
                raise SystemExit('spell %d is given by %s and is not in the transformed spells' % (spell_id, source))
            entry = read_grade(spells[spell_id], grade)
            if entry is None:
                print('Left out, %s gives grade %d of spell %d, which has no such grade' % (source, grade, spell_id),
                      file=sys.stderr)
                return None
            found['%d/%d' % (spell_id, grade)] = entry
        grades.update(found)
        return list(found)

    items = {str(item_id): keys('item %d' % item_id, rows) for item_id, rows in sorted(by_item.items())}
    sets = {str(set_id): {str(pieces): keys('set %d with %d pieces' % (set_id, pieces), rows)
                          for pieces, rows in sorted(bonuses.items())}
            for set_id, bonuses in sorted(by_set.items())}
    sets = {set_id: {pieces: found for pieces, found in bonuses.items() if found} for set_id, bonuses in sets.items()}
    return {'client_version': client_version, 'label': label,
            'items': {item_id: found for item_id, found in items.items() if found},
            'sets': {set_id: bonuses for set_id, bonuses in sets.items() if bonuses},
            'spells': dict(sorted(grades.items()))}


def _site_ids(path, key='ankama_id'):
    with open(path, encoding='utf-8') as handle:
        return {int(entry[key]) for entry in json.load(handle) if entry.get(key) is not None}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game-version', choices=sorted(SITE_DIR), default='dofus3')
    parser.add_argument('--raw-dir', required=True)
    parser.add_argument('--item-sets', help='item_sets.json of the same client version, when it is not in --raw-dir')
    parser.add_argument('--transformed-spells')
    parser.add_argument('--output')
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    site = os.path.join(CURRENT_DIRECTORY, SITE_DIR[args.game_version])
    item_sets_path = args.item_sets or os.path.join(args.raw_dir, 'item_sets.json')
    needed = [os.path.join(args.raw_dir, name) for name in ('items.json', 'effects.json')] + [item_sets_path]
    missing = [path for path in needed if not os.path.isfile(path)]
    if missing:
        print('Given spells not stored, missing: %s' % ', '.join(missing), file=sys.stderr)
        return 1
    by_item, by_set = read_sources(
        _records(_read(os.path.join(args.raw_dir, 'items.json')), 'items.json'),
        _records(_read(item_sets_path), 'item_sets.json'),
        _site_ids(os.path.join(site, 'transformed_equipment.json')),
        _site_ids(os.path.join(site, 'transformed_sets.json')))
    wanted = {spell_id for rows in list(by_item.values()) + [rows for bonuses in by_set.values()
                                                             for rows in bonuses.values()]
              for spell_id, _grade in rows}
    spells = spells_by_id(args.transformed_spells
                          or os.path.join(CURRENT_DIRECTORY, TRANSFORMED_SPELLS[args.game_version]), wanted)
    table = build(by_item, by_set, spells, effect_label(args.raw_dir),
                  os.path.basename(os.path.normpath(args.raw_dir)))
    output = args.output or os.path.join(OUTPUT_DIR, '%s.json' % args.game_version)
    os.makedirs(os.path.dirname(output), exist_ok=True)
    with open(output, 'w', encoding='utf-8', newline='\n') as handle:
        json.dump(table, handle, ensure_ascii=False, indent=1, sort_keys=True)
        handle.write('\n')
    print('Stored %d given spells of %d items and %d sets -> %s'
          % (len(table['spells']), len(table['items']), len(table['sets']), output))
    return 0


if __name__ == '__main__':
    sys.exit(main())
