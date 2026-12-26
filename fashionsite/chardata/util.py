# Copyright (C) 2020 The Dofus Fashionista
# 
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.
# 
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
# 
# You should have received a copy of the GNU Lesser General Public License
# along with this program; if not, write to the Free Software Foundation,
# Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.db.models import Prefetch, prefetch_related_objects
from django.http import Http404
from django.http.response import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse, NoReverseMatch
from django.utils.translation import get_language
from django.views.decorators.http import require_POST
import hashlib
import json
import logging
import random
import requests as http_requests


def version_reverse(request, url_name, *args, **kwargs):
    """Like reverse() but auto-prefixes with the current game version namespace."""
    game_version = getattr(request, 'game_version', 'dofus3')
    if game_version != 'dofus3':
        try:
            return reverse(f'{game_version}:{url_name}', args=args, kwargs=kwargs)
        except NoReverseMatch:
            pass
    return reverse(url_name, args=args, kwargs=kwargs)

def build_section_url(request, char_id, section=''):
    url = version_reverse(request, 'project_setup', char_id)
    return url + '#' + section if section else url

def redirect_to_build_section(request, char_id, section=''):
    """302 to a section of the build details page, after the access check."""
    from django.http import HttpResponseRedirect
    char = get_char_or_raise(request, char_id)
    response = HttpResponseRedirect(build_section_url(request, char.id, section))
    response['Cache-Control'] = 'private, no-store'
    return response

def version_free_canonical(url_name):
    """Canonical without the version prefix, for pages identical under every version."""
    return reverse(url_name)


def shared_build_path(build):
    """Public path of a shared build, prefixed with the build's version, not the request's."""
    from chardata.solution_view import shared_build_path as canonical_path
    return canonical_path(build)


def recaptcha_ok(request):
    secret = settings.GEN_CONFIGS.get('url_captcha_secret')
    answer = request.POST.get('g-recaptcha-response', '')
    try:
        r = http_requests.post(
            'https://www.google.com/recaptcha/api/siteverify',
            data={'secret': secret, 'response': answer},
            timeout=10,
        )
        r.raise_for_status()
        return bool(r.json().get('success'))
    except (http_requests.RequestException, ValueError) as e:
        logging.getLogger(__name__).warning('captcha verification failed: %s', e)
        return False

from chardata.encoded_char_id import decode_char_id
from chardata.model_wrappers import WrappedChar
from chardata.models import Char, UserAlias, CharBaseStats
from chardata.starting_stats import starting_stats
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import get_supported_language
from chardata.themes import get_css_for_theme, get_theme, check_theme,\
    get_css_static_for_theme, get_ajax_loader_URL, get_all_images_URLs,\
    ALLOWED_THEMES, ALLOWED_CURRENT_AUTO
from fashionsite.settings import DEFAULT_THEME
import jsonpickle


def _sanitize_cookie_choice(value, allowed_values, default_value):
    if value in allowed_values:
        return value
    return default_value


def get_base_stats_by_attr(request, char_id):
    return base_stats_by_attr_for(get_char_or_raise(request, char_id))


def character_own_stats(level, char_class=None, game_version=None):
    """Base AP, MP, prospecting, pods and summons, from the level and class."""
    return starting_stats(level, char_class, game_version)


def base_stat_rows(char):
    stored = {}
    for stat, total, scrolled in CharBaseStats.objects.filter(char=char).values_list(
            'stat', 'total_value', 'scrolled_value'):
        stored.setdefault(stat, (total, scrolled))
    return tuple((name, abr, *stored.get(name, (0, 0))) for name, abr in STATS_NAMES)


def base_stats_by_attr_for(char, rows=None):
    """Base stats of the character, before any gear."""
    base_stats_by_attr = dict(character_own_stats(
        char.level, char.char_class, getattr(char, 'game_version', None)))

    if rows is None:
        rows = base_stat_rows(char)
    for name, _abr, total, scrolled in rows:
        base_stats_by_attr[name] = scrolled if char.allow_points_distribution else total
    return base_stats_by_attr


def read_solution_stats(chars):
    prefetch_related_objects(chars, Prefetch('charbasestats_set', to_attr='_solution_base_stats'))


def get_stats_and_scrolled(char):
    """(spent points, scrolled values), in one query."""
    spent = {element_name: 0 for element_name, _ in STATS_NAMES}
    scrolled = {element_name: 0 for element_name, _ in STATS_NAMES}
    rows = getattr(char, '_solution_base_stats', None)
    if rows is None:
        rows = CharBaseStats.objects.filter(char=char)
    for bs in rows:
        if bs.stat in spent:
            spent[bs.stat] = bs.total_value - bs.scrolled_value
            scrolled[bs.stat] = bs.scrolled_value
    return spent, scrolled

