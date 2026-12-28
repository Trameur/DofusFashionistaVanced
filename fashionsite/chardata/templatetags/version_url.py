from django import template
from django.conf import settings
from django.urls import reverse, NoReverseMatch
from django.utils import translation

from chardata.url_language import is_routed

register = template.Library()


def _hub_or_home(prefix, version_prefix, hub):
    """The hub when that version serves it, else that version's home."""
    candidate = prefix + version_prefix + hub
    if hub == '/' or is_routed(candidate):
        return candidate
    return prefix + version_prefix + '/'


@register.simple_tag(takes_context=True)
def game_url(context, url_name, *args, **kwargs):
    """Like {% url %} but auto-prefixes with the current game version namespace.

    Already-namespaced names (e.g. 'social:begin') are passed through unchanged.
    For names not registered in the version namespace (e.g. 'about', 'faq'),
    falls back to the global URL.
    """
    game_version = context.get('current_game_version', 'dofus3')
    if ':' not in url_name and game_version != 'dofus3':
        try:
            return reverse(f'{game_version}:{url_name}', args=args, kwargs=kwargs)
        except NoReverseMatch:
            pass
    return reverse(url_name, args=args, kwargs=kwargs)


@register.filter
def shared_slug(char):
    from chardata.solution_view import _shared_build_slug
    return _shared_build_slug(char)


@register.filter
def shared_spells_slug(char):
    from chardata.spells_view import spells_linked_slug
    return spells_linked_slug(char)


@register.simple_tag(takes_context=True)
def profile_url(context, name):
    """game_url of a public profile, empty for a stored name the route cannot carry."""
    try:
        return game_url(context, 'user_profile', name)
    except NoReverseMatch:
        return ''


@register.simple_tag(takes_context=True)
def guide_url(context, key):
    """game_url of a guide under its slug in the current language."""
    from django.utils.translation import get_language
    from chardata.guides_content import slug_for
    return game_url(context, 'guide', slug_for(key, get_language()))


@register.simple_tag(takes_context=True)
def version_switch_href(context, version_key):
    """The header switcher's link to `version_key` for the current page.

    A hub (/encyclopedia/, /encyclopedia/sets/ ...) exists in every version, so
    the same path is re-prefixed, as before. A page about one entity does not:
    ids are not shared across versions, and re-prefixing the path fabricated a
    404 for every version lacking the entity -- 39% of header links on a sample
    of entity pages. The page already computed which versions carry the same
    entity (other_versions, monster_version_links); this reuses that answer and
    falls back to the version's encyclopedia hub, so the reader always lands
    somewhere alive.
    """
    prefix = context.get('version_switch_language_prefix', '') or ''
    version_prefix = '' if version_key == 'dofus3' else '/' + version_key
    base_path = context.get('version_switch_base_path', '/') or '/'
    current = context.get('current_game_version', 'dofus3')
    # The login page says Wakfu to a reader who comes from it, with no address under /wakfu/
    here = prefix + version_prefix + base_path
    if version_key == current and (current != 'wakfu' or is_routed(here)):
        return here
    if not context.get('version_switch_is_entity'):
        if 'wakfu' in (version_key, current) and base_path.startswith('/guides/'):
            # Any slug resolves, but no guide is shared between the two games
            language = translation.get_language()
            return _hub_or_home('' if language == settings.LANGUAGE_CODE else '/' + language,
                                version_prefix, '/guides/')
        if version_key == 'wakfu' and base_path.startswith('/sharedbuilds/'):
            from chardata.shared_builds_view import has_shared_builds
            if not has_shared_builds(version_key):
                return _hub_or_home(prefix, version_prefix, '/')
        # Guides are routed once per language, login exists in one version only
        candidate = prefix + version_prefix + base_path
        if is_routed(candidate):
            return candidate
        candidate = version_prefix + base_path
        if is_routed(candidate):
            return candidate
        hub = '/encyclopedia/' if base_path.startswith('/encyclopedia/') else '/'
        return _hub_or_home(prefix, version_prefix, hub)
    labels = dict(context.get('active_game_versions') or ())
    wanted_label = labels.get(version_key)
    for entry in (list(context.get('other_versions') or ())
                  + list(context.get('monster_version_links') or ())):
        key = entry.get('game_version')
        if key is None and entry.get('label') == wanted_label:
            key = version_key
        if key == version_key and entry.get('url'):
            # The slug names the language, a prefixed entity address redirects
            return entry['url']
    return _hub_or_home(prefix, version_prefix, '/encyclopedia/')
