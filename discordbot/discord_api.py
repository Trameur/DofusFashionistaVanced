"""Discord REST API client."""
from __future__ import annotations

import os
import re
import time

import requests

API = 'https://discord.com/api/v10'

#: Discord sends Retry-After in seconds.
_MAX_WAIT = 30.0
_MAX_TRIES = 5


class MissingToken(RuntimeError):
    """The bot token is missing from the environment."""


def _load_dotenv(path):
    if not os.path.exists(path):
        return
    with open(path, encoding='utf-8', errors='replace') as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            key, _, value = line.partition('=')
            key = key.strip()
            if key and key not in os.environ:
                os.environ[key] = value.strip().strip('"').strip("'")


def session(repo_root=None):
    """Return an authenticated session or raise MissingToken."""
    root = repo_root or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    _load_dotenv(os.path.join(root, '.env'))
    token = os.environ.get('DISCORD_BOT_TOKEN', '').strip()
    if not token:
        raise MissingToken(
            'DISCORD_BOT_TOKEN is not set. Put it in %s, one line: '
            'DISCORD_BOT_TOKEN=... (that file is gitignored).'
            % os.path.join(root, '.env'))
    made = requests.Session()
    made.headers.update({
        'Authorization': 'Bot %s' % token,
        'User-Agent': 'DofusFashionista (https://dofusfashionista.gg, 1.0)',
    })
    return made


def _scrub(text):
    return re.sub(r'(?i)bot\s+[\w.-]{20,}', 'Bot <redacted>', str(text))


def get(made, path, **params):
    """Return decoded JSON from a GET request."""
    for essai in range(_MAX_TRIES):
        answer = made.get(API + path, params=params or None, timeout=30)
        if answer.status_code == 429:
            wait = min(float(answer.headers.get('Retry-After', 1) or 1), _MAX_WAIT)
            time.sleep(wait)
            continue
        if answer.status_code == 403:
            raise PermissionError(
                'Discord refused %s. The bot is probably missing "View Channel" '
                'or "Read Message History" on it.' % path)
        if not answer.ok:
            raise RuntimeError('%s -> %s %s' % (
                path, answer.status_code, _scrub(answer.text[:300])))
        return answer.json()
    raise RuntimeError('%s: still rate limited after %d tries' % (path, _MAX_TRIES))


def write(made, methode, path, **corps):
    """Return the HTTP response, including the last 429 if retries run out."""
    for _essai in range(_MAX_TRIES):
        answer = made.request(methode, API + path,
                              json=corps or None, timeout=30)
        if answer.status_code == 429:
            wait = min(float(answer.headers.get('Retry-After', 1) or 1), _MAX_WAIT)
            time.sleep(wait)
            continue
        time.sleep(0.6)
        return answer
    return answer


def channels(made, guild_id):
    """Map text and announcement channel names to IDs."""
    found = get(made, '/guilds/%s/channels' % guild_id)
    # Discord uses type 0 for text and type 5 for announcements.
    return {c['name']: c['id'] for c in found if c.get('type') in (0, 5)}


def history(made, channel_id, limit=None):
    """Return channel messages oldest first."""
    collected = []
    before = None
    while True:
        params = {'limit': 100}
        if before:
            params['before'] = before
        batch = get(made, '/channels/%s/messages' % channel_id, **params)
        if not batch:
            break
        collected.extend(batch)
        before = batch[-1]['id']
        if limit and len(collected) >= limit:
            break
        if len(batch) < 100:
            break
    collected.reverse()
    return collected[:limit] if limit else collected


def members(made, guild_id):
    """Return guild members. Requires the Server Members intent."""
    collected = []
    after = '0'
    while True:
        batch = get(made, '/guilds/%s/members' % guild_id, limit=1000, after=after)
        if not batch:
            break
        collected.extend(batch)
        after = batch[-1]['user']['id']
        if len(batch) < 1000:
            break
    return collected
