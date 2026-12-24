import json
import logging
import re
from functools import partial

from django.core.cache import cache

from fashionistapulp.game_versions import (
    GAME_VERSIONS, is_beta, main_game, prefixed_reader_versions, switcher_games, switcher_order, version_keys)

from chardata.served_versions import enabled_experimental_versions

logger = logging.getLogger(__name__)


def site_stats(request):
    # Shared by every process through SiteSetting, see chardata/site_stats.py
    from chardata import site_stats as shared
    stats = cache.get(shared.CACHE_KEY)
    if stats is None:
        try:
            stats = shared.for_template(shared.raw_stats(), listed_game_versions())
        except Exception:
            logger.warning('the site stats could not be read', exc_info=True)
            return {}
        cache.set(shared.CACHE_KEY, stats, shared.CACHE_SECONDS)
    return stats


ACTIVE_GAME_VERSIONS = [(key, GAME_VERSIONS[key].label)
                        for key in switcher_order()]

_GAME_VERSION_LABELS = dict(ACTIVE_GAME_VERSIONS)

# Word between "Dofus" and "Fashionista" in SEO titles, empty on dofus3
_GAME_VERSION_SEO_WORDS = {key: GAME_VERSIONS[key].seo_word for key in version_keys()}

_VERSION_PREFIXES = tuple(GAME_VERSIONS[key].prefix + '/' for key in prefixed_reader_versions())


def flagged_games():
    """Games other than Dofus whose experiment flag is on: each one is a switcher group after Dofus."""
    return [key for key in enabled_experimental_versions() if not GAME_VERSIONS[key].dofus]


def switcher_versions():
    """(key, label) of the versions the header switcher lists."""
    return ACTIVE_GAME_VERSIONS + [(key, GAME_VERSIONS[key].label) for key in flagged_games()]


def _version_prefixes():
    return _VERSION_PREFIXES + tuple(GAME_VERSIONS[key].prefix + '/' for key in flagged_games())


def _version_label(gv):
    if gv in _GAME_VERSION_LABELS:
        return _GAME_VERSION_LABELS[gv]
    known = GAME_VERSIONS.get(gv)
    return known.label if known is not None and not known.dofus else 'Dofus 3'


_CHAR_ID_RE = re.compile(r'/\d+/')
# Shared build pages carry an encoded char id that _CHAR_ID_RE misses
_LINKED_PREFIXES = ('s/', 'spells_linked/', 'compare_sets/')
_VERSION_SWITCH_NUMERIC_SAFE_PREFIXES = ('encyclopedia/',)

# Entity ids differ between versions: the switcher asks the page for its links
_VERSION_SWITCH_ENTITY_RE = re.compile(
    r'^encyclopedia/(?:(?:item|resource)/[^/]+/|(?:set|monster)/)\d+')


BAND_VERSIONS = frozenset(GAME_VERSIONS)


def band_version(gv):
    return gv if gv in BAND_VERSIONS else 'dofus3'


def listed_game_versions():
    """(key, label) of the versions menus and lists name."""
    from chardata.data_versions import listed_versions
    return [(key, GAME_VERSIONS[key].label) for key in listed_versions(switcher_order())]


def switcher_groups(current=None):
    """The header switcher as groups: one per game, its main version first; the page's own version is always in."""
    from chardata.data_versions import listed_versions
    groups = []
    for main, members in switcher_games() + [(key, [key]) for key in flagged_games()]:
        members = listed_versions(members, current)
        groups.append({
            'key': main,
            'label': GAME_VERSIONS[main].label,
            'has_menu': len(members) > 1,
            'members': [switcher_member(key) for key in members],
        })
    return groups


def caught_up_note(key):
    """The live game that caught up with this beta, named with both stamps, or None."""
    from chardata.data_versions import current_data_version, live_caught_up_with
    from chardata.readable_versions import native_name
    live = live_caught_up_with(key)
    if live is None:
        return None
    return {'key': live, 'name': native_name(live), 'stamp': current_data_version(live),
            'beta_stamp': current_data_version(key)}


def switcher_member(key):
    """One version of the switcher: its pill label, its full name and its complete data stamp."""
    from chardata.data_versions import current_data_version, live_caught_up_with
    from chardata.readable_versions import native_name
    name = native_name(key) if GAME_VERSIONS[key].dofus else GAME_VERSIONS[key].label
    stamp = current_data_version(key)
    return {
        'key': key,
        'label': GAME_VERSIONS[key].label,
        'is_beta': is_beta(key),
        'name': name,
        'stamp': stamp,
        'title': '%s · %s' % (name, stamp) if stamp else name,
        'caught_up': live_caught_up_with(key) is not None,
    }


def _has_shared_builds(gv):
    from chardata.shared_builds_view import has_shared_builds
    return has_shared_builds(gv)


