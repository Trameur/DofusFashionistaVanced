# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Sends search engines to the live page from a beta the live game has caught up with, and from the sets, resources and monsters of a beta ahead, near copies of the live ones."""

from fashionistapulp.game_versions import DEFAULT_VERSION, GAME_VERSIONS, main_of

from chardata.data_versions import indexed_version, steps_aside
from chardata.url_language import SITE_URL, canonical_the_page_will_render, is_routed, split_language_prefix

COPIED_ROUTES = frozenset(('encyclopedia_set', 'encyclopedia_resource', 'encyclopedia_monster'))
ENTITY_ROUTES = COPIED_ROUTES | {'encyclopedia_item'}
CLASS_ROUTE = 'shared_builds_class'
CLASS_LEVEL_ROUTE = 'shared_builds_class_level'


def _version_root(game_version):
    return '/' if game_version == DEFAULT_VERSION else '/%s/' % GAME_VERSIONS[game_version].prefix


def _live_entity_url(request, params, live):
    from chardata.version_content import canonical_version
    kwargs = request.resolver_match.kwargs
    item = params.get('item') or {}
    if request.resolver_match.url_name == 'encyclopedia_item' and item.get('ankama_id'):
        live = canonical_version(live, item['ankama_type'], item['ankama_id'])
    links = list(params.get('other_versions') or ()) + list(params.get('monster_version_links') or ())
    for link in links:
        if link.get('game_version') == live or link.get('label') == GAME_VERSIONS[live].label:
            return SITE_URL + link['url']
    return None


def _live_hub_url(canonical, beta, live):
    language, rest = split_language_prefix(canonical[len(SITE_URL):])
    path = language + _version_root(live) + rest[len(_version_root(beta)):]
    return SITE_URL + path if is_routed(path.split('?', 1)[0]) else None


def point_search_engines_at_live(request, params):
    beta = getattr(request, 'game_version', DEFAULT_VERSION)
    match = getattr(request, 'resolver_match', None)
    if not steps_aside(beta) or match is None or params.get('noindex'):
        return
    live = main_of(beta)
    caught_up = indexed_version(beta) == live
    if not caught_up and match.url_name not in COPIED_ROUTES:
        return
    canonical = canonical_the_page_will_render(request, params)
    if not split_language_prefix(canonical[len(SITE_URL):])[1].startswith(_version_root(beta)):
        return
    if match.url_name in ENTITY_ROUTES:
        url = _live_entity_url(request, params, live)
    elif match.url_name == CLASS_ROUTE:
        from chardata.shared_builds_view import indexable_class_slugs
        url = (_live_hub_url(canonical, beta, live)
               if match.kwargs.get('class_slug') in indexable_class_slugs(live) else None)
    elif match.url_name == CLASS_LEVEL_ROUTE:
        from chardata.shared_builds_view import indexable_level_pages
        page = (match.kwargs.get('class_slug'), match.kwargs.get('level_range'))
        url = (_live_hub_url(canonical, beta, live)
               if page in indexable_level_pages(live) else None)
    elif match.kwargs:
        # A build, a player: this page exists nowhere else
        return
    else:
        url = _live_hub_url(canonical, beta, live)
    if url is None and not caught_up:
        return
    params['hreflang_urls'] = {}
    if url is None:
        params['noindex'] = True
        return
    params['canonical_url'] = url
    params['canonical_path'] = url[len(SITE_URL):]
