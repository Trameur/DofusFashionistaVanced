#!/usr/bin/env python
# coding=utf-8

"""Store a fingerprint of the fight rows of every client item into fashionistapulp/item_effect_rows/<version>.json.

    python -m itemscraper.store_item_effect_rows --game-version dofus3|beta --raw-dir itemscraper/raw/<client version>

A fingerprint covers the effect rows of the item and the rows of every spell they cast or place. The run names the
items whose fingerprint is no longer the one their value in effect_tables/<version>.json was measured on.
"""

import argparse
import hashlib
import json
import os
import sys

CURRENT_DIRECTORY = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CURRENT_DIRECTORY)
for path in (PROJECT_ROOT, CURRENT_DIRECTORY, os.path.join(PROJECT_ROOT, 'fashionistapulp')):
    if path not in sys.path:
        sys.path.append(path)

from fashionistapulp.item_effects import (CLIENT_ROWS_DIR, items_with_other_rows, load_effect_table,  # noqa: E402
                                          other_rows_message)
from item_effect_texts import Unreadable, _array, _read, _records  # noqa: E402

PASSIVE = 1175
GIVES_A_SPELL = 722
SPELL_MODIFIERS = frozenset(range(281, 298))
FIGHT_ACTIONS = frozenset((PASSIVE, GIVES_A_SPELL)) | SPELL_MODIFIERS
CASTS_A_SPELL = frozenset((PASSIVE, 792, 793, 1017, 1018, 1019, 1160, 2017, 2160, 2792, 2793, 2794, 2795, 2960, 3793))
PLACES_A_SPELL = frozenset((400, 401, 402, 1091, 1165, 2022))
BOMB = 1008
# Numbering of the files, not what the row does
FILE_KEYS = frozenset(('effectUid', 'baseEffectId', 'spellId', 'order'))
LEVEL_KEYS = ('apCost', 'criticalHitProbability', 'globalCooldown', 'initialCooldown', 'maxCastPerTarget',
              'maxCastPerTurn', 'maxStack', 'minCastInterval', 'minRange', 'range', 'statesCriterion')
RAW_FILES = ('items.json', 'spell_levels.json')


class UnknownRow(Exception):
    """A row this reading cannot follow to what it does."""


def _what_it_does(row):
    return {key: value for key, value in row.items() if key not in FILE_KEYS}


class ClientEffectRows(object):

    def __init__(self, items, spell_levels):
        """items and spell_levels are the parsed client tables."""
        self.levels, self.level_key, self.items = {}, {}, {}
        records, refs = _records(spell_levels, 'spell_levels.json')
        for level in records.values():
            key = self.level_key[level['id']] = (level['spellId'], level['grade'])
            self.levels[key] = dict(level, effects=_array(level['effects'], refs),
                                    criticalEffect=_array(level['criticalEffect'], refs))
        records, refs = _records(items, 'items.json')
        for item_id, item in records.items():
            rows = [row for row in _array(item.get('possibleEffects'), refs) if row.get('actionId') in FIGHT_ACTIONS]
            if rows:
                self.items[item_id] = rows

    def cast_by(self, row):
        """The (spell, grade) the row casts or places, None for a row that acts by itself."""
        if row['actionId'] == GIVES_A_SPELL:
            return self.level_key.get(row['value'])
        if row['actionId'] == BOMB:
            raise UnknownRow('an item effect places a bomb, whose spells are in bomb_spells.json')
        if row['actionId'] not in CASTS_A_SPELL | PLACES_A_SPELL or not row['diceNum']:
            return None
        key = (row['diceNum'], row['diceSide'])
        if key not in self.levels:
            raise UnknownRow('spell %s has no grade %s' % key)
        return key

    def fingerprint(self, item_id):
        """None when no row of the item acts in a fight."""
        rows = self.items.get(item_id)
        if not rows:
            return None
        spells, todo = {}, list(rows)
        while todo:
            key = self.cast_by(todo.pop())
            if key and key not in spells:
                level = spells[key] = self.levels[key]
                todo += level['effects'] + level['criticalEffect']
        content = [[_what_it_does(row) for row in rows]]
        for key in sorted(spells):
            level = spells[key]
            content.append([list(key), {name: level[name] for name in LEVEL_KEYS},
                            [_what_it_does(row) for row in level['effects']],
                            [_what_it_does(row) for row in level['criticalEffect']]])
        text = json.dumps(content, sort_keys=True, ensure_ascii=True)
        return hashlib.sha1(text.encode('ascii')).hexdigest()[:16]


def stored_rows(items, spell_levels, client_version):
    rows = ClientEffectRows(items, spell_levels)
    return {'client_version': client_version,
            'items': {str(item_id): rows.fingerprint(item_id) for item_id in sorted(rows.items)}}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game-version', choices=('beta', 'dofus3'), default='dofus3')
    parser.add_argument('--raw-dir', required=True)
    parser.add_argument('--output')
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        stored = stored_rows(*(_read(os.path.join(args.raw_dir, name)) for name in RAW_FILES),
                             client_version=os.path.basename(os.path.normpath(args.raw_dir)))
    except (Unreadable, UnknownRow) as exc:
        print('Item effect rows not stored: %s' % exc, file=sys.stderr)
        return 1
    output = args.output or os.path.join(CLIENT_ROWS_DIR, '%s.json' % args.game_version)
    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
    with open(output, 'w', encoding='utf-8', newline='\n') as handle:
        json.dump(stored, handle, indent=1)
        handle.write('\n')
    print('Stored the effect rows of %d items -> %s' % (len(stored['items']), output))
    changed = items_with_other_rows(load_effect_table(args.game_version), stored)
    if changed:
        print('WARNING %s' % other_rows_message(args.game_version, changed))
    return 0


if __name__ == '__main__':
    sys.exit(main())