def game_version(request):
    # The language prefix comes before the version: /es/beta/, never /beta/es/
    from chardata.url_language import split_language_prefix
    language_prefix, path = split_language_prefix(request.path_info)
    base_path = path
    stripped = path.lstrip('/')
    gv = getattr(request, 'game_version', 'dofus3')
    for prefix in _version_prefixes():
        if stripped.startswith(prefix):
            base_path = '/' + stripped[len(prefix):]
            break
    base_stripped = base_path.lstrip('/')
    # A build exists in one game version only: fall back to home
    safe_numeric_path = base_stripped.startswith(_VERSION_SWITCH_NUMERIC_SAFE_PREFIXES)
    if (not safe_numeric_path
            and (_CHAR_ID_RE.search(base_path)
                 or base_stripped.startswith(_LINKED_PREFIXES))):
        base_path = '/'

    # URL prefix for AJAX calls.
    api_base = '' if gv == 'dofus3' else f'/{gv}'

    return {
        'current_game_version': gv,
        'current_main_version': main_game(gv),
        'current_game_version_label': _version_label(gv),
        'current_game_version_seo': _GAME_VERSION_SEO_WORDS.get(gv, ''),
        'game_band': band_version(gv),
        'caught_up_note': caught_up_note(gv),
        'active_game_versions': switcher_versions(),
        'version_switch_games': switcher_groups(gv),
        'version_switch_language_prefix': language_prefix,
        'version_switch_base_path': base_path,
        'version_switch_is_entity': bool(
            _VERSION_SWITCH_ENTITY_RE.match(base_stripped)),
        'api_base': api_base,
        # The parent of the templates several games share, when it is not chardata/base.html
        'tool_base': 'chardata/wakfu/base.html' if gv == 'wakfu' else '',
        'has_shared_builds': partial(_has_shared_builds, gv),
    }


DEFAULT_AD_CLIENT = 'ca-pub-3961330018791408'

# No ads on the funnel: /setup/, /quickstart/, /smartbuild/
AD_PATH_PREFIXES = ('/encyclopedia/', '/guides/', '/sharedbuilds/', '/s/',
                    '/forgemagie/', '/about/', '/faq/', '/support/',
                    '/license/', '/privacy/')

# Tool pages that carry ads only once their slot id is configured.
OPTIONAL_AD_PATHS = {'/solution/': 'solution', '/spells/': 'solution',
                     '/spells_linked/': 'solution'}


def _without_version(path, game_version):
    if game_version != 'dofus3' and path.startswith('/' + game_version):
        return path[len(game_version) + 1:] or '/'
    return path


AD_SETTING_KEY = 'adsense'
AD_SETTING_TTL = 30


def ad_config():
    """Ad settings: gen_config.json defaults, admin page on top, cached per worker."""
    from django.conf import settings
    config = dict(getattr(settings, 'GEN_CONFIGS', {}).get('adsense') or {})
    stored = cache.get(AD_SETTING_KEY, False)
    if stored is False:
        from chardata.models import SiteSetting
        try:
            row = SiteSetting.objects.filter(key=AD_SETTING_KEY).first()
            stored = json.loads(row.value) if row and row.value else {}
        except Exception:
            # Not ERROR: broken JSON fails every request, one admin mail per page view
            logger.warning('the stored ad setting could not be read, so no '
                           'advertising is served', exc_info=True)
            return {'enabled': False, 'read_failed': True}
        cache.set(AD_SETTING_KEY, stored, AD_SETTING_TTL)
    slots = dict(config.get('slots') or {})
    slots.update({k: v for k, v in (stored.get('slots') or {}).items() if v})
    config.update(stored)
    config['slots'] = slots
    return config


def ads(request):
    known = GAME_VERSIONS.get(getattr(request, 'game_version', 'dofus3'))
    if known is not None and not known.dofus:
        return {'ads_allowed': False, 'ads_enabled': False, 'ad_slots': {}}
    config = ad_config()
    if not config.get('enabled', True):
        return {'ads_allowed': False, 'ads_enabled': False, 'ad_slots': {}}
    client = config.get('client', DEFAULT_AD_CLIENT)
    # The language prefix sits in front of the version (/es/beta/guides/)
    from chardata.url_language import split_language_prefix
    _language_prefix, path = split_language_prefix(request.path_info)
    path = _without_version(path, getattr(request, 'game_version', 'dofus3'))
    slots = config.get('slots') or {}
    opted_in = any(path.startswith(prefix) and slots.get(key)
                   for prefix, key in OPTIONAL_AD_PATHS.items())
    allowed = bool(client) and (path == '/' or opted_in
                                or path.startswith(AD_PATH_PREFIXES))
    return {
        'ads_allowed': allowed,
        'ads_enabled': allowed and bool(slots),
        # data-ad-client on the script tag turns on AdSense auto ads
        'ad_auto': config.get('auto', True),
        'ad_client': client,
        'ad_publisher': client.replace('ca-', '', 1),
        'ad_slots': slots,
    }


def build_sites(request):
    """Which other build sites the pages may name (chardata/build_sites.py)."""
    from chardata import build_sites as sites
    return {'build_sites': {
        'dofusbook': sites.enabled(sites.DOFUSBOOK),
        'dofus_stuffer': sites.enabled(sites.DOFUS_STUFFER),
        'dofuscreator': sites.enabled(sites.DOFUSCREATOR),
        'dofusdb': sites.enabled(sites.DOFUSDB),
        'links': sites.any_enabled(),
    }}


def changelog(request):
    """The key of the newest changelog entry, for the footer mark."""
    from chardata.changelog_state import newest_entry_key
    return {'changelog_latest': newest_entry_key()}
