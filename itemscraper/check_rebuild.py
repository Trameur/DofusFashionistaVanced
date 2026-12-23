#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""What did a rebuild change that nobody asked it to?

A rebuild is the riskiest thing in this repo and it reports success either way.
Three times in one week it changed something silently: the Retro drop tables
went to zero when the source moved its markup, the Touch pet variants lost the
drops they inherit, and the synthesized Gelano row took a different id because
it is numbered from the highest id in the data. Only a diff against what is
committed catches any of that.

    python itemscraper/check_rebuild.py             # every version
    python itemscraper/check_rebuild.py --only retro
    python itemscraper/check_rebuild.py --tolerance 0.05
    python itemscraper/check_rebuild.py --since HEAD~20   # before a bad commit

Four questions are asked of each version:

  rows     did any table lose more than the tolerance? A table that empties is
           the shape the drop scrape failed in. The items table counts only
           the pieces that are not flagged removed.
  hidden   did more than 1% of the pieces shown go hidden or disappear? The
           retire step puts back, flagged removed, every item an import lost,
           so a truncated import keeps its row counts. An honest import hides a
           handful (7 of 3398 for Touch Beta 1.75.0, 0.2%).
  ids      did an item keep its ankama id and name but change its row id? A
           build stores row ids, and one that no longer resolves empties that
           slot without a word. A move the new data carries in legacy_item_ids
           still resolves, and is counted apart.
  ranges   does weapon_range hold at least 99% as many rows as weapon_ap? A
           transform drops a weapon whose range is not 0 <= min <= max, and
           that is a silent loss when the source changes its fields. Today
           no version has fewer ranges than costs (Retro 4342 ranges for 4341
           costs, the others equal) and the transform leaves 3 of 4345 Retro
           weapons without a range, so 1% is 14 times what is lost now and a
           field gone empty trips it.

