# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Settings page of an account, and the endpoint that saves it."""
from urllib.parse import urlencode

from django.http import (HttpResponseBadRequest, HttpResponseForbidden, HttpResponseRedirect,
                         JsonResponse)
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from chardata import supporters, user_preferences
from chardata.new_build_defaults import posted_entry, settings_context
from chardata.util import set_response, version_reverse

ON = ('1', 'on', 'true')


def _posted_flags(post, preferences):
    for key in user_preferences.FLAGS:
        if key in post:
            preferences[key] = post.get(key) in ON


def _posted_new_builds(post, preferences, game_version):
    builds = dict(preferences.get(user_preferences.NEW_BUILDS, {}))
    entry = posted_entry(post, game_version)
    if entry is None:
        builds.pop(game_version, None)
    else:
        builds[game_version] = entry
    preferences[user_preferences.NEW_BUILDS] = builds


_SUPPORTER_SWITCHES = (('supporter_badge', 'show_badge'), ('supporter_list', 'show_on_list'))


def _posted_supporter_switches(post, user):
    row = supporters.own_row(user)
    if row is None:
        return
    changed = []
    for key, field in _SUPPORTER_SWITCHES:
        if key in post:
            setattr(row, field, post.get(key) in ON)
            changed.append(field)
    if changed:
        row.save(update_fields=changed)


def swap_account(request):
    """The viewer's two swap list boxes and where a change is saved, None for a visitor."""
    flags = user_preferences.swap_flags(getattr(request, 'user', None))
    if flags is None:
        return None
    flags['url'] = version_reverse(request, 'save_swap_setting')
    return flags


@never_cache
def user_settings(request):
    """The account's settings, for the version of the address; a visitor is asked to log in."""
    game_version = getattr(request, 'game_version', 'dofus3')
    context = {'saved': request.GET.get('saved') == '1'}
    if request.user.is_authenticated:
        context['more'] = settings_context(request.user, game_version)
        context['publish'] = user_preferences.get(request.user,
                                                  user_preferences.PUBLISH_NEW_BUILDS)
        context['swap'] = user_preferences.swap_flags(request.user)
        context['supporter'] = supporters.own_row(request.user)
    return set_response(request, 'chardata/user_settings.html', context)


@require_POST
def save_settings(request):
    """Saves the settings posted, leaving every other one as stored."""
    if not request.user.is_authenticated:
        if 'from_page' in request.POST:
            return HttpResponseRedirect('%s?%s' % (
                version_reverse(request, 'login_page'),
                urlencode({'next': version_reverse(request, 'user_settings')})))
        return HttpResponseForbidden()
    game_version = getattr(request, 'game_version', 'dofus3')
    preferences = user_preferences.read(request.user)
    _posted_flags(request.POST, preferences)
    if 'new_builds' in request.POST:
        _posted_new_builds(request.POST, preferences, game_version)
    _posted_supporter_switches(request.POST, request.user)
    try:
        user_preferences.write(request.user, preferences)
    except user_preferences.TooLarge:
        return HttpResponseBadRequest()
    if 'from_page' in request.POST:
        return HttpResponseRedirect(version_reverse(request, 'user_settings') + '?saved=1')
    return JsonResponse({'saved': True})


@require_POST
def save_swap_setting(request):
    """Stores one box of the swap list, ticked or not, on the account."""
    if not request.user.is_authenticated:
        return HttpResponseForbidden()
    key = request.POST.get('key')
    on = request.POST.get('on')
    if key not in user_preferences.SWAP_FLAGS or on not in ('true', 'false'):
        return HttpResponseBadRequest()
    user_preferences.set_flag(request.user, key, on == 'true')
    return JsonResponse({'saved': True})
