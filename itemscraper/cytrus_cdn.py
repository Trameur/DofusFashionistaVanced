#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Download single files from Ankama's game CDN (cytrus), no auth needed.

    python itemscraper/cytrus_cdn.py --list Characters/Skins
    python itemscraper/cytrus_cdn.py --fetch Dofus_Data/StreamingAssets/Content/Data/data_assets_itemsdataroot.asset.bundle

Files are content addressed: the manifest lists chunks, chunks live in bundles,
and the CDN answers range requests, so a file costs its own size and not the
game's. Manifest schema comes from dofusdude/ankabuffer (GPL-3.0):

    Chunk    { hash:[ubyte], size:long, offset:long, done:bool }
    File     { name:string, size:long, hash:[ubyte], chunks:[Chunk], ... }
    Bundle   { hash:[ubyte], chunks:[Chunk] }
    Fragment { name:string, files:[File], bundles:[Bundle] }
    Manifest { fragments:[Fragment] }
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import re
import struct
import urllib.request
from pathlib import Path

CDN = 'https://cytrus.cdn.ankama.com'
VERSIONS_URL = '%s/cytrus.json' % CDN

# (game, release) as Ankama names them. Retro is a game of its own, on main and beta.
RELEASES = {
    'dofus3': ('dofus', 'dofus3'),
    'beta': ('dofus', 'beta'),
    'dofus2': ('dofus', 'main'),
    'retro': ('retro', 'main'),
    'retrobeta': ('retro', 'beta'),
    'wakfu': ('wakfu', 'main'),
}


class _Table:

    def __init__(self, buf, pos):
        self.buf = buf
        self.pos = pos
        self.vtable = pos - struct.unpack_from('<i', buf, pos)[0]
        self.vtable_size = struct.unpack_from('<H', buf, self.vtable)[0]

    def _offset(self, field):
        slot = self.vtable + 4 + 2 * field
        if slot - self.vtable >= self.vtable_size:
            return 0
        return struct.unpack_from('<H', self.buf, slot)[0]

    def _vector(self, field):
        off = self._offset(field)
        if not off:
            return None, 0
        pos = self.pos + off
        start = pos + struct.unpack_from('<I', self.buf, pos)[0]
        return start + 4, struct.unpack_from('<I', self.buf, start)[0]

    def string(self, field):
        start, length = self._vector(field)
        return self.buf[start:start + length].decode('utf-8') if start else ''

    def hash(self, field):
        start, length = self._vector(field)
        return self.buf[start:start + length].hex() if start else ''

    def int64(self, field):
        off = self._offset(field)
        return struct.unpack_from('<q', self.buf, self.pos + off)[0] if off else 0

    def tables(self, field):
        start, count = self._vector(field)
        if not start:
            return
        for i in range(count):
            element = start + 4 * i
            yield _Table(self.buf,
                         element + struct.unpack_from('<I', self.buf, element)[0])


def _chunks_of(table, field):
    for chunk in table.tables(field):
        yield {'hash': chunk.hash(0), 'size': chunk.int64(1), 'offset': chunk.int64(2)}


def _root(manifest):
    return _Table(manifest, struct.unpack_from('<I', manifest, 0)[0])


# How the catalogue names a Dofus client: 6.0_3.8.4.9
DOFUS_BUILD = '6.0_%s'


def get_version(game_version, platform='windows'):
    game, release = RELEASES[game_version]
    with urllib.request.urlopen(VERSIONS_URL, timeout=60) as resp:
        catalog = json.load(resp)
    return catalog['games'][game]['platforms'][platform][release]


def download_manifest(game_version, version=None, platform='windows'):
    game, release = RELEASES[game_version]
    version = version or get_version(game_version, platform)
    url = '%s/%s/releases/%s/%s/%s.manifest' % (CDN, game, release, platform, version)
    with urllib.request.urlopen(url, timeout=600) as resp:
        return resp.read()


def iter_files(manifest):
    for fragment in _root(manifest).tables(0):
        fragment_name = fragment.string(0)
        for entry in fragment.tables(1):
            yield fragment_name, entry.string(0)


def iter_entries(manifest):
    """(fragment, name, size, hash) for every file, in one pass.

    find_file walks the whole fragment table per name it is asked about, so
    asking it for N files costs N walks. Reading all 9428 Retro clips this way
    is eight times cheaper than nine find_file calls, on a manifest already in
    memory. Use this whenever the question is about a SET of files.
    """
    for fragment in _root(manifest).tables(0):
        fragment_name = fragment.string(0)
        for entry in fragment.tables(1):
            yield fragment_name, entry.string(0), entry.int64(1), entry.hash(2)


def find_file(manifest, wanted_name):
    for fragment in _root(manifest).tables(0):
        found = None
        for entry in fragment.tables(1):
            if entry.string(0) == wanted_name:
                found = {'name': wanted_name, 'size': entry.int64(1),
                         'hash': entry.hash(2), 'chunks': list(_chunks_of(entry, 3)),
                         'fragment': fragment.string(0)}
                break
        if found is None:
            continue
        # Small files have no chunks and sit under their own hash.
        needed = {c['hash'] for c in found['chunks']} or {found['hash']}
        placement = {}
        for bundle in fragment.tables(2):
            bundle_hash = bundle.hash(0)
            for chunk in _chunks_of(bundle, 1):
                if chunk['hash'] in needed:
                    placement[chunk['hash']] = (bundle_hash, chunk['offset'], chunk['size'])
        missing = needed - set(placement)
        if missing:
            raise LookupError('%s: %d chunk(s) in no bundle' % (wanted_name, len(missing)))
        found['placement'] = placement
        return found
    return None


