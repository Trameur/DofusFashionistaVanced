#!/usr/bin/env python3
"""Strip the [!] tag from names that fall back to French.

Run as a script to strip it from a version already stored:

    python itemscraper/sanitize_untranslated_tags.py --game-version dofus3
"""
from __future__ import annotations

import io
import pickle
import sqlite3

TAG = '[!]'

PICKLED_COLUMNS = frozenset({('extra_lines', 'line'), ('set_extra_lines', 'line'),
                             ('spell_tooltips', 'tooltips')})

# Item names keep [wip] for the default exclusion check.
WIP_TAG = '[wip]'
WIP_NOTE = 'wip'


def clean_display_name(value):
    if not value or TAG not in value:
        return value
    return value.replace(TAG, '').strip()


def clean_description(value):
    value = clean_display_name(value)
    if not value:
        return value
    if value.strip().lower() == WIP_NOTE:
        return ''
    lowered = value.lower()
    while WIP_TAG in lowered:
        start = lowered.index(WIP_TAG)
        value = value[:start] + value[start + len(WIP_TAG):]
        lowered = value.lower()
    return value.strip()


def has_tag(value):
    return bool(value) and TAG in value


def text_columns(cursor, table):
    """Return the names of text columns and columns without a declared type."""
    columns = []
    for row in cursor.execute('PRAGMA table_info("%s")' % table):
        name, declared = row[1], (row[2] or '').upper()
        if 'CHAR' in declared or 'TEXT' in declared or 'CLOB' in declared or not declared:
            columns.append(name)
    return columns


class _PlainDataUnpickler(pickle.Unpickler):
    """Read plain pickled data with class lookup disabled."""

    def find_class(self, module, name):
        raise pickle.UnpicklingError('%s.%s is not plain data' % (module, name))


def read_pickled(blob):
    """Return the decoded value, or None if it cannot be read."""
    if isinstance(blob, str):
        blob = blob.encode()
    try:
        return _PlainDataUnpickler(io.BytesIO(blob)).load()
    except Exception:
        return None


def clean_pickled(value):
    """Clean a list of lines or a {spell name: tooltip} mapping."""
    if isinstance(value, list):
        return [clean_display_name(line) if isinstance(line, str) else line for line in value]
    if isinstance(value, dict):
        return {(clean_display_name(name) if isinstance(name, str) else name):
                (clean_description(text) if isinstance(text, str) else text)
                for name, text in value.items()}
    return value


def _tagged_pickles(cursor, table, column):
    found = []
    for rowid, blob in cursor.execute('SELECT rowid, "%s" FROM "%s"' % (column, table)).fetchall():
        value = read_pickled(blob)
        if value is not None and clean_pickled(value) != value:
            found.append((table, column, rowid, value))
    return found


def cleaner_for(column):
    return clean_description if 'description' in column.lower() else clean_display_name


def tagged_rows(conn):
    """Return (table, column, rowid, value) entries that need cleaning."""
    cursor = conn.cursor()
    tables = [row[0] for row in cursor.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' "
        "AND name NOT LIKE 'sqlite_%'")]
    found = []
    for table in tables:
        for column in text_columns(cursor, table):
            if (table, column) in PICKLED_COLUMNS:
                found.extend(_tagged_pickles(cursor, table, column))
                continue
            clean = cleaner_for(column)
            markers = [TAG] if clean is clean_display_name else [TAG, WIP_TAG]
            for marker in markers:
                try:
                    rows = cursor.execute(
                        'SELECT rowid, "%s" FROM "%s" WHERE "%s" LIKE ?'
                        % (column, table, column), ('%' + marker + '%',)).fetchall()
                except Exception:
                    continue
                for rowid, value in rows:
                    if clean(value) != value:
                        found.append((table, column, rowid, value))
    return found


def strip_tag_everywhere(conn):
    """Strip tags from stored display strings and return the update count."""
    cursor = conn.cursor()
    stripped = 0
    for table, column, rowid, value in tagged_rows(conn):
        if (table, column) in PICKLED_COLUMNS:
            cleaned = sqlite3.Binary(pickle.dumps(clean_pickled(value)))
        else:
            cleaned = cleaner_for(column)(value)
        cursor.execute('UPDATE "%s" SET "%s" = ? WHERE rowid = ?'
                       % (table, column), (cleaned, rowid))
        stripped += 1
    return stripped
