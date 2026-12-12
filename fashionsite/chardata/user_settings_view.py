# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Settings page of an account, and the endpoint that saves it."""
from django.http import HttpResponseBadRequest, HttpResponseForbidden, JsonResponse
from django.views.decorators.http import require_POST

from chardata import user_preferences

ON = ('1', 'on', 'true')


def _posted_flags(post, preferences):
    for key in user_preferences.FLAGS:
        if key in post:
            preferences[key] = post.get(key) in ON


@require_POST
def save_settings(request):
    """Saves the settings posted, leaving every other one as stored."""
    if not request.user.is_authenticated:
        return HttpResponseForbidden()
    preferences = user_preferences.read(request.user)
    _posted_flags(request.POST, preferences)
    try:
        user_preferences.write(request.user, preferences)
    except user_preferences.TooLarge:
        return HttpResponseBadRequest()
    return JsonResponse({'saved': True})
