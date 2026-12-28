# Copyright (C) 2026 The Dofus Fashionista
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

"""The page that reads a Wakfu build back from our JSON file, and the export of that file."""

from django.contrib import messages
from django.db import transaction
from django.http import HttpResponseRedirect, JsonResponse
from django.urls import reverse
from django.utils.translation import gettext
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_safe

from chardata import (export_count, fashionista_build, import_capture, text_build_view,
                      visitor_throttle, wakfu_build_file, wakfu_builds, wakfu_create_view,
                      wakfu_enchant, wakfu_items, wakfu_outside_codes, wakfu_outside_form,
                      wakfu_own_link, wakfu_text_build)
from chardata.anon_projects import get_anon_char_id
from chardata.create_project_view import (guest_create_refused, has_too_many_projects,
                                          is_anon_cant_create)
from chardata.fashionista_build import FormatError
from chardata.guest_replace import guest_replace_asked
from chardata.middleware import looks_like_a_robot
from chardata.text_build_view import (IMPORT_POST_WINDOW, IMPORT_POSTS_PER_ACCOUNT,
                                      IMPORT_POSTS_PER_ADDRESS, IMPORT_POSTS_PER_SESSION,
                                      _url_pour_version)
from chardata.util import get_char_or_raise, set_response
from chardata.wakfu_solution_page import role_label
from fashionistapulp import wakfu_sublimations
from fashionistapulp.game_versions import get_game_version
from fashionistapulp.structure import get_structure
from fashionistapulp.wakfu_slots import SOLVED_SLOTS

GAME = wakfu_build_file.GAME


def _refusal(error, text):
    """The context of a file that was not read: why, and the page that reads it if one does."""
    other = fashionista_build.game_named(text)
    if error.reason == 'unknown_game' and other is not None:
        return {'error': gettext('This build comes from %(source)s and you are on %(here)s. The '
                                 'same name can be a different item in each game, so nothing '
                                 'was read.') % {'source': get_game_version(other).label,
                                                 'here': get_game_version(GAME).label},
                'other_version_url': _url_pour_version(other),
                'other_version_label': get_game_version(other).label}
    if isinstance(error, wakfu_outside_form.OutsideError):
        return {'error': error.text, 'left': error.left}
    if error.reason == wakfu_build_file.BAD_FIELD:
        return {'error': gettext('This file does not hold what our Wakfu export writes there: '
                                 '%(field)s.') % {'field': error.detail}}
    if error.reason == 'wrong_format' and wakfu_text_build.is_empty_forge_file(text):
        return {'error': gettext('This WakForge file holds no build.')}
    return {'error': fashionista_build.message(error.reason)}


def _preview(reading):
    structure = get_structure(GAME)
    worn = reading.solution.item_per_slot if reading.solution is not None else {}
    cards = wakfu_items.cards(worn.values())
    class_name = wakfu_create_view._class_name(reading.choices.class_id) \
        if not reading.problems else ''
    return {
        'name': reading.name, 'level': reading.level,
        'class_name': wakfu_builds.class_label(class_name) if class_name else '',
        'picture': wakfu_builds.class_picture(class_name) if class_name else '',
        'role': '' if reading.problems else role_label(reading.choices.preset),
        'pieces': [cards[worn[position]] for position in SOLVED_SLOTS
                   if worn.get(position) in cards],
        'has_enchantment': reading.enchantment is not None,
        'has_deck': reading.deck is not None,
        'warnings': [wakfu_build_file.WARNINGS[code] for code in reading.warnings],
        'refusals': [wakfu_create_view._message(code, structure) for code in reading.problems],
    }


def _page(request, text='', status=200, **context):
    held = get_anon_char_id(request, GAME) if is_anon_cant_create(request) else None
    context.update({
        'text': text, 'max_length': fashionista_build.MAX_JSON,
        'held_url': reverse('wakfu:project_setup', args=(held,)) if held else None,
        'too_many_builds': has_too_many_projects(request)})
    context['can_create'] = not context['held_url'] and not context['too_many_builds']
    response = set_response(request, 'chardata/wakfu/import.html', context)
    response.status_code = status
    return response


def _unavailable(request, text=''):
    return _page(request, text, 503, error=gettext(
        'The Wakfu import is not available right now. Try again later.'))


def _attempt(request, text):
    """(token, id, new) of the import attempt, which keeps nothing of the file; no id for a robot."""
    if request.method == 'HEAD' or looks_like_a_robot(request):
        return None, None, False
    return text_build_view._count_attempt(request, GAME, text, GAME, ('api', ''))


def _failed(request, text, reason, detail=''):
    import_capture.note(_attempt(request, text)[1], 'error', reason=reason,
                        summary={'field': detail} if detail else None)


def _note_preview(attempt_id, reading):
    summary = {'level': reading.level, 'warnings': ', '.join(reading.warnings),
               'refusals': ', '.join(reading.problems)}
    summary = {key: value for key, value in summary.items() if value}
    if reading.problems:
        import_capture.note(attempt_id, 'error', reason='choices', summary=summary)
    else:
        import_capture.note(attempt_id, 'previewed', summary=summary)


