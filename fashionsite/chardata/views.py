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

import json

from django.conf import settings
from django.core.exceptions import (RequestDataTooBig, SuspiciousOperation, TooManyFieldsSent,
                                    TooManyFilesSent)
from django.http import Http404, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.translation import get_language, gettext as _
from django.views import defaults

from chardata import long_search
from chardata.model_wrappers import WrappedChar
from chardata.anon_projects import get_anon_char_id, get_anon_char_ids
from chardata.build_name import display_name
from chardata.closest_set import failure_context
from chardata.data_versions import is_listed
from chardata.expired_page_view import from_a_script, page_of_the_form
from chardata.inventory_changes import last_changes
from chardata.just_deleted import builds_just_deleted, deletion_batches
from chardata.middleware import called_by_other_programs, looks_like_a_robot
from chardata.min_stats import maximums_below_their_minimum, minimums_above_their_cap
from chardata.models import Char, LongSearch
from chardata.readable_versions import native_name
from chardata.solution import get_solution
from chardata.util import (build_section_url, get_char_or_raise, set_response,
                           version_free_canonical,
                           version_reverse)
from chardata.themes import get_needle_URL
from chardata.version_copy import version_path
from fashionistapulp.game_versions import version_keys


def _builds_on_unlisted_versions(request, game_version):
    """[{'name', 'url'}] of the versions no menu lists where this visitor has builds."""
    unlisted = [key for key in version_keys() if key != game_version and not is_listed(key)]
    if not unlisted:
        return []
    if request.user.is_anonymous:
        held = set(get_anon_char_ids(request))
    else:
        held = set(Char.objects.filter(owner=request.user, deleted=False, game_version__in=unlisted)
                   .order_by().values_list('game_version', flat=True).distinct())
    return [{'name': native_name(key), 'url': version_path(key, 'load_projects')}
            for key in unlisted if key in held]


def _running_searches(request, chars):
    """{build id: the page of its search} of the Wakfu builds a search runs for."""
    if getattr(request, 'game_version', None) != 'wakfu':
        return {}
    active = LongSearch.objects.filter(
        char__in=[char.pk for char in chars], state__in=long_search.ACTIVE)
    if not active.exists():
        return {}
    long_search.expire()
    return {ident: version_reverse(request, 'long_search_wait', ident)
            for ident in active.values_list('char_id', flat=True)}


def load_projects(request, char_id=0):
    return load_projects_error(request, error=None)

def load_projects_error(request, error):
    """The signed-in visitor's own projects (noindex: empty for anonymous visitors)."""
    game_version = getattr(request, 'game_version', 'dofus3')
    chars = []
    if request.user is not None and not request.user.is_anonymous:
        chars = Char.objects.filter(owner=request.user, game_version=game_version)
        chars = chars.exclude(deleted=True)
    has_projects = False
    if len(chars) > 0:
        has_projects = True
    anon_char_id = (get_anon_char_id(request, game_version)
                    if request.user.is_anonymous else None)
    if anon_char_id is not None:
        char = get_object_or_404(Char, pk=anon_char_id)
        chars.append(char)
        has_projects = True

    running = _running_searches(request, chars)
    changes = last_changes(game_version)
    if request.user.is_authenticated and game_version != 'wakfu':
        from chardata.shared_builds_view import prepare_project_cards
        prepare_project_cards(chars, changes)
    wrapped = [WrappedChar(char, changes) for char in chars]
    for one in wrapped:
        one.search_url = running.get(one.char.pk)
    undo = []
    for entry in deletion_batches(request):
        names = [display_name(char) if char.game_version == 'wakfu' else char.name
                 for char in builds_just_deleted(request, entry)]
        if names:
            undo.append((entry['batch'], names))
    return set_response(request, 
                        'chardata/load_projects.html',
                        {'chars': wrapped,
                         'char_id': 0,
                         'noindex': True,
                         'has_projects': has_projects,
                         'undo_batches': undo,
                         'unlisted_builds': _builds_on_unlisted_versions(request, game_version),
                         'compare_preselect': request.GET.get('compare') or '',
                         'needle': json.dumps(get_needle_URL(request)),
                         'error_msg': error})