Exit code is 1 when any question has an answer.
"""
from __future__ import annotations

import argparse
import os
import re
import sqlite3
import subprocess
import sys
import tempfile

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CURRENT_DIR)
for path in (PROJECT_ROOT, CURRENT_DIR, os.path.join(PROJECT_ROOT, 'fashionistapulp')):
    if path not in sys.path:
        sys.path.append(path)

from fashionistapulp.fashionista_config import get_items_db_path  # noqa: E402
from fashionistapulp.game_versions import dofus_versions

# The Dofus versions, from the registry rather than a list written out
# by hand. A version added there and missed here is a version this
# quietly skips, which is the whole failure the registry exists to end.
# Wakfu is not among them: it is not a Dofus version.
VERSIONS = tuple(dofus_versions())
# dofus3 keeps its committed copy in the dump and builds items.db from it.
COMMITTED = {
    'dofus3': 'fashionistapulp/fashionistapulp/item_db_dumped.dump',
    'beta': 'fashionistapulp/fashionistapulp/items_beta.db',
    'dofus2': 'fashionistapulp/fashionistapulp/items_dofus2.db',
    'touch': 'fashionistapulp/fashionistapulp/items_touch.db',
    'touchbeta': 'fashionistapulp/fashionistapulp/items_touchbeta.db',
    'retro': 'fashionistapulp/fashionistapulp/items_retro.db',
    'retrobeta': 'fashionistapulp/fashionistapulp/items_retrobeta.db',
}
RANGE_SHARE = 0.99
HIDDEN_SHARE = 0.01
INSERT = re.compile(r'INSERT INTO "?(\w+)"? VALUES\((\d+)')


def committed_bytes(path, rev='HEAD'):
    try:
        return subprocess.run(['git', 'show', '%s:%s' % (rev, path)],
                              cwd=PROJECT_ROOT, capture_output=True,
                              check=True).stdout
    except subprocess.CalledProcessError:
        return None


def _items_columns(text):
    """Column names of the items table, in order, from the dump's own schema.

    Reading the schema rather than counting from the end is the point: the old
    parser guessed a position, the `skin` column arrived, and the guess landed
    on `removed` without anyone noticing.
    """
    start = text.find('CREATE TABLE "items" (')
    if start < 0:
        return []
    body = text[start + len('CREATE TABLE "items" ('):text.find(');', start)]
    names = []
    for piece in body.split(','):
        piece = piece.strip()
        if not piece or piece.upper().startswith('FOREIGN KEY'):
            continue
        names.append(piece.split()[0].strip('`"'))
    return names


def _unquote(value):
    """A dumped text field keeps its quotes and doubles any apostrophe."""
    if len(value) >= 2 and value.startswith("'") and value.endswith("'"):
        return value[1:-1].replace("''", "'")
    return value


def _sql_values(payload):
    """Split an INSERT payload on its top-level commas.

    Item names carry commas and doubled quotes, so str.split is not enough.
    """
    values, buffer, quoted, i = [], [], False, 0
    while i < len(payload):
        char = payload[i]
        if quoted:
            if char == "'":
                if payload[i + 1:i + 2] == "'":
                    buffer.append("''")
                    i += 2
                    continue
                quoted = False
            buffer.append(char)
        elif char == "'":
            quoted = True
            buffer.append(char)
        elif char == ',':
            values.append(''.join(buffer))
            buffer = []
        elif char == ')':
            break
        else:
            buffer.append(char)
        i += 1
    values.append(''.join(buffer))
    return values


def read_committed(version, rev='HEAD'):
    """{table: row count}, {(ankama_id, name): id} and the removed ids as that revision has them."""
    raw = committed_bytes(COMMITTED[version], rev)
    if raw is None:
        return None, None, None
    if COMMITTED[version].endswith('.dump'):
        text = raw.decode('utf-8', 'replace')
        counts = {}
        for table, _first in INSERT.findall(text):
            counts[table] = counts.get(table, 0) + 1
        columns = _items_columns(text)
        items = {}
        removed = set()
        for line in text.splitlines():
            if not line.startswith('INSERT INTO "items" VALUES('):
                continue
            values = _sql_values(line.split('VALUES(', 1)[1])
            if len(values) != len(columns):
                continue
            row = dict(zip(columns, values))
            items[(_unquote(row['ankama_id']), _unquote(row['name']))] = \
                int(row['id'])
            if row['removed'] not in ('NULL', '0'):
                removed.add(int(row['id']))
        counts['items'] -= len(removed)
        return counts, items, removed

    handle, temp = tempfile.mkstemp(suffix='.db')
    os.write(handle, raw)
    os.close(handle)
    try:
        return read_db(temp)
    finally:
        os.unlink(temp)


def read_db(path):
    connection = sqlite3.connect('file:%s?mode=ro' % path, uri=True)
    try:
        counts = {}
        for (table,) in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"):
            counts[table] = connection.execute(
                'SELECT COUNT(*) FROM "%s"' % table).fetchone()[0]
        items = {(str(ankama), name): row_id for row_id, name, ankama
                 in connection.execute('SELECT id, name, ankama_id FROM items')}
        removed = {row_id for (row_id,) in connection.execute(
            'SELECT id FROM items WHERE COALESCE(removed, 0) <> 0')}
        counts['items'] -= len(removed)
        return counts, items, removed
    finally:
        connection.close()


def read_legacy_ids(path):
    """{old id: item} the database resolves retired ids through."""
    connection = sqlite3.connect('file:%s?mode=ro' % path, uri=True)
    try:
        if connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table'"
                " AND name = 'legacy_item_ids'").fetchone() is None:
            return {}
        return dict(connection.execute(
            'SELECT old_id, item FROM legacy_item_ids'))
    finally:
        connection.close()


def weapon_row_counts(path):
    """(weapon_ap rows, weapon_range rows) of a database; a missing table counts 0."""
    connection = sqlite3.connect('file:%s?mode=ro' % path, uri=True)
    try:
        counts = []
        for table in ('weapon_ap', 'weapon_range'):
            if connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                    (table,)).fetchone() is None:
                counts.append(0)
            else:
                counts.append(connection.execute(
                    'SELECT COUNT(*) FROM "%s"' % table).fetchone()[0])
        return tuple(counts)
    finally:
        connection.close()


def newly_hidden(was_items, was_removed, now_items, now_removed, legacy):
    """Names of the pieces shown before that the database now hides or lacks."""
    shown = set(now_items.values()) - now_removed
    return sorted(key[1] for key, before in was_items.items()
                  if before not in was_removed
                  and before not in shown
                  and legacy.get(before) not in shown
                  and now_items.get(key) not in shown)


def ranges_short(aps, ranges, share=RANGE_SHARE):
    return bool(aps) and ranges < aps * share


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--only', help='one game version')
    parser.add_argument('--tolerance', type=float, default=0.03,
                        help='share of rows a table may lose without a word')
    # Once a bad dump is committed it becomes the reference and HEAD sees
    # nothing. The Touch pet numbering went that way: broken on the 15th,
    # committed the same hour, and only a comparison with the day before
    # showed the 82 pets that had changed owner.
    parser.add_argument('--since', default='HEAD', metavar='REV',
                        help='compare against this revision instead of HEAD')
    args = parser.parse_args(argv)

    versions = [v for v in VERSIONS if not args.only or v == args.only]
    findings = 0
    for version in versions:
        path = get_items_db_path(version)
        if not os.path.exists(path):
            print('%-8s no database on this machine' % version)
            continue
        was_counts, was_items, was_removed = read_committed(version, args.since)
        if was_counts is None:
            print('%-8s nothing committed at %s to compare against'
                  % (version, args.since))
            continue
        now_counts, now_items, now_removed = read_db(path)
        legacy = read_legacy_ids(path)

        lost = []
        for table, before in sorted(was_counts.items()):
            after = now_counts.get(table)
            if after is None:
                lost.append((table, before, 'gone'))
            elif before and after < before * (1 - args.tolerance):
                lost.append((table, before, after))

        moved = []
        aliased = 0
        for key, before in was_items.items():
            after = now_items.get(key)
            if after is not None and after != before:
                if legacy.get(before) == after:
                    aliased += 1
                else:
                    moved.append((key[1], before, after))

        print('%-8s %-24s %s%s' % (
            version,
            'tables short: %d' % len(lost),
            'items whose row id moved: %d' % len(moved),
            ' (%d more, still resolved by legacy_item_ids)' % aliased
            if aliased else ''))
        for table, before, after in lost[:8]:
            print('         %-28s %s -> %s' % (table, before, after))
        for name, before, after in moved[:8]:
            print('         %-28s id %s -> %s' % (name[:28], before, after))
        findings += len(lost) + len(moved)

        hidden = newly_hidden(was_items, was_removed, now_items, now_removed, legacy)
        shown_before = was_counts['items']
        if hidden:
            many = len(hidden) > shown_before * HIDDEN_SHARE
            print('         %d of %d items shown before are now hidden or gone%s: %s%s'
                  % (len(hidden), shown_before,
                     ', more than %g%%, is the import complete?' % (HIDDEN_SHARE * 100) if many else '',
                     ', '.join(hidden[:8]), ', ...' if len(hidden) > 8 else ''))
            findings += many

    for version in versions:
        path = get_items_db_path(version)
        if not os.path.exists(path):
            continue
        aps, ranges = weapon_row_counts(path)
        short = ranges_short(aps, ranges)
        print('%-8s weapon_range rows: %d of %d weapon_ap%s'
              % (version, ranges, aps, '  SHORT' if short else ''))
        findings += short

    print()
    print('%d thing(s) a rebuild changed on its own' % findings)
    return 1 if findings else 0


if __name__ == '__main__':
    sys.exit(main())
