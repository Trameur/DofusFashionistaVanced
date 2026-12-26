"""The raw files of Dofus 2, read from the files Ankama serves to its launcher.

    python itemscraper/client_data_dofus2.py --version 2.73.3.14 --out itemscraper/raw/2.73.3.14

Writes the tables and texts the Dofus 2 steps read, the item icons under img/item, then the
MAPPED_* files of its item pages.
"""
from __future__ import annotations

import argparse
import json
import os
import struct
import sys
import tempfile
from pathlib import Path, PurePosixPath

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client_items  # noqa: E402
import cytrus_cdn  # noqa: E402
import d2o  # noqa: E402
import store_dofus2_spell_icons  # noqa: E402

GAME_VERSION = 'dofus2'
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
TABLES = ('Bonuses', 'Breeds', 'CompanionSpells', 'Effects', 'Items', 'ItemSets', 'ItemTypes', 'Jobs', 'Monsters',
          'MountFamily', 'Mounts', 'Recipes', 'SpellLevels', 'SpellStates', 'SpellTypes', 'SpellVariants', 'Spells')
# First archive of each picture chain; each one names the next
ITEM_ICONS = 'content/gfx/items/bitmap0.d2p'
MONSTER_ICONS = 'content/gfx/monsters/monsters0.d2p'


def _snake(name):
    return ''.join('_' + letter.lower() if letter.isupper() else letter for letter in name).lstrip('_')


def _plain(value):
    if isinstance(value, dict):
        return {key: _plain(value[key]) for key in sorted(value)}
    if isinstance(value, list):
        return [_plain(row) for row in value]
    if isinstance(value, float):
        return None if value != value else int(value) if value.is_integer() else value
    return value


def read_table(blob):
    """The records of a .d2o file, a missing number being null and a whole one losing its point."""
    handle, path = tempfile.mkstemp(suffix='.d2o')
    try:
        with os.fdopen(handle, 'wb') as table:
            table.write(blob)
        return _plain(d2o.load_rows(path))
    finally:
        os.remove(path)


def read_texts(blob):
    """{text id: text} of a .d2i file."""
    def string(offset):
        length = struct.unpack_from('>H', blob, offset)[0]
        return blob[offset + 2:offset + 2 + length].decode('utf-8')

    position = struct.unpack_from('>i', blob, 0)[0]
    end = position + 4 + struct.unpack_from('>i', blob, position)[0]
    position += 4
    texts = {}
    while position < end:
        text_id, has_plain, offset = struct.unpack_from('>i?i', blob, position)
        position += 13 if has_plain else 9
        texts[text_id] = string(offset)
    return texts


def _save(path, data):
    part = path.with_name(path.name + '.part')
    with open(part, 'w', encoding='utf-8', newline='\n') as handle:
        json.dump(data, handle, ensure_ascii=False, separators=(',', ':'))
    os.replace(part, path)


def _save_icons(folder, fetch, name=ITEM_ICONS):
    folder.mkdir(parents=True, exist_ok=True)
    read = set()
    while name:
        if name in read:
            raise ValueError('%s is named again by a later archive' % name)
        read.add(name)
        archive = cytrus_cdn.inside(folder, PurePosixPath(name).name)
        archive.write_bytes(fetch(name))
        content, properties, entries = store_dofus2_spell_icons.read_d2p(archive)
        archive.unlink()
        for icon, (offset, size) in entries.items():
            if not icon.endswith('.png'):
                continue
            path = cytrus_cdn.inside(folder, icon)
            if not path.exists():
                part = path.with_name(path.name + '.part')
                part.write_bytes(content[offset:offset + size])
                os.replace(part, path)
        name = str(PurePosixPath(name).parent / properties['link']) if properties.get('link') else None


def client_files():
    """The names, in the client, of the files extract() starts from."""
    return (['data/common/%s.d2o' % table for table in TABLES]
            + ['data/i18n/i18n_%s.d2i' % lang for lang in LANGUAGES] + [ITEM_ICONS, MONSTER_ICONS])


def extract(version, out, icons=True, download_manifest=cytrus_cdn.download_manifest, fetch_file=cytrus_cdn.fetch_file):
    manifest = download_manifest(GAME_VERSION, cytrus_cdn.DOFUS_BUILD % version)
    out.mkdir(parents=True, exist_ok=True)

    def fetch(name):
        entry = cytrus_cdn.find_file(manifest, name)
        if entry is None:
            raise SystemExit('%s: not in the manifest of %s' % (name, version))
        print('%s: %.1f MB' % (name, entry['size'] / 1e6), flush=True)
        return fetch_file(entry)

    for table in TABLES:
        _save(out / ('%s.json' % _snake(table)), read_table(fetch('data/common/%s.d2o' % table)))
    for lang in LANGUAGES:
        _save(out / ('%s.json' % lang), {'texts': read_texts(fetch('data/i18n/i18n_%s.d2i' % lang))})
    if icons:
        _save_icons(out / 'img' / 'item', fetch)
        _save_icons(out / 'img' / 'monster', fetch, MONSTER_ICONS)
    for name, rows in client_items.map_release(out).items():
        _save(out / name, rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--version', required=True, help='Client version, such as 2.73.3.14')
    parser.add_argument('--out', required=True, type=Path, help='itemscraper/raw/<version>')
    parser.add_argument('--no-icons', action='store_true', help='Leave the item and monster icons out')
    args = parser.parse_args(argv)
    extract(args.version, args.out, icons=not args.no_icons)
    print('%s is complete' % args.out)


if __name__ == '__main__':
    main()