def user_has_projects(request):
    game_version = getattr(request, 'game_version', 'dofus3')
    if request.user.is_anonymous:
        return get_anon_char_id(request, game_version) is not None
    return (Char.objects.filter(owner=request.user, game_version=game_version)
            .exclude(deleted=True).exists())

def load_a_project(request, char_id):
    char = get_char_or_raise(request, char_id)
    if char.game_version == 'wakfu':
        from chardata.wakfu_solution import read as wakfu_set
        return HttpResponseRedirect(version_reverse(
            request, 'solution' if wakfu_set(char) else 'project_setup', char.id))
    if get_solution(char) is not None:
        return HttpResponseRedirect(version_reverse(request, 'solution_2', char.id))
    return HttpResponseRedirect(build_section_url(request, char.id))
                                              
def infeasible(request, char_id=0):
    # Shows the project name, so it needs the same access rule as /setup/
    char = get_char_or_raise(request, char_id)
    context = {'request': request,
               'user': request.user,
               'char_id': char_id,
               'over_cap': minimums_above_their_cap(char),
               'max_conflicts': maximums_below_their_minimum(char),
               'mins_link': build_section_url(request, char.id, 'minimums'),
               'weights_link': build_section_url(request, char.id, 'weights'),
               'lock_link': build_section_url(request, char.id, 'locks'),
               'exo_link': build_section_url(request, char.id, 'options')}
    context.update(failure_context(request, char))
    return set_response(request, 'chardata/infeasible.html', context, char)
                                                         
def forbidden(request, exception=None, char_id=0):
    signed_out = not request.user.is_authenticated
    if from_a_script(request):
        text = (_('Your session has ended. Log in again, then try again.') if signed_out
                else _('This build does not belong to the account you are logged in with.'))
        return JsonResponse({'ok': False, 'error': text, 'message': text, 'login': signed_out}, status=403)
    asked = request.get_full_path() if request.method == 'GET' else page_of_the_form(request)
    response = set_response(request, 
                        'chardata/403.html', 
                        {'request': request,
                         'user': request.user,
                         'char_id': char_id,
                         'log_in_for': asked if signed_out else None,
                         'noindex': True})
    response.status_code = 403
    return response
                         
def not_understood(request, exception=None, reason='', status=400):
    """A request the site could not take: a 400, or a 405 for an address that only answers a form."""
    if called_by_other_programs(request):
        return defaults.bad_request(request, exception)
    too_large = isinstance(exception, (RequestDataTooBig, TooManyFieldsSent, TooManyFilesSent))
    if from_a_script(request):
        text = reason or (_('What you sent is too large for the site. Shorten it, then send it again.') if too_large
                          else _('The site could not read this request.'))
        return JsonResponse({'ok': False, 'error': text, 'message': text}, status=status)
    try:
        response = set_response(request, 'chardata/400.html', {
            'request': request,
            'user': request.user,
            'char_id': 0,
            'noindex': True,
            'reason': reason,
            'too_large': too_large,
            'form_only': status == 405,
            'form_page': page_of_the_form(request)})
    except (AttributeError, SuspiciousOperation):
        # A refused host name, or a request refused before its reader was known
        return defaults.bad_request(request, exception)
    response.status_code = status
    return response

def not_found(request, exception=None, char_id=0):
    # A 404 skips the middleware that restores the reader's language
    from chardata.url_language import negotiate_language_for_unmatched_path
    negotiate_language_for_unmatched_path(request)

    response = set_response(request, 
                        'chardata/404.html', 
                        {'request': request,
                         'user': request.user,
                         'char_id': char_id,
                         'noindex': True})
    response.status_code = 404
    return response
                                                        
def app_error(request, char_id=0):
    response = set_response(request, 
                        'chardata/500.html', 
                        {'request': request,
                         'user': request.user,
                         'char_id': char_id,
                         'noindex': True})
    response.status_code = 500
    return response
                                                        
def contact(request, char_id=0):
    return set_response(request, 
                        'chardata/contact.html', 
                        {'request': request,
                         'user': request.user,
                         'char_id': char_id})