def get_stats(char):
    return get_stats_and_scrolled(char)[0]

def get_scrolled_stats(char):
    return get_stats_and_scrolled(char)[1]

def safe_int(val, default=None):
    try:
        return int(val)
    except TypeError:
        return default
    except ValueError:
        return default
        
def safe_str(val, default=None):
    if val.isalpha:
        return val
    else:
        return default

def safe_float(val, default=None):
    try:
        return float(val)
    except TypeError:
        return default
    except ValueError:
        return default
     
def posted_gender(value):
    """The sex a posted 'gender' stands for: 1 female, anything else 0 male."""
    return 1 if value == '1' else 0

def on_off_to_bool(val):
    return val == 'on'
    
def json_for_script(value):
    """JSON for an inline script: a stored name cannot close the tag around it."""
    return json.dumps(value).replace('<', '\\u003c')


def get_alias(user):
    aliases = []
    if user is not None and not user.is_anonymous:
        aliases = UserAlias.objects.filter(user=user)
    alias = []
    if len(aliases) > 0:
        alias = aliases[0]
        return alias.alias
    return None
    
# Their address holds a token or a username: no analytics, and no full referrer for the next page
PRIVATE_ROUTES = frozenset(('confirm_email', 'confirm_email_change',
                            'confirm_account_deletion',
                            'email_confirmed_page', 'recover_password', 'tailoring'))


def set_response(request, path, params, char=None):
    # Item pages and guides set their own alternate_urls
    if 'alternate_urls' not in params:
        from chardata.url_language import (canonical_the_page_will_render,
                                           hreflang_alternates,
                                           prefixed_page_alternates)
        alternates = prefixed_page_alternates(request)
        if alternates:
            params['alternate_urls'] = alternates
            # Language flags keep the full set, hreflang can be empty (paginated pages)
            if 'hreflang_urls' not in params:
                params['hreflang_urls'] = hreflang_alternates(
                    request, canonical_the_page_will_render(request, params))
    params.setdefault('hreflang_urls', params.get('alternate_urls') or {})
    from chardata.caught_up import point_search_engines_at_live
    point_search_engines_at_live(request, params)
    params['debug_mode'] = settings.DEBUG
    params['language'] = get_language()
    params['experiments'] = settings.EXPERIMENTS
    params['useralias'] = get_alias(request.user)
    if char:    
        params['char'] = char
        params['wrapped_char'] = WrappedChar(char)
    params['useraliasjson'] = json_for_script(params['useralias'])
    params['is_super_user'] = request_by_super_user(request)

    params['ajaxloader'] = json.dumps(get_ajax_loader_URL(request))
    params['themeimages'] = json.dumps(get_all_images_URLs(request))
    params['css_files'] = get_css_for_theme(get_theme(request), request)
    params['theme'] = get_theme(request)
    params['google_analytics_id'] = settings.GEN_CONFIGS['google_analytics_id']
    route = getattr(request, 'resolver_match', None)
    params['private_url'] = bool(route) and route.url_name in PRIVATE_ROUTES
    
    no_pic = True
    if 'pic' in request.COOKIES:    
        params['pic'] = request.COOKIES['pic']
        no_pic = False
    else:
        i = random.randint(1, 75)
        char_pic = "chardata/designs/%d.png" % i
        params['pic'] = char_pic
    response = render(request, path, params)
    if no_pic:
        response.set_cookie("pic", params['pic'], max_age=3600)
    check_theme(request, response)
    return response

TESTER_USERS = settings.GEN_CONFIGS['TESTER_USERS_EMAILS']

def request_by_super_user(request):
    return not request.user.is_anonymous and request.user.is_superuser

def char_belongs_to_user(request, char):
    if request.user.is_anonymous:
        from chardata.anon_projects import owns_anon_char
        if owns_anon_char(request, char.pk):
            return True
    if (not request_by_super_user(request) and
        (request.user.is_anonymous or char.owner_id != request.user.pk
         or char.deleted)):
        return False
    return True

def get_or_none(model, **kwargs):
    try:
        return model.objects.get(**kwargs)
    except model.DoesNotExist:
        return None

