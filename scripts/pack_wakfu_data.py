# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Packs the Wakfu files update_data_wakfu.py generates, which git does not hold, for the server.

Usage, on the owner's computer: py scripts/pack_wakfu_data.py --out FOLDER
It writes wakfu_data_<data version>_<date>.tar.gz and its .sha256;
scripts/install_wakfu_data.sh checks and installs them. Their licence keeps them out of git.
"""

import argparse
import hashlib
import io
import subprocess
import sys
import tarfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE = 'fashionistapulp/fashionistapulp'
STATIC = 'fashionsite/chardata/static/chardata'
FILES = (ENGINE + '/items_wakfu.db', ENGINE + '/wakfu_special_items.py')
#: The folder of pictures each page family reads, <name>/wakfu/
PICTURES = ('abilities', 'classes', 'elements', 'items', 'monsters', 'rarity', 'sidekicks',
            'spells', 'states')


def in_git():
    paths = list(FILES) + ['%s/%s/wakfu' % (STATIC, name) for name in PICTURES]
    listed = subprocess.run(['git', '-C', str(ROOT), 'ls-files', '--'] + paths,
                            capture_output=True, text=True, check=True)
    return listed.stdout.split()


def collect():
    """The relative paths to pack; SystemExit when one is missing, tracked or of another shape."""
    sys.path.insert(0, str(ROOT / 'fashionistapulp'))
    from fashionistapulp.wakfu_data import problems, read_database
    wrong = problems(str(ROOT / FILES[0]))
    folders = {path.parent.name for path in (ROOT / STATIC).glob('*/wakfu') if path.is_dir()}
    wrong += ['no pictures in %s/%s/wakfu' % (STATIC, name)
              for name in PICTURES if name not in folders]
    wrong += ['%s/%s/wakfu is not in PICTURES' % (STATIC, name)
              for name in sorted(folders - set(PICTURES))]
    wrong += ['%s is in git' % path for path in in_git()[:5]]
    if (ROOT / (FILES[0] + '-journal')).exists():
        wrong.append('items_wakfu.db is being written')
    if wrong:
        raise SystemExit('ERROR: nothing was packed.\n  ' + '\n  '.join(wrong))
    paths = list(FILES)
    for name in PICTURES:
        found = sorted(path.relative_to(ROOT).as_posix()
                       for path in (ROOT / STATIC / name / 'wakfu').rglob('*') if path.is_file())
        if not found:
            raise SystemExit('ERROR: %s/%s/wakfu is empty.' % (STATIC, name))
        print('%6d files  %s/%s/wakfu' % (len(found), STATIC, name))
        paths += found
    return paths, read_database(str(ROOT / FILES[0]))[0]


def pack(out):
    out = Path(out).resolve()
    if out == ROOT or ROOT in out.parents:
        raise SystemExit('ERROR: --out is inside the repository, where git could take the pack.')
    paths, version = collect()
    # Read once, so the sums are those of the very bytes packed
    with ThreadPoolExecutor(32) as pool:
        bodies = dict(zip(paths, pool.map(lambda path: (ROOT / path).read_bytes(), paths)))
    sums = ''.join('%s  %s\n' % (hashlib.sha256(body).hexdigest(), path)
                   for path, body in bodies.items())
    out.mkdir(parents=True, exist_ok=True)
    target = out / ('wakfu_data_%s_%s.tar.gz' % (version, time.strftime('%Y%m%d_%H%M%S')))
    partial = target.with_name(target.name + '.partial')
    with tarfile.open(partial, 'w:gz', compresslevel=6) as archive:
        for path, body in {'SHA256SUMS': sums.encode('utf-8'),
                           'DATA_VERSION': (version + '\n').encode('utf-8'), **bodies}.items():
            info = tarfile.TarInfo(path)
            info.size, info.mtime = len(body), int(time.time())
            archive.addfile(info, io.BytesIO(body))
    partial.replace(target)
    target.with_name(target.name + '.sha256').write_bytes(('%s  %s\n' % (
        hashlib.sha256(target.read_bytes()).hexdigest(), target.name)).encode('utf-8'))
    print('packed %d files, %.0f MB, data version %s'
          % (len(paths), sum(map(len, bodies.values())) / 1e6, version))
    print('%s (%.0f MB)' % (target, target.stat().st_size / 1e6))
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--out', required=True, help='folder outside the repository')
    pack(parser.parse_args().out)


if __name__ == '__main__':
    main()