def about(request, char_id=0):
    language_code = (get_language() or settings.LANGUAGE_CODE or 'en').split('-')[0]

    about_authors = {
        'fr': 'Mr-quifaitmal, Naturalglyphs, Edrolys, Praesugatus, Hyd-x, Bouzouw, Elbisiap et Trameur',
        'es': 'Nelson-Magno',
    }
    language_author = (about_authors.get(language_code, '')
                       or ('' if language_code == 'en' else 'Trameur'))

    return set_response(request, 
                        'chardata/about.html', 
                        {'request': request,
                         'user': request.user,
                         'char_id': char_id,
                         'canonical_path': version_free_canonical('about'),
                         'site_version': settings.SITE_VERSION,
                         'about_language_author': language_author})

def license_page(request, char_id=0):
    return set_response(request,
                        'chardata/license.html',
                        {'request': request,
                         'user': request.user,
                         'canonical_path': version_free_canonical(
                             'license_page'),
                         'char_id': char_id})

def faq(request, char_id=0):
    return set_response(request,
                        'chardata/faq.html',
                        {'request': request,
                         'user': request.user,
                         'canonical_path': version_free_canonical('faq'),
                         'char_id': char_id})

def privacy(request, char_id=0):
    return set_response(request,
                        'chardata/privacy.html',
                        {'request': request,
                         'user': request.user,
                         'canonical_path': version_free_canonical('privacy'),
                         'char_id': char_id})

def support(request, char_id=0):
    # settings.SUPPORT_LINKS is a list of {'label', 'url'}.
    support_links = getattr(settings, 'SUPPORT_LINKS', []) or []
    from chardata.create_project_view import (MAXIMUM_NUMBER_OF_PROJECTS,
                                              SUPPORTER_NUMBER_OF_PROJECTS)
    return set_response(request,
                        'chardata/support.html',
                        {'request': request,
                         'user': request.user,
                         'canonical_path': version_free_canonical('support'),
                         'char_id': char_id,
                         'support_links': support_links,
                         'builds_kept': MAXIMUM_NUMBER_OF_PROJECTS,
                         'supporter_builds_kept': SUPPORTER_NUMBER_OF_PROJECTS})


def supporters_list(request, char_id=0):
    from chardata.supporters import thanks_list
    return set_response(request,
                        'chardata/supporters.html',
                        {'request': request,
                         'user': request.user,
                         'canonical_path': version_free_canonical('supporters'),
                         'char_id': char_id,
                         'entries': thanks_list()})


DONATION_SOURCES = frozenset({'support', 'solution', 'footer'})


def donate(request, index='0'):
    """Count the click of a reader, then redirect to the donation page from settings, never from the query."""
    links = getattr(settings, 'SUPPORT_LINKS', []) or []
    try:
        target = links[int(index)]['url']
    except (IndexError, ValueError, KeyError, TypeError):
        raise Http404

    if request.method == 'HEAD' or looks_like_a_robot(request):
        return HttpResponseRedirect(target)

    try:
        from django.db.models import F
        from django.utils import timezone as _tz
        from django.utils import translation as _tr
        from chardata.models import SupportClick
        # Closed list of labels; anything else is filed as other
        demande = (request.GET.get('from') or 'support').strip().lower()
        source = demande if demande in DONATION_SOURCES else 'other'
        key = {'day': _tz.localdate(), 'language': (_tr.get_language() or '')[:10],
               'source': source}
        if not SupportClick.objects.filter(**key).update(count=F('count') + 1):
            SupportClick.objects.get_or_create(defaults={'count': 1}, **key)
    except Exception:
        pass

    return HttpResponseRedirect(target)


def set_language_and_remember(request):
    """Django's set_language, plus the choice stored on the user's profile."""
    from django.utils.translation import check_for_language
    from django.views.i18n import set_language as django_set_language
    response = django_set_language(request)
    if request.method == 'POST' and request.user.is_authenticated:
        lang = request.POST.get('language')
        if lang and check_for_language(lang):
            from chardata.models import UserAlias
            alias, _created = UserAlias.objects.get_or_create(user=request.user)
            if alias.language != lang:
                alias.language = lang
                alias.save(update_fields=['language'])
    return response
