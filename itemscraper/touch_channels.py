# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The two Dofus Touch data channels, login (live) and early (Ankama's test server), and where each one's files go."""

from __future__ import annotations

import json
import os
import sys

import requests

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(CURRENT_DIR)

DEFAULT_CHANNEL = 'login'
CHANNELS = ('login', 'early')
USER_AGENT = 'Dofus/2 CFNetwork'

_HOSTS = {
    'login': 'https://dt-proxy-production-login.ankama-games.com',
    'early': 'https://dt-proxy-production-early.ankama-games.com',
}
_GAME_VERSIONS = {'login': 'touch', 'early': 'touchbeta'}


def check(channel):
    if channel not in _HOSTS:
        raise ValueError('unknown Touch channel %r, expected one of %s'
                         % (channel, ', '.join(CHANNELS)))
    return channel


def host(channel=DEFAULT_CHANNEL):
    """The proxy host is also the data host when the config names none."""
    return _HOSTS[check(channel)]


def config_url(channel=DEFAULT_CHANNEL):
    return host(channel) + '/config.json'


def fallback_data_url(channel=DEFAULT_CHANNEL):
    return host(channel)


def game_version(channel=DEFAULT_CHANNEL):
    return _GAME_VERSIONS[check(channel)]


def channel_of(game_version):
    for channel, key in _GAME_VERSIONS.items():
        if key == game_version:
            return channel
    return None


def raw_dir(channel=DEFAULT_CHANNEL):
    return os.path.join(CURRENT_DIR, game_version(channel) + '_raw')


def work_dir(channel=DEFAULT_CHANNEL):
    return os.path.join(CURRENT_DIR, game_version(channel))


def dump_path(channel=DEFAULT_CHANNEL):
    return os.path.join(ROOT, 'fashionistapulp', 'fashionistapulp',
                        'item_db_dumped_%s.dump' % game_version(channel))


def check_count(cursor, channel, counts_path, table):
    if not counts_path:
        return
    with open(counts_path, encoding='utf-8') as handle:
        before = json.load(handle)[table]
    after = cursor.execute('SELECT COUNT(*) FROM ' + table).fetchone()[0]
    if after * 10 < before * 9:
        raise ValueError(f"warning: {dump_path(channel)}: {table} fell from {before} rows to {after}")


def static_subdir(channel=DEFAULT_CHANNEL):
    return game_version(channel)


def add_channel_argument(parser):
    parser.add_argument('--channel', choices=CHANNELS, default=DEFAULT_CHANNEL,
                        help='Touch data channel: login (live, default) or early '
                             '(the test server, written under touchbeta_raw)')


def read_config(channel=DEFAULT_CHANNEL, lang='fr', timeout=30):
    resp = requests.get('%s?lang=%s' % (config_url(channel), lang),
                        headers={'User-Agent': USER_AGENT}, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def data_url(channel=DEFAULT_CHANNEL, lang='fr'):
    try:
        found = read_config(channel, lang).get('dataUrl')
        if found:
            return found.rstrip('/')
        print('  ! config.json had no dataUrl; using fallback', file=sys.stderr)
    except Exception as exc:
        print('  ! could not read config.json (%s); using fallback' % exc, file=sys.stderr)
    return fallback_data_url(channel)


def assets_url(channel=DEFAULT_CHANNEL, fallback=''):
    try:
        found = read_config(channel).get('assetsUrl')
    except Exception:
        found = None
    return (found or fallback).rstrip('/')


def served_languages(channel=DEFAULT_CHANNEL, lang='fr'):
    try:
        served = read_config(channel, lang).get('serverLanguages')
        return set(served) if served else set()
    except Exception as exc:
        print('  ! could not read serverLanguages (%s); keeping every language' % exc,
              file=sys.stderr)
        return set()
