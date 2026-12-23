# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The answer to a form whose token is no longer the browser's: what was typed can be sent again."""

from urllib.parse import urlsplit

from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils.http import escape_leading_slashes
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache

from chardata.util import set_response

# These act on whoever is signed in, who may not be the reader the page was made for
ACCOUNT_ACTIONS = frozenset((
    'save_account', 'change_password', 'request_account_deletion', 'delete_account_with_password',
    'save_settings', 'save_swap_setting'))

# The page they are sent from names what goes, a button here would not
DELETIONS = frozenset((
    'confirm_account_deletion', 'delete_projects', 'delete_comment', 'inventory_folder_delete',
    'workshop_clear', 'workshop_reset_stock', 'admin_import_failure_delete', 'disconnect'))

ONCE_ONLY = 'g-recaptcha-response'

MOST_CHARACTERS_SENT_BACK = 200000


def from_a_script(request):
    # The service worker fetches pages too: those still accept html
    return (request.headers.get('X-Requested-With') == 'XMLHttpRequest'
            or (request.headers.get('Sec-Fetch-Dest') == 'empty'
                and 'text/html' not in request.headers.get('Accept', '')))


def _on_this_site(request, address):
    parts = urlsplit(address or '')
    return parts.scheme == request.scheme and parts.netloc == request.get_host()


def _fields_to_send_again(request):
    """The posted pairs, or None when they must not be offered again."""
    match = request.resolver_match
    if (request.method != 'POST'
            or not _on_this_site(request, request.headers.get('Origin'))
            or match is None or match.url_name in ACCOUNT_ACTIONS | DELETIONS
            or request.FILES or ONCE_ONLY in request.POST
            or any('password' in name.lower() for name in request.POST)):
        return None
    fields = [(name, value) for name, values in request.POST.lists()
              if name != 'csrfmiddlewaretoken' for value in values]
    if sum(len(name) + len(value) for name, value in fields) > MOST_CHARACTERS_SENT_BACK:
        return None
    return fields


def page_of_the_form(request):
    referer = request.headers.get('Referer')
    if not _on_this_site(request, referer):
        return None
    parts = urlsplit(referer)
    return escape_leading_slashes(parts.path + ('?' + parts.query if parts.query else ''))


@never_cache
def expired_page(request, reason=''):
    # Also gives the browser the cookie it may have lost, so that the next try passes
    get_token(request)
    if from_a_script(request):
        text = _('This page was open for too long. Try again.')
        return JsonResponse({'ok': False, 'error': text, 'message': text}, status=403)
    response = set_response(request, 'chardata/expired_page.html', {
        'request': request,
        'user': request.user,
        'char_id': 0,
        'noindex': True,
        'fields': _fields_to_send_again(request),
        'action': request.get_full_path(),
        'form_page': page_of_the_form(request)})
    response.status_code = 403
    return response
