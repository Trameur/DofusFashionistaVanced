"""The raw files of a Dofus 3 or Beta version, read from the files Ankama serves to its launcher.

    python itemscraper/client_data.py --game-version beta --version 3.8.8.17 --out itemscraper/raw/3.8.8.17

Writes the layout that --local-raw of update_data.py and update_data_beta.py reads. A file whose client
file has not changed since the last run is kept.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import posixpath
import re
import struct
import sys
import tarfile
import warnings
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client_items  # noqa: E402
import cytrus_cdn  # noqa: E402

GAME_VERSIONS = ('dofus3', 'beta')
STAMP = 'client_files.json'
UNITY_VERSION = '6000.0.0f1'
UNITY_MISSING = ('Reading the Dofus 3 client needs the UnityPy package, which is not installed for %s: '
                 'run "py -m pip install UnityPy", then start again.' % sys.executable)
CONTENT = 'Dofus_Data/StreamingAssets/Content/'
TABLE_FILE = CONTENT + 'Data/data_assets_%sdataroot.asset.bundle'
TEXT_FILE = CONTENT + 'I18n/%s.bin'
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
TABLES = {
    'bomb_spells.json': 'spellbombs',
    'breeds.json': 'breeds',
    'characteristics.json': 'characteristics',
    'companion_spells.json': 'companionspells',
    'custom_breed_spells.json': 'custommodebreedspells',
    'effects.json': 'effects',
    'forgettable_spells.json': 'forgettablespells',
    'item_sets.json': 'itemsets',
    'item_types.json': 'itemtypes',
    'items.json': 'items',
    'jobs.json': 'jobs',
    'monsters.json': 'monsters',
    'mounts.json': 'mounts',
    'recipes.json': 'recipes',
    'skills.json': 'skills',
    'spell_levels.json': 'spelllevels',
    'spell_pairs.json': 'spellpairs',
    'spell_scripts.json': 'spellscripts',
    'spell_states.json': 'spellstates',
    'spell_types.json': 'spelltypes',
    'spell_variants.json': 'spellvariants',
    'spells.json': 'spells',
    'subareas.json': 'subareas',
}
SPELL_ARCHIVES = {
    'spell_images_48.tar.gz': ('Picto/Spells/spell_assets_1x.bundle', 'data/img/spell/1x/%s-48.png'),
    'spell_images_96.tar.gz': ('Picto/Spells/spell_assets_2x.bundle', 'data/img/spell/2x/%s-96.png'),
}
ICON_FOLDERS = {
    'img/item/1x': 'Picto/Items/item_assets_1x.bundle',
    'img/item/2x': 'Picto/Items/item_assets_2x.bundle',
    'img/monster/2x': 'Picto/Monsters/monster_assets_2x.bundle',
}
UNPRINTED = re.compile('[\t\x7f-\x9f\ufeff]')


def unity():
    try:
        import UnityPy
    except ImportError:
        raise SystemExit(UNITY_MISSING) from None
    return UnityPy


def load(blob):
    UnityPy = unity()
    UnityPy.config.FALLBACK_UNITY_VERSION = UNITY_VERSION
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return UnityPy.load(blob)


def _number(value, is_double):
    """The shortest decimal that reads back as the stored number, an int when it is whole."""
    if not is_double:
        for digits in range(1, 10):
            short = float('%.*g' % (digits, value))
            if struct.unpack('<f', struct.pack('<f', short))[0] == value:
                value = short
                break
    return int(value) if value.is_integer() else value


def _wrap(value, doubles, name=None):
    if isinstance(value, dict):
        return {key: _wrap(value[key], doubles, key) for key in sorted(value)}
    if isinstance(value, (list, tuple)):
        return {'Array': [_wrap(row, doubles) for row in value]}
    if isinstance(value, float):
        return _number(value, name in doubles)
    return value


def _double_fields(serialized):
    return {node.m_Name for ref_type in serialized.ref_types or () for node in ref_type.node.traverse()
            if node.m_Type == 'double'}


def read_table(blob):
    """The table of a data bundle, in the layout every script under itemscraper reads."""
    roots = [obj for obj in load(blob).objects if obj.type.name == 'MonoBehaviour']
    if len(roots) != 1:
        raise ValueError('a data bundle holds one table, this one %d' % len(roots))
    root = roots[0].read_typetree()
    references = root.pop('references')
    doubles = _double_fields(roots[0].assets_file)
    table = _wrap(root, doubles)
    table['references'] = {'RefIds': [_wrap({key: row[key] for key in ('data', 'rid', 'type')}, doubles)
                                      for row in references['RefIds']],
                           'version': references['version']}
    return table


def _escaped(text):
    for character in '&<>\u2028\u2029':
        text = text.replace(character, '\\u%04x' % ord(character))
    return text


def table_text(table):
    return _escaped(json.dumps(table, ensure_ascii=False, separators=(',', ':')))


def _string(blob, offset):
    length = shift = 0
    while True:
        byte = blob[offset]
        offset += 1
        length |= (byte & 0x7f) << shift
        if byte < 0x80:
            return blob[offset:offset + length].decode('utf-8')
        shift += 7


def read_texts(blob):
    """{text id: text} of a language file: a version byte, a language, the index, then the strings."""
    if blob[0] != 2:
        raise ValueError('language file of format %d, only 2 is known' % blob[0])
    count = struct.unpack_from('<I', blob, 3)[0]
    index = struct.unpack_from('<%dI' % (2 * count), blob, 7)
    return {text_id: _string(blob, offset) for text_id, offset in zip(index[::2], index[1::2])}


def texts_text(texts):
    """The language file every script reads: plain spaces for the unbreakable ones, no control character."""
    entries = {str(text_id): UNPRINTED.sub('', texts[text_id].replace('\xa0', ' '))
               for text_id in sorted(texts, key=str)}
    return _escaped(json.dumps({'entries': entries}, ensure_ascii=False, indent=2))


def read_icons(blob):
    """(name, png) for each picture of an icon bundle."""
    for path, obj in load(blob).container.items():
        if obj.type.name != 'Texture2D':
            continue
        png = io.BytesIO()
        obj.read().image.save(png, 'PNG')
        yield posixpath.splitext(posixpath.basename(path))[0], png.getvalue()


def _save(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + '.part')
    partial.write_bytes(content if isinstance(content, bytes) else content.encode('utf-8'))
    os.replace(partial, path)


def _save_archive(path, icons, member):
    packed = io.BytesIO()
    with tarfile.open(fileobj=packed, mode='w:gz') as archive:
        for name, png in icons:
            info = tarfile.TarInfo(member % name)
            info.size = len(png)
            archive.addfile(info, io.BytesIO(png))
    _save(path, packed.getvalue())


def _save_icons(folder, icons):
    for name, png in icons:
        _save(cytrus_cdn.inside(folder, '%s.png' % name), png)


def _sources(icons):
    """(file or folder written, client file, how its bytes are saved)."""
    for name, stem in TABLES.items():
        yield name, TABLE_FILE % stem, lambda path, blob: _save(path, table_text(read_table(blob)))
    for language in LANGUAGES:
        yield '%s.json' % language, TEXT_FILE % language, lambda path, blob: _save(path, texts_text(read_texts(blob)))
    for name, (bundle, member) in SPELL_ARCHIVES.items():
        yield name, CONTENT + bundle, lambda path, blob, member=member: _save_archive(path, read_icons(blob), member)
    if icons:
        for name, bundle in ICON_FOLDERS.items():
            yield name, CONTENT + bundle, lambda path, blob: _save_icons(path, read_icons(blob))


def client_files():
    """The names, in the client, of every file extract() reads."""
    return [client_file for _name, client_file, _save_as in _sources(True)]


def extract(game_version, version, out, icons=True, download_manifest=cytrus_cdn.download_manifest,
            fetch_file=cytrus_cdn.fetch_file):
    """The names written in `out`, the unchanged ones left alone."""
    unity()
    stamp_path = out / STAMP
    stamp = json.loads(stamp_path.read_text(encoding='utf-8')) if stamp_path.is_file() else {}
    manifest = download_manifest(game_version, cytrus_cdn.DOFUS_BUILD % version)
    written = []
    for name, client_file, save in _sources(icons):
        entry = cytrus_cdn.find_file(manifest, client_file)
        if entry is None:
            raise SystemExit('%s %s has no %s' % (game_version, version, client_file))
        if stamp.get(name) == entry['hash'] and (out / name).exists():
            continue
        save(out / name, fetch_file(entry, timeout=600))
        stamp[name] = entry['hash']
        _save(stamp_path, json.dumps(stamp, indent=2, sort_keys=True))
        written.append(name)
        print('%s: %.1f MB read' % (name, entry['size'] / 1e6), flush=True)
    for name, rows in client_items.map_release(out).items():
        _save(out / name, json.dumps(rows, ensure_ascii=False, separators=(',', ':')))
    return written


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--game-version', required=True, choices=GAME_VERSIONS)
    parser.add_argument('--version', required=True, help='Client version, such as 3.8.4.9')
    parser.add_argument('--out', required=True, type=Path, help='itemscraper/raw/<version>')
    parser.add_argument('--no-icons', action='store_true', help='Leave the item and monster icons out')
    args = parser.parse_args(argv)
    written = extract(args.game_version, args.version, args.out, icons=not args.no_icons)
    print('%d client files read, %s is complete' % (len(written), args.out))


if __name__ == '__main__':
    main()