def fetch_file(entry, timeout=180, game='dofus'):
    pieces = entry['chunks'] or [{'hash': entry['hash'], 'offset': 0, 'size': entry['size']}]
    out = bytearray(entry['size'])
    for chunk in pieces:
        bundle_hash, offset, size = entry['placement'][chunk['hash']]
        url = '%s/%s/bundles/%s/%s' % (CDN, game, bundle_hash[:2], bundle_hash)
        request = urllib.request.Request(
            url, headers={'Range': 'bytes=%d-%d' % (offset, offset + size - 1)})
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            piece = resp.read(size + 1)
        if hashlib.sha1(piece).hexdigest() != chunk['hash']:
            raise ValueError('chunk %s does not match its hash' % chunk['hash'])
        out[chunk['offset']:chunk['offset'] + chunk['size']] = piece
    blob = bytes(out)
    if hashlib.sha1(blob).hexdigest() != entry['hash']:
        raise ValueError('%s does not match its hash' % entry['name'])
    return blob


def _runs(entry):
    """[(bundle, [(bundle offset, size, chunk hash)])]: the distinct chunks of a file, in
    runs that sit side by side in one bundle, so a run is one range request."""
    by_bundle = collections.defaultdict(set)
    for chunk in entry['chunks']:
        bundle_hash, offset, size = entry['placement'][chunk['hash']]
        by_bundle[bundle_hash].add((offset, size, chunk['hash']))
    runs = []
    for bundle_hash, chunks in sorted(by_bundle.items()):
        run = []
        for chunk in sorted(chunks):
            if run and run[-1][0] + run[-1][1] != chunk[0]:
                runs.append((bundle_hash, run))
                run = []
            run.append(chunk)
        runs.append((bundle_hash, run))
    return runs


def _read_exactly(resp, size):
    pieces = []
    while size:
        piece = resp.read(min(size, 1 << 20))
        if not piece:
            raise ValueError('the bundle ended inside a chunk')
        pieces.append(piece)
        size -= len(piece)
    return b''.join(pieces)


def fetch_file_to(entry, path, timeout=180, game='dofus'):
    """Write a chunked file to `path` without holding it in memory.

    One range request per run of chunks that sit side by side in a bundle. Every chunk
    and the whole file are checked against their sha1; the file appears under its name
    only when both match, and nothing is left behind otherwise.
    """
    part = str(path) + '.part'
    offsets = collections.defaultdict(list)
    for chunk in entry['chunks']:
        offsets[chunk['hash']].append(chunk['offset'])
    try:
        with open(part, 'wb') as out:
            out.truncate(entry['size'])
            for bundle_hash, run in _runs(entry):
                url = '%s/%s/bundles/%s/%s' % (CDN, game, bundle_hash[:2], bundle_hash)
                start = run[0][0]
                end = run[-1][0] + run[-1][1] - 1
                request = urllib.request.Request(
                    url, headers={'Range': 'bytes=%d-%d' % (start, end)})
                with urllib.request.urlopen(request, timeout=timeout) as resp:
                    for _offset, size, chunk_hash in run:
                        piece = _read_exactly(resp, size)
                        if hashlib.sha1(piece).hexdigest() != chunk_hash:
                            raise ValueError('chunk %s does not match its hash' % chunk_hash)
                        for position in offsets[chunk_hash]:
                            out.seek(position)
                            out.write(piece)
        digest = hashlib.sha1()
        with open(part, 'rb') as written:
            for block in iter(lambda: written.read(1 << 20), b''):
                digest.update(block)
        if digest.hexdigest() != entry['hash']:
            raise ValueError('%s does not match its hash' % entry['name'])
        os.replace(part, path)
    except BaseException:
        if os.path.exists(part):
            os.remove(part)
        raise


def inside(folder, name):
    """The path of name in folder; a name that leads anywhere else is refused."""
    path = Path(os.path.abspath(os.path.join(folder, name)))
    if path.parent != Path(os.path.abspath(folder)):
        raise ValueError('%r is not a file name of %s' % (name, folder))
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game-version', default='dofus3', choices=sorted(RELEASES))
    parser.add_argument('--manifest', help='reuse a manifest already on disk')
    parser.add_argument('--list', metavar='PATTERN', help='file names matching this regex')
    parser.add_argument('--fetch', metavar='NAME', help='download one file by exact name')
    parser.add_argument('--dest', default='.')
    args = parser.parse_args()

    if args.manifest and os.path.exists(args.manifest):
        manifest = open(args.manifest, 'rb').read()
    else:
        manifest = download_manifest(args.game_version)
        if args.manifest:
            open(args.manifest, 'wb').write(manifest)

    if args.list:
        pattern = re.compile(args.list)
        for fragment_name, name in iter_files(manifest):
            if pattern.search(name):
                print('%-12s %s' % (fragment_name, name))

    if args.fetch:
        entry = find_file(manifest, args.fetch)
        if entry is None:
            raise SystemExit('%s: not in the manifest' % args.fetch)
        blob = fetch_file(entry)
        out_path = os.path.join(args.dest, os.path.basename(args.fetch))
        open(out_path, 'wb').write(blob)
        print('%s -> %s (%d bytes, hash verified)' % (args.fetch, out_path, len(blob)))


if __name__ == '__main__':
    main()
