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

import hashlib
from functools import lru_cache, wraps
from pathlib import Path

from django.conf import settings
from django.shortcuts import render
from django.utils import translation
from django.utils.cache import patch_cache_control
from django.views.i18n import JavaScriptCatalog

from chardata.util import set_response

JS_CATALOGUE_SECONDS = 86400


def in_requested_language(view):
    codes = {code for code, _name in settings.LANGUAGES}

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        lang = request.GET.get('lang')
        if lang not in codes:
            return view(request, *args, **kwargs)
        with translation.override(lang):
            response = view(request, *args, **kwargs)
        response['Content-Language'] = lang
        return response
    return wrapped


@lru_cache(maxsize=1)
def js_catalogue_version():
    digest = hashlib.sha256()
    for folder in settings.LOCALE_PATHS:
        for path in sorted(Path(folder).glob('*/LC_MESSAGES/djangojs.mo')):
            digest.update(path.parts[-3].encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


@in_requested_language
def js_catalogue(request, **kwargs):
    response = JavaScriptCatalog.as_view()(request, **kwargs)
    if (request.GET.get('lang') == translation.get_language()
            and request.GET.get('v') == js_catalogue_version()):
        # Private: the session layer may add a cookie to any answer
        patch_cache_control(response, private=True, max_age=JS_CATALOGUE_SECONDS)
    else:
        patch_cache_control(response, no_cache=True)
    return response


@in_requested_language
def changelog_content(request):
    return render(request, 'chardata/changelog_content.html',
                  {'experiments': settings.EXPERIMENTS})


def error(request, error, error_link, char_id, char):
    return set_response(request, 
                        'chardata/error.html', 
                        {'char_id': char_id,
                         'error': error,
                         'error_link' : error_link},
                        char)    