def _shown(request, text, create=False):
    """The preview of a file, or the build it makes once the player confirms it."""
    if wakfu_sublimations.load() is None:
        return _unavailable(request, text)
    outside, file, private = None, text, False
    try:
        file, private = wakfu_own_link.file_of(text, request) or (text, False)
        if wakfu_text_build.is_file(file):
            reading = wakfu_build_file.read(file)
        else:
            outcome = wakfu_outside_form.read(text, request.POST)
            reading, outside = outcome.reading, wakfu_outside_form.context(outcome, request.POST)
    except FormatError as error:
        _failed(request, text, error.reason, getattr(error, 'detail', ''))
        return _page(request, text, 400, **_refusal(error, file))
    token, attempt_id, new = _attempt(request, text)
    if new and not reading.problems:
        request.sent_attempt = 'read'
    if (not create or reading.problems
            or outside and (outside['moved'] or outside['other_build'])
            or has_too_many_projects(request)):
        _note_preview(attempt_id, reading)
        return _page(request, text, preview=_preview(reading), outside=outside)
    if guest_create_refused(request) is not None:
        return _page(request, text, 429, preview=_preview(reading), outside=outside,
                     too_many_creations=True)
    asked = guest_replace_asked(request, GAME)
    if asked is not None:
        _note_preview(attempt_id, reading)
        return asked
    try:
        with transaction.atomic():
            char = wakfu_create_view.new_build(
                request, reading.name, reading.char_name, reading.level, reading.choices,
                private=private, finish=lambda build: wakfu_build_file.write(build, reading))
    except wakfu_enchant.StaleResult:
        return _page(request, text, 409,
                     error=gettext('This build has a new result. Reload the page.'))
    if token:
        text_build_view._count_confirmed(token)
        if reading.warnings:
            import_capture.note(attempt_id, 'partial', reason='left_out',
                                summary={'level': reading.level,
                                         'warnings': ', '.join(reading.warnings)})
    if 'choices' in reading.warnings:
        messages.warning(request, wakfu_build_file.WARNINGS['choices'])
    return HttpResponseRedirect(reverse('wakfu:solution', args=(char.pk,)))


@sensitive_post_parameters('text')
def import_page(request):
    text = wakfu_text_build.writable(request.POST.get('text') or '').strip()
    if wakfu_sublimations.load() is None:
        return _unavailable(request, text)
    if request.method != 'POST':
        return _page(request)
    if not text:
        return _page(request, status=400, error=gettext('Paste a build or choose its file first.'))
    limits = (('import-post', IMPORT_POST_WINDOW, IMPORT_POSTS_PER_SESSION, IMPORT_POSTS_PER_ADDRESS)
              if request.user.is_anonymous else
              ('import-post-account', IMPORT_POST_WINDOW, IMPORT_POSTS_PER_ACCOUNT, 3 * IMPORT_POSTS_PER_ACCOUNT))
    if visitor_throttle.reached(request, *limits):
        return _page(request, text[:fashionista_build.MAX_JSON], 429,
                     error=fashionista_build.message('rate_limited'))
    visitor_throttle.note(request, *limits)
    if len(text) > fashionista_build.MAX_JSON:
        _failed(request, text, 'too_large')
        return _page(request, status=400, error=fashionista_build.message('too_large'))
    return _shown(request, text, create=request.POST.get('confirm') == '1')


def sent_build(request, text):
    """The preview of a build another page sent; nothing is created here."""
    return _shown(request, text)


def sent_build_limited(request):
    return _page(request, status=429, error=fashionista_build.message('rate_limited'))


def sent_build_refused(request, code, text=''):
    _failed(request, text or code, code)
    return _page(request, status=400, error=fashionista_build.message(code))


@require_safe
def export(request, char_id):
    """The build as fashionista-build JSON, for its owner."""
    char = get_char_or_raise(request, char_id)
    payload = wakfu_build_file.export_build(char)
    if payload is None:
        return JsonResponse({'error': 'no choices'}, status=404)
    response = JsonResponse(payload, json_dumps_params={'ensure_ascii': False, 'indent': 1})
    response['Content-Disposition'] = 'inline; filename="build-%d.json"' % char.pk
    response['X-Robots-Tag'] = 'noindex'
    export_count.count(request, export_count.JSON, char.pk, char.game_version)
    return response


@require_safe
def export_codes(request, char_id):
    """The build as the codes other places read, for its owner, with what each leaves out."""
    char = get_char_or_raise(request, char_id)
    found = wakfu_outside_codes.codes(char)
    if found is None:
        return JsonResponse({'error': 'no choices'}, status=404)
    forge, deck = found
    response = JsonResponse({'wakforge': forge._asdict(), 'deck': deck._asdict()})
    response['X-Robots-Tag'] = 'noindex'
    if forge.code:
        export_count.count(request, export_count.WAKFORGE, char.pk, char.game_version)
    return response
