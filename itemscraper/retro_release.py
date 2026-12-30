# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Which Retro client release a step reads, and the version key that names its folders."""
import sys
from pathlib import Path

ITEMSCRAPER = Path(__file__).resolve().parent
ROOT = ITEMSCRAPER.parent
DATA = ROOT / 'fashionistapulp' / 'fashionistapulp'
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))
STATIC = ROOT / 'fashionsite' / 'chardata' / 'static' / 'chardata'
STATICFILES = ROOT / 'fashionsite' / 'staticfiles' / 'chardata'

MAIN = 'main'
BETA = 'beta'
RELEASES = (MAIN, BETA)
VERSION_KEYS = {MAIN: 'retro', BETA: 'retrobeta'}
NOTICE = '[%s]' % VERSION_KEYS[BETA]


def get_game_version(key):
    # Imported on call: the caller's sys.path decides which package the name fashionistapulp binds.
    try:
        from fashionistapulp.game_versions import get_game_version as lookup
    except ImportError:
        from fashionistapulp.fashionistapulp.game_versions import get_game_version as lookup
    return lookup(key)


def add_release_argument(parser):
    parser.add_argument('--release', choices=RELEASES, default=MAIN,
                        help='Retro client release to read: main (default) or beta')


def version_key(release=MAIN):
    """The registry key of a release, which is also its cytrus_cdn.RELEASES key."""
    return VERSION_KEYS[release]


def release_of(game_version):
    for release, key in VERSION_KEYS.items():
        if key == game_version:
            return release
    return None


def is_beta(release):
    return release == BETA


def raw_dir(release=MAIN):
    return ITEMSCRAPER / ('%s_raw' % version_key(release))


def work_dir(release=MAIN):
    return ITEMSCRAPER / version_key(release)


def dump_path(release=MAIN):
    return DATA / get_game_version(version_key(release)).dump_file


def db_path(release=MAIN):
    return DATA / get_game_version(version_key(release)).db_file


def static_dir(kind, release=MAIN):
    return STATIC / kind / version_key(release)


def notice(text):
    """The pipeline copies notice lines into its beta report."""
    print('%s %s' % (NOTICE, text), flush=True)
