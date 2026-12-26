#!/usr/bin/env python3
"""
update_data_wakfu.py - DofusFashionista data pipeline for Wakfu.

Usage:
    python update_data_wakfu.py                 # full rebuild from Ankama's CDN
    python update_data_wakfu.py --skip-images   # leave the artwork alone
    python update_data_wakfu.py --skip-mirror   # reuse the local mirror as it is
    python update_data_wakfu.py --skip-client   # reuse the decoded client files
    python update_data_wakfu.py --first-build   # no items_wakfu.db exists yet

Wakfu is NOT a Dofus version. It has its own stats, slots, item types and
rules, and its data comes from a feed of its own; nothing here is shared with
update_data.py and its siblings beyond the shape of this file.

Steps:
    data/client    get_wakfu_client.py      -> wakfu_client/<client>/{decoded,tables,texts}.json
    data/mirror    get_items_wakfu.py       -> wakfu_raw/<build>/ + transformed_wakfu.json
    data/sets      get_sets_wakfu.py        -> wakfu_raw/<build>/sets.json
    data/spells    get_spells_wakfu.py      -> wakfu_raw/<build>/spells_<lang>.json
    items/build-db build_wakfu_db.py        -> items_wakfu.db
    items/special  generate_wakfu_special_items.py -> wakfu_special_items.py
    items/recipes  build_wakfu_recipes.py   -> the four crafting tables
    items/sublimations build_wakfu_sublimations.py -> the six sublimation tables
    items/spells   build_wakfu_spells.py    -> the four spell tables
    item-images    get_item_images_wakfu.py -> static/chardata/items/wakfu/64/
    client-images  get_wakfu_images.py      -> static/chardata/*/wakfu/
    items/dump     dump_item_db.py          -> item_db_dumped_wakfu.dump

THE ORDER IS NOT A STYLE CHOICE, and this is the reason this file exists.

`build_wakfu_db.py` REPLACES items_wakfu.db with one built again from scratch.
That makes it the owner of every row in that database, and it makes every
other writer a guest that must run AFTER it. The five Dofus versions have had
an orchestrator each since the beginning; Wakfu did not, and without one a
later step that filled, say, the recipe tables would have its work erased by
the next routine rebuild, silently, and `dump_item_db.py` would then commit
the erasure.

So: WHICH TABLES BELONG TO WHOM.

    build_wakfu_db.py owns, and rewrites on every run:
        items, item_names, item_flags, item_types, item_type_names,
        item_type_position, item_rarity, item_picture, stats,
        stats_of_item, stat_element_count, sets, set_names,
        item_criteria, item_other_criteria, item_properties, breeds,
        breed_base_values, item_class_conditions, items_not_worn_together,
        items_worn_with, unusable_items, min_level_to_equip,
        max_level_to_equip, min_stat_to_equip, max_stat_to_equip,
        item_state_conditions, criteria_labels, nations, effects,
        effect_groups, states, abilities, ability_categories, client_sets,
        client_set_members, set_bonuses, client_spells, client_spell_effects,
        pets, mounts, monsters, monster_drops, monster_harvests, loot_lists,
        loot_list_rows, state_texts, client_spell_texts, client_set_names,
        client_monster_names, monster_family_names, ability_names,
        ability_category_names, effect_texts, action_texts, client_job_names,
        client_breed_names, client_breed_texts, client_aptitude_texts,
        client_enchantment_texts, client_item_type_names, client_pictures,
        item_level_caps, item_level_lines, shards, shard_names,
        shard_double_positions, shard_levels, shard_lines, item_shard_slots,
        stat_actions, item_descriptions, rarity_names, client_elements,
        sidekicks, sidekick_characteristics, sidekick_spells, sidekick_states,
        sidekick_items, sidekick_item_texts, sidekick_slots,
        sidekick_slot_names, sidekick_texts, data_version

    build_wakfu_recipes.py owns, and rewrites on every run:
        item_recipes, item_recipe_ingredient_names, item_craft_jobs,
        job_names

    build_wakfu_sublimations.py owns, and rewrites on every run:
        sublimations, sublimation_names, sublimation_descriptions,
        sublimation_recipes, sublimation_craft_jobs,
        sublimation_ingredient_names

    It also adds an index on the effects table.

    build_wakfu_spells.py owns, and rewrites on every run:
        spells, spell_names, spell_effects, spell_text

    Nothing else writes to items_wakfu.db today. A future step that does MUST
    be added to this file between items/build-db and items/dump, and MUST name
    the tables it owns right here. A writer that is not in this list is a
    writer whose work does not survive the next rebuild.

data/sets sits between the mirror and the build because it needs the decoded
dump to know which set ids exist, and the build needs its output to name them.

data/spells writes into the MIRROR and touches no table, so it is not in the
ownership list above and its position does not matter for safety. It is here
so that one command still rebuilds everything Wakfu. It only fetches spells it
does not already have, which is what makes it affordable at all: a first run
is 715 pages of half a megabyte per language, a second is 18.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from data_file_ops import replace_file

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ROOT = Path(__file__).resolve().parent
ITEMSCRAPER = ROOT / 'itemscraper'
PY = sys.executable

NOTICE_KEYWORDS = ['attention', 'warning', 'could not', 'missing', 'not found',
                   'failed', 'mismatch', 'error', 'unresolved', 'no page']
NOISE_PATTERNS = [
    r'^\s*$', r'^\s*ok\b', r'^done', r'^wrote \d+', r'unchanged$',
    r'^\s+\d+ of \d+', r'^\s{3}\w',
]


def _is_noise(line):
    low = line.lower()
    return any(re.search(pattern, low) for pattern in NOISE_PATTERNS)


# "0 unresolved" is the good news, not a warning. A keyword that a zero counts
# is not a notice; the same keyword anywhere else still is.
_ZERO_COUNTED = re.compile(r'\b(?:0|no)\s+$')


def _is_notice(line):
    low = line.lower()
    for word in NOTICE_KEYWORDS:
        start = 0
        while True:
            at = low.find(word, start)
            if at < 0:
                break
            if not _ZERO_COUNTED.search(low[:at]):
                return True
            start = at + len(word)
    return False


def get_env():
    env = os.environ.copy()
    # Both spellings: the package root and the repository root. Scripts here
    # disagree about which one they import through.
    env['PYTHONPATH'] = os.pathsep.join(
        [str(ROOT), str(ROOT / 'fashionistapulp')])
    env['PYTHONIOENCODING'] = 'utf-8'
    return env


def run_step(label, cmd, cwd=None):
    print('\n[%s]' % label)
    started = time.time()
    process = subprocess.Popen(cmd, cwd=str(cwd or ROOT), env=get_env(),
                               stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT,
                               text=True, encoding='utf-8', errors='replace')
    lines = []
    for raw in process.stdout:
        line = raw.rstrip()
        lines.append(line)
        if not _is_noise(line):
            print('  %s' % line)
    process.wait()
    ok = process.returncode == 0
    print('  %s (%.1fs)' % ('ok' if ok else 'FAILED', time.time() - started))
    return ok, lines


SPELL_LANGUAGES = ('fr', 'en', 'es', 'pt')


def steps_after_client(args):
    """The labels of every step that follows data/client, in running order."""
    labels = []
    if not args.skip_mirror:
        labels.append('data/mirror')
    if not args.skip_sets:
        labels.append('data/sets')
    if not args.skip_spells:
        labels.extend('data/spells %s' % language for language in SPELL_LANGUAGES)
    labels.extend(['items/build-db', 'items/special', 'items/recipes',
                   'items/sublimations', 'items/spells'])
    if not args.skip_images:
        labels.extend(['item-images', 'client-images'])
    labels.append('items/dump')
    return labels


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='DofusFashionista data pipeline for Wakfu',
        formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    parser.add_argument('--skip-images', action='store_true',
                        help="don't fetch the item artwork from Ankama")
    parser.add_argument('--skip-client', action='store_true',
                        help='reuse the decoded client files as they are')
    parser.add_argument('--skip-mirror', action='store_true',
                        help='reuse the local mirror instead of asking the CDN')
    parser.add_argument('--skip-sets', action='store_true',
                        help='reuse the set names already recovered')
    parser.add_argument('--skip-spells', action='store_true',
                        help='reuse the spells already collected')
    parser.add_argument('--first-build', action='store_true',
                        help='build although no previous items_wakfu.db exists')
    args = parser.parse_args(argv)

    started = time.time()
    notices = []
    failed = []

    print('\n' + '-' * 60)
    print('  DofusFashionista update - WAKFU')
    print('-' * 60)

    def step(label, cmd, cwd=None):
        ok, lines = run_step(label, cmd, cwd)
        notices.extend(line.strip() for line in lines if _is_notice(line))
        if not ok:
            failed.append(label)
        return ok

    if not args.skip_client:
        if not step('data/client', [PY, 'itemscraper/get_wakfu_client.py']):
            print('\n  skipped: the client files could not be read; the '
                  'previous database stays')
            failed.extend('%s (skipped)' % label for label in steps_after_client(args))
            print('  FAILED: %s' % ', '.join(failed))
            return 1

    if not args.skip_mirror:
        step('data/mirror', [PY, 'itemscraper/get_items_wakfu.py'])
    if not args.skip_sets:
        step('data/sets', [PY, 'itemscraper/get_sets_wakfu.py'])
    if not args.skip_spells:
        for language in SPELL_LANGUAGES:
            step('data/spells %s' % language,
                 [PY, 'itemscraper/get_spells_wakfu.py', '--lang', language])

    data = ROOT / 'fashionistapulp' / 'fashionistapulp'
    database = data / 'items_wakfu.db'
    block = data / 'wakfu_special_items.py'
    with tempfile.TemporaryDirectory(dir=data) as folder:
        candidate = Path(folder) / database.name
        special = Path(folder) / block.name
        if database.exists():
            shutil.copyfile(database, candidate)
        db_args = ['--db', str(candidate)]
        built = step('items/build-db', [PY, 'itemscraper/build_wakfu_db.py', *db_args]
                     + (['--first-build'] if args.first_build else []))
        if built and not step('items/special',
                              [PY, 'itemscraper/generate_wakfu_special_items.py', '--out', str(special)]):
            print('\n  skipped: the special items block could not be written; the '
                  'previous block stays')
            rest = ['items/recipes', 'items/sublimations', 'items/spells']
            if not args.skip_images:
                rest.extend(['item-images', 'client-images'])
            rest.append('items/dump')
            failed.extend('%s (skipped)' % label for label in rest)
            print('  FAILED: %s' % ', '.join(failed))
            return 1
        ready = built and all([
            step('items/recipes', [PY, 'itemscraper/build_wakfu_recipes.py', *db_args]),
            step('items/sublimations', [PY, 'itemscraper/build_wakfu_sublimations.py', *db_args]),
            step('items/spells', [PY, 'itemscraper/build_wakfu_spells.py', *db_args])])
        if ready:
            replace_file(candidate, database)
            replace_file(special, block)

    if not args.skip_images:
        step('item-images', [PY, 'itemscraper/get_item_images_wakfu.py'])
        step('client-images', [PY, 'itemscraper/get_wakfu_images.py'])

    if ready:
        step('items/dump', [PY, 'dump_item_db.py', '--game-version', 'wakfu'])
    else:
        print('\n[items/dump] skipped: the database was not replaced, and dumping'
              ' a stale one would publish it as if it were fresh')
        failed.append('items/dump (skipped)')

    print('\n' + '-' * 60)
    print('  done in %.1fs' % (time.time() - started))
    if notices:
        print('  %d notices:' % len(notices))
        for line in notices[:40]:
            print('     %s' % line)
    if failed:
        print('  FAILED: %s' % ', '.join(failed))
        return 1
    print('  every step ok')
    return 0


if __name__ == '__main__':
    sys.exit(main())