def get_char_or_raise(request, char_id):
    # compare_sets matches ".+", so char_id may not be a number
    try:
        char_id = int(char_id)
    except (TypeError, ValueError):
        raise Http404
    char = get_object_or_404(Char, pk=char_id)
    current_version = getattr(request, 'game_version', 'dofus3')
    if char.game_version != current_version:
        raise Http404
    if char_belongs_to_user(request, char):
        return char
    else:
        raise PermissionDenied

def get_char_encoded_or_raise(encoded_char_id):
    char_id = decode_char_id(encoded_char_id)
    if char_id is None:
        raise Http404('Could not decode char id: %s' % encoded_char_id)

    char = get_object_or_404(Char, pk=char_id)
    if char.deleted:
        raise Http404
    if not char.link_shared:
        raise PermissionDenied
    else:
        return char

def get_char_possibly_encoded_or_raise(request, char_id_possibly_encoded):
    if char_id_possibly_encoded.startswith('s'):
        encoded_char_id = char_id_possibly_encoded[1:]
        return get_char_encoded_or_raise(encoded_char_id)
    else:
        return get_char_or_raise(request, char_id_possibly_encoded)

# Returns (char_id, was_encoded) or (None, None) if encoding was wrong.
def get_char_id_possibly_encoded(char_id_possibly_encoded):
    if char_id_possibly_encoded.startswith('s'):
        encoded_char_id = char_id_possibly_encoded[1:]
        char_id = decode_char_id(encoded_char_id)
        if char_id is None:
            return None, None
        return char_id, True
    else:
        return int(char_id_possibly_encoded), False

class HttpResponseText(HttpResponse):
    """Plain text. Can echo user input: nosniff comes from SECURE_CONTENT_TYPE_NOSNIFF."""

    def __init__(self, text, **kwargs):
        HttpResponse.__init__(self, text,
                              content_type='text/plain; charset=utf-8',
                              **kwargs)

class HttpResponseJson(HttpResponse):
    def __init__(self, text, **kwargs):
        return HttpResponse.__init__(self, text, content_type='application/json', **kwargs)
    
def _char_cache_epoch_key(char_id):
    return 'char-cache-epoch-%s' % char_id


def get_picker_cache_key(char, item_type, search_term, order_by_stats,
                         stat_filters, dracorunes=False, set_bonuses=False, worn_in=None):
    """Cache key of a project's ordered item list for one slot, its Dracorune copies listed or not, set bonuses counted or not; worn_in is (slot, stat overrides) when it is ordered on the build's set: the two ring slots replace different pieces."""
    char_id = getattr(char, 'id', char)
    # The epoch lives in local memory (per worker), modified_time is shared
    stamp = getattr(char, 'modified_time', None)
    # Search matches translated names, so the language is part of the key
    raw = '%s|%s|%s|%s|%s|%s|%s|%s|%s' % (get_char_cache_epoch(char_id), char_id,
                                          stamp.isoformat() if stamp else '',
                                          getattr(char, 'weapon_forge', ''),
                                          item_type, search_term, order_by_stats,
                                          stat_filters,
                                          get_supported_language())
    if dracorunes:
        raw += '|dracorunes'
    if set_bonuses:
        raw += '|set_bonuses'
    if worn_in:
        raw += '|%r' % (worn_in,)
    return 'picker-%s' % hashlib.sha1(raw.encode('utf-8')).hexdigest()


def get_char_cache_epoch(char_id):
    return cache.get(_char_cache_epoch_key(char_id)) or 0


def remove_cache_for_char(char_id):
    """Move the project to its next cache generation."""
    key = _char_cache_epoch_key(char_id)
    try:
        cache.incr(key)
    except ValueError:
        # incr raises on a missing key
        cache.set(key, 1, None)
        
@require_POST
def set_theme(request):
    theme = request.POST.get('theme', None)
    theme = _sanitize_cookie_choice(theme, ALLOWED_THEMES, DEFAULT_THEME)
    theme_files = get_css_static_for_theme(theme, request)
    theme_files_json = jsonpickle.encode(theme_files)
    response = HttpResponseJson(theme_files_json)
    max_age_theme = 365 * 24 * 60 * 60  #one year
    response.set_cookie("theme", theme, max_age=max_age_theme)
    return response

@require_POST
def set_current_auto(request):
    current = request.POST.get('current', None)
    current = _sanitize_cookie_choice(current, ALLOWED_CURRENT_AUTO, 'darktheme')
    response_string = jsonpickle.encode('abc')
    response = HttpResponseJson(response_string)
    max_age_current_auto = 12 * 60 * 60  #twelve hours
    response.set_cookie("current_auto", current, max_age=max_age_current_auto)
    return response
