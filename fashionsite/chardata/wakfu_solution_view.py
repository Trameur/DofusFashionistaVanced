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

"""The Wakfu result page and the actions on it."""

import contextlib
import dataclasses
import logging
import math
import time

from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import Http404, HttpResponseRedirect
from django.urls import NoReverseMatch, reverse
from django.utils.translation import gettext, gettext_lazy
from django.views.decorators.http import require_POST

from chardata import wakfu_build_options, wakfu_build_tools, wakfu_builds, wakfu_deck
from chardata import wakfu_enchant
from chardata import wakfu_search
from chardata import wakfu_solution
from chardata import wakfu_solution_page
from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_game_text
from chardata.build_name import display_name
from chardata.build_saves import locks_the_build
from chardata.closest_set import limits_mark
from chardata.encoded_char_id import decode_char_id
from chardata.fashion_action import GUARD_BUDGET_SECONDS, deadline_in, fashion
from chardata.long_search import (ACTIVE, CHANGE, CLOSEST, CONTINUE, expire, hand_failure_to,
                                  job_args, latest, without_set)
from chardata.long_search_view import changed_page, queued_or
from chardata.pagination import pagination_items
from chardata.search_effort import EFFORT_BY_KEY, chosen_level
from chardata.solver_slots import SolverRefused, refused_response, solver_turn
from chardata.solution import wears_something
from chardata.wakfu_encyclopedia_view import SITE_ORIGIN
from chardata.util import (get_char_encoded_or_raise, get_char_or_raise, remove_cache_for_char,
                           safe_int, set_response, shared_build_path)
from fashionistapulp import wakfu_companions
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import get_supported_language
from fashionistapulp.wakfu_slots import COMPANION_SLOTS, SOLVED_SLOTS

logger = logging.getLogger(__name__)

FAILURES = 'wakfu_no_set'
FAILURES_KEPT = 10
PICKER_PAGE_SIZE = 24
TOO_HIGH_SHOWN = 5

# ?done= of a redirect to the result page
NOTES = {
    'changed': gettext_lazy('Piece changed. Runes, sublimations, aptitudes and passives were '
                            'chosen again around it. Put the previous piece back and the set you '
                            'had comes back as it was.'),
    'added': gettext_lazy('Piece added. Runes, sublimations, aptitudes and passives were '
                          'chosen again around it. Take it off and the set you had comes back '
                          'as it was.'),
    'removed': gettext_lazy('Piece taken off. Runes, sublimations, aptitudes and passives were '
                            'chosen again without it. Put it back and the set you had comes '
                            'back as it was.'),
    'put_back': gettext_lazy('This is the set you had with these pieces, with the same runes, '
                             'sublimations, aptitudes and passives.'),
    'above_level': gettext_lazy('Nothing was changed: this piece needs a higher level than the '
                                'one of the build.'),
    'change_infeasible': gettext_lazy(
        'Nothing was changed: with this change, no build keeps every rule. A condition of '
        'another piece may break, or the build no longer reaches the range you asked for.'),
    'second_relic': gettext_lazy('Nothing was changed: only one relic at a time, and this set '
                                 'already wears one. Change that one first.'),
    'second_epic': gettext_lazy('Nothing was changed: only one epic at a time, and this set '
                                'already wears one. Change that one first.'),
    'change_time': gettext_lazy('Nothing was changed: time ran out before a build was found '
                                'with this change.'),
    'change_moved': gettext_lazy('Nothing was changed: another search stored a set for this '
                                 'build in the meantime.'),
    'change_waits': gettext_lazy('Nothing was changed: another search is running for this build. '
                                 'Wait for it to end, then make your change again.'),
    'choices': gettext_lazy('One of your choices is missing, no longer exists in the game or '
                            'conflicts with another one. Go through them again.'),
    'crash': gettext_lazy('Something went wrong on our side. Your choices are safe: '
                          'search again.'),
    'better': gettext_lazy('The longer search found a better set.'),
    'no_better': gettext_lazy('The longer search found no better set.'),
    'shorter': gettext_lazy('This result comes from a Standard search, because the longer one '
                            'you asked for could not start. Try it again later.'),
    'locked': gettext_lazy('Piece locked: the next searches keep it.'),
    'lock_clash': gettext_lazy('Nothing was changed: this piece cannot be locked together with the '
                               'ones you locked before. Unlock one of them first.'),
    'cannot_wear': gettext_lazy('Nothing was changed: this character cannot wear this piece '
                                'as it is.'),
    'unlocked': gettext_lazy('Piece unlocked.'),
    'forbidden': gettext_lazy('Piece forbidden: the next searches leave it out.'),
    'allowed': gettext_lazy('Piece allowed again.'),
    'kept': gettext_lazy('The closest set is now the set of this build.'),
}
WORN_WITH = 'worn_with'
CHANGE_NOTES = {wakfu_search.TIME: 'change_time', wakfu_search.CRASH: 'crash'}
# ?closest= of a redirect to the page of a failed search
CLOSEST_NOTES = {
    wakfu_search.TIME: gettext_lazy('The closest set was not found in the time allotted.'),
    wakfu_search.INFEASIBLE: gettext_lazy(
        'Even without your minimums, no set keeps the rest of your choices. Unlock a piece or '
        'allow more of them.'),
    wakfu_search.CHOICES: NOTES['choices'],
    wakfu_search.CRASH: NOTES['crash'],
}


def _to(name, char, note=None, slot=None, pair=None):
    """slot: the note is about this piece, so the page opens on it."""
    query = '?done=' + note if note else ''
    if pair:
        query += '&piece=%d&other=%d' % pair
    if note and slot:
        query += '&slot=%s#slot-%s' % (slot, slot)
    return HttpResponseRedirect(reverse('wakfu:' + name, args=(char.id,)) + query)


def _page_url(name, char):
    """The address of another Wakfu page of the build, None while the site lacks it."""
    try:
        return reverse('wakfu:' + name, args=(char.id,))
    except NoReverseMatch:
        return None


def _remember_failure(request, char, cause, key):
    held = dict(request.session.get(FAILURES) or {})
    held.pop(str(char.id), None)
    held[str(char.id)] = {'cause': cause, 'key': key}
    request.session[FAILURES] = dict(list(held.items())[-FAILURES_KEPT:])


def _forget_failure(request, char):
    held = dict(request.session.get(FAILURES) or {})
    if held.pop(str(char.id), None) is not None:
        request.session[FAILURES] = held


def _failure(request, char, key):
    """The cause of the last search without a set, while the choices are the same."""
    held = (request.session.get(FAILURES) or {}).get(str(char.id))
    if held and held['key'] == key:
        return held['cause']
    job = without_set(char)
    if job is None:
        return None
    # The visitor left before the end, so no page handed them the failure
    hand_failure_to(request, char, job)
    held = (request.session.get(FAILURES) or {}).get(str(char.id))
    return held['cause'] if held and held['key'] == key else None


def _keep(char, found, store, key, replacing=None, answer=None):
    """Stores a set, through the search queue's own store when it runs the solve, with the
    redirect that will say so."""
    if store is not None:
        return store(char, None, found, replacing, answer)
    return wakfu_search.keep(char, found, replacing, key=key)


def solve(request, char, deadline, fresh=False, scale=1, store=None):
    """The Wakfu branch of /fashion/, inside its solver turn: solves, stores and redirects."""
    key = None
    try:
        asked = wakfu_search.Search(char)
        key = asked.key
        try:
            found = wakfu_search.search(asked, deadline, fresh, scale)
            if not _keep(char, found, store, key) and store is None:
                return changed_page(request, char)
        except wakfu_search.NoSet as none:
            if (none.cause == wakfu_search.INFEASIBLE and asked.arguments['minimums']
                    and deadline - time.monotonic() > wakfu_search.CLOSEST_LEAST_SECONDS):
                with contextlib.suppress(wakfu_search.NoSet):
                    wakfu_search.closest(asked, deadline)
            raise
    except wakfu_search.NoSet as none:
        if store is None and key is not None and not wakfu_search.still_asked(char, key):
            return changed_page(request, char)
        _remember_failure(request, char, none.cause, key)
        return _to('infeasible', char)
    _forget_failure(request, char)
    return _to('solution', char)


def _within_reach(choices, held):
    """The choices with each minimum the closest set misses moved to what it reaches."""
    reached = {key: math.floor(total) for key, _asked, total in held.shortfalls}
    minimums = {key: reached.get(key, asked) for key, asked in choices.minimums.items()
                if reached.get(key, 1) > 0}
    return dataclasses.replace(choices, minimums=minimums, proposed=tuple(
        key for key in choices.proposed if key not in reached))


@locks_the_build
def _lower_the_minimums(request, char_id):
    """Whether the minimums the closest set misses were moved to what it reaches."""
    char = get_char_or_raise(request, char_id)
    held = _closest_held(char, wakfu_search.key_now(char))
    if held is None or not held.shortfalls:
        return False
    lowered = _within_reach(wakfu_build_options.read(char), held)
    if request.POST.get('lower_minimums') != limits_mark(lowered.minimums):
        return False
    wakfu_build_options.revise(char, lambda choices: _within_reach(choices, held))
    return True


@require_POST
def search_again(request, char_id):
    if request.POST.get('lower_minimums') and not _lower_the_minimums(request, char_id):
        return HttpResponseRedirect(reverse('wakfu:infeasible', args=(char_id,)))
    return fashion(request, char_id, seed=1)


def _can_continue(char, stored):
    return (stored is not None and wakfu_solution_page.can_go_on(stored)
            and wakfu_search.key_now(char) == stored.key)


def _continue(char, _args, deadline, store):
    stored = wakfu_solution.read(char)
    if not _can_continue(char, stored):
        return _to('solution', char)
    try:
        asked = wakfu_search.Search(char)
        found, better = wakfu_search.search_on(asked, stored, deadline)
    except wakfu_search.NoSet as none:
        return _to('solution', char, 'crash' if none.cause == wakfu_search.CRASH
                   else 'no_better')
    done = _to('solution', char, 'better' if better else 'no_better')
    if found is not stored:
        if not _keep(char, found, store, asked.key, bytes(char.minimal_solution), done):
            return _to('solution', char)
        remove_cache_for_char(char.id)
    return done


def _closest(char, _args, deadline, _store):
    try:
        wakfu_search.closest(wakfu_search.Search(char), deadline)
    except wakfu_search.NoSet as none:
        logger.info('no closest set for char %s: %s', char.id, none.cause)
        return HttpResponseRedirect(reverse('wakfu:infeasible', args=(char.id,))
                                    + '?closest=' + none.cause)
    return _to('infeasible', char)


def _change(char, args, deadline, store):
    item_id = args['item']
    stored = wakfu_solution.read(char)
    if stored is None:
        return _to('solution', char)
    try:
        asked = wakfu_search.Search(char)
    except wakfu_search.NoSet:
        return _to('solution', char, 'choices')
    note = ('removed' if item_id is None
            else 'changed' if args['slot'] in stored.item_per_slot else 'added')
    if wakfu_search.worn_before(asked, stored, wakfu_search.with_piece(
            asked.structure, stored, args['slot'], item_id)):
        note = 'put_back'
    try:
        found = wakfu_search.change_piece(asked, stored, args['slot'], item_id, deadline)
    except wakfu_search.NoSet as none:
        return _to('solution', char, CHANGE_NOTES.get(none.cause, 'change_infeasible'),
                   args['slot'])
    done = _to('solution', char, note, args['slot'])
    if not _keep(char, found, store, asked.key, bytes(char.minimal_solution), done):
        return _to('solution', char, 'change_moved', args['slot'])
    remove_cache_for_char(char.id)
    return done


RUNS = {CONTINUE: _continue, CLOSEST: _closest, CHANGE: _change}


def run_queued(kind, char, args, store):
    """What a search of the queue other than /fashion/ answers, run by its worker."""
    return RUNS[kind](char, args, deadline_in(GUARD_BUDGET_SECONDS), store)


def _queued(request, char, kind, args=None):
    """The wait page of the search, or its answer when there is no queue."""
    def in_request():
        deadline = deadline_in(GUARD_BUDGET_SECONDS)
        try:
            with solver_turn(request, char):
                return RUNS[kind](char, args or {}, deadline, None)
        except SolverRefused as refused:
            return refused_response(request, char, refused.reason)

    return queued_or(request, char, kind, args, in_request)


@require_POST
def continue_search(request, char_id):
    char = get_char_or_raise(request, char_id)
    if not _can_continue(char, wakfu_solution.read(char)):
        return _to('solution', char)
    return _queued(request, char, CONTINUE)


def _closest_held(char, key):
    if key is None:
        return None
    return wakfu_solution.MEMORY.get(
        wakfu_search.closest_key(key, wakfu_build_options.read(char)), wakfu_solution.CLOSEST)


@require_POST
def find_closest_set(request, char_id):
    char = get_char_or_raise(request, char_id)
    key = wakfu_search.key_now(char)
    if key is None or _closest_held(char, key) is not None:
        return _closest(char, None, deadline_in(GUARD_BUDGET_SECONDS), None)
    return _queued(request, char, CLOSEST)


@require_POST
def keep_closest_set(request, char_id):
    char = get_char_or_raise(request, char_id)
    key = wakfu_search.key_now(char)
    held = _closest_held(char, key)
    if held is None:
        return _to('infeasible', char)
    if not wakfu_search.keep(char, held, key=key):
        return changed_page(request, char)
    _forget_failure(request, char)
    remove_cache_for_char(char.id)
    return _to('solution', char, 'kept')


def infeasible(request, char_id):
    """Why the last search gave no set, with the closest one when it was found."""
    char = get_char_or_raise(request, char_id)
    key = wakfu_search.key_now(char)
    cause = _failure(request, char, key)
    if cause is None:
        return _to('solution', char)
    structure = get_structure(data.GAME_VERSION)
    language = get_supported_language()
    choices = wakfu_build_options.read(char)
    minimums = [] if cause == wakfu_search.CHOICES or choices is None else [
        dict(zip(('name', 'is_game'), wakfu_solution_page.stat_label(one, language)), asked=asked)
        for one, asked in sorted(choices.minimums.items())]
    held = (_closest_held(char, key)
            if cause == wakfu_search.INFEASIBLE and minimums else None)
    missed = None if held is None else {one for one, _asked, _reached in held.shortfalls}
    own = [] if not minimums else [
        '%s %d' % (wakfu_solution_page.stat_label(one, language)[0], choices.minimums[one])
        for one in choices.proposed if missed is None or one in missed]
    context = _context(request, char)
    context.update({
        'running_url': _running_url(char),
        'cause': cause, 'minimums': minimums, 'proposed': ', '.join(own),
        'no_spell': (cause == wakfu_search.CHOICES and choices is not None and not choices.locked
                     and not wakfu_build_options.problems(structure, char.level, choices)),
        'closest': wakfu_solution_page.build(structure, held, language) if held else None,
        'lower_mark': (limits_mark(_within_reach(choices, held).minimums)
                       if held and held.shortfalls else None),
        'keep_publishes': (request.user.is_authenticated and char.owner_id == request.user.pk
                           and char.auto_publish and not char.link_shared and wears_something(held)),
        'enchanted': _is_enchanted(char),
        'min_item_level': choices.min_item_level if choices is not None else 0,
        'note': (NOTES['shorter'] if cause == wakfu_search.TIME
                 and request.GET.get('done') == 'shorter' else None),
        'closest_failed': CLOSEST_NOTES.get(request.GET.get('closest')),
        'has_set': wakfu_solution.read(char) is not None,
        'game_text_lang': wakfu_solution_page.text_language(language),
    })
    return set_response(request, 'chardata/wakfu/no_set.html', context)


def _is_enchanted(char):
    snap = wakfu_enchant.stored_result(char)
    return snap is not None and wakfu_enchant.is_edited(char, snap)


def _name_says_class(context):
    return context['name'].startswith('%s %s' % (context['class_name'], context['level']))


def _running_url(char):
    job = latest(char)
    if job is None or job.state not in ACTIVE:
        return None
    expire()
    job.refresh_from_db()
    return _page_url('long_search_wait', char) if job.state in ACTIVE else None


def _context(request, char):
    effort = EFFORT_BY_KEY[chosen_level(request)]
    return {
        'request': request, 'user': request.user, 'char': char, 'char_id': char.id,
        'name': char.char_name or display_name(char), 'noindex': True,
        'setup_url': _page_url('project_setup', char),
        'budget': GUARD_BUDGET_SECONDS,
        'again_budget': GUARD_BUDGET_SECONDS * effort.scale,
        'again_effort': effort.label if effort.scale > 1 else None,
        **wakfu_build_tools.piece_source(request, char),
    }


def _card(char, context):
    """The three cards of a build, their links and what they are a picture of."""
    from chardata.solution_view import _build_card_params
    level = '%s %d' % (gettext('lvl'), context['level'])
    return dict(
        _build_card_params(char, context['owner_alias'], context['owner_supporter']),
        card_alt='%s \u00b7 %s %s' % (context['name'], context['class_name'], level),
        initial_link=SITE_ORIGIN + shared_build_path(char) if char.link_shared else '')


def _main_action(origin, can_go_on, moved):
    """A new search on a finished or closest set gives the same one: the choices come first."""
    if moved or origin in (wakfu_solution.EDITED, wakfu_solution.IMPORTED):
        return 'again'
    return 'continue' if can_go_on else 'choices'


def _hand_changes(char, stored):
    """What the last search did of the player's own enchantment, in a sentence, or None."""
    found = wakfu_enchant.after_search(char, stored)
    if found is None:
        return None
    kept, lost = found
    if not kept:
        return gettext('The changes made by hand belonged to an earlier set. This one wears the '
                       'runes, sublimations and aptitudes the search chose.')
    names = {'kept': ', '.join(str(
        wakfu_solution_page.LEFT_OUT_SYSTEMS['aptitudes'] if one == wakfu_enchant.APTITUDES
        else wakfu_solution_page.SLOT_NAMES[one]) for one in kept)}
    if lost:
        return gettext('Changes made by hand that this new set keeps: %(kept)s. The others no '
                       'longer fit it.') % names
    return gettext('This new set keeps the changes made by hand: %(kept)s.') % names


def _other_deck(char, stored):
    """Whether the deck saved on the spells page has other passives than the set."""
    deck = wakfu_deck.read(char)
    return deck != wakfu_deck.Deck() and set(deck.passives) != set(stored.passives)


def _worn_with_note(request):
    structure = get_structure(data.GAME_VERSION)
    piece, other = (structure.get_item_by_id(safe_int(request.GET.get(name), None))
                    for name in ('piece', 'other'))
    if piece is None or other is None or other.id not in getattr(piece, 'worn_with', ()):
        return None
    names = wakfu_solution_page.named([piece.id, other.id], get_supported_language())
    return wakfu_build_options.WORN_WITH_TEXT % dict(
        zip(('piece', 'other'), (one['name'] for one in names)))


def _note(request, can_go_on):
    done = request.GET.get('done')
    if done == WORN_WITH:
        return _worn_with_note(request)
    return None if done == 'shorter' and not can_go_on else NOTES.get(done)


def solution(request, char_id):
    char = get_char_or_raise(request, char_id)
    stored = wakfu_solution.read(char)
    context = _context(request, char)
    if stored is None:
        if _failure(request, char, wakfu_search.key_now(char)) is not None:
            return _to('infeasible', char)
        context['running_url'] = _running_url(char)
        context['start_now'] = not char.minimal_solution and not context['running_url']
        return set_response(request, 'chardata/wakfu/no_set.html', context)
    structure = get_structure(data.GAME_VERSION)
    language = get_supported_language()
    choices = wakfu_build_options.read(char)
    locked = [ident for ident, _position in choices.locked] if choices else []
    forbidden = list(choices.forbidden) if choices else []
    context.update(wakfu_solution_page.build(
        structure, wakfu_enchant.edited_solution(structure, char, stored), language, locked))
    context['name_says_class'] = _name_says_class(context)
    worn = {slot['piece']['id'] for slot in context['slots'] if slot['piece']}
    choices_moved = wakfu_search.key_now(char) != stored.key
    context.update({
        'is_owner': True,
        'running_url': _running_url(char),
        'main_action': _main_action(stored.origin, context['can_go_on'],
                                    choices_moved or context['data_moved']),
        'enchant_url': _page_url('enchant', char),
        'spells_url': _page_url('spells', char),
        'note': _note(request, context['can_go_on']),
        'note_slot': request.GET.get('slot') if request.GET.get('slot') in SOLVED_SLOTS else None,
        'choices_moved': choices_moved,
        'failed_url': (_page_url('infeasible', char) if choices_moved and _failure(
            request, char, wakfu_search.key_now(char)) is not None else None),
        'locked_elsewhere': wakfu_solution_page.named(
            [ident for ident in locked if ident not in worn], language),
        'forbidden': wakfu_solution_page.named(forbidden, language),
        'forbidden_ids': forbidden,
        'hand_changes': _hand_changes(char, stored),
        'nothing_more_to_take': (stored.origin in (wakfu_solution.SEARCH,
                                                   wakfu_solution.CLOSEST)
                                 and not context['enchanted']),
        'other_deck': _other_deck(char, stored),
        'points_left': any(group['left'] for group in context['aptitude_groups']),
        'manual_points': choices is not None and isinstance(choices.aptitudes, dict),
        'share_url': (SITE_ORIGIN + shared_build_path(char)
                      if char.link_shared else ''),
    })
    context.update(wakfu_build_tools.facts(request, char, True))
    context.update(_card(char, context))
    return set_response(request, 'chardata/wakfu/solution.html', context)


def solution_linked(request, char_name, encoded_char_id):
    try:
        char = get_char_encoded_or_raise(encoded_char_id)
    except PermissionDenied:
        return _to('solution', get_char_or_raise(request, decode_char_id(encoded_char_id)))
    if char.game_version != data.GAME_VERSION:
        raise Http404
    stored = wakfu_solution.read(char)
    if stored is None:
        raise Http404
    # Counted by page_seen_view once a browser reports having shown the page
    if char.owner_id is None or char.owner_id != request.user.pk:
        request.seen_build = encoded_char_id
    context = _context(request, char)
    structure = get_structure(data.GAME_VERSION)
    context.update(wakfu_solution_page.build(
        structure, wakfu_enchant.edited_solution(structure, char, stored),
        get_supported_language()))
    context['name_says_class'] = _name_says_class(context)
    context.update(wakfu_build_tools.facts(request, char, False))
    context.update(_card(char, context))
    context.update({'is_owner': False, 'char_id': 0, 'noindex': False, 'shows_piece_source': False,
                    'spells_url': wakfu_builds.shared_page(char, 'spells_linked'),
                    'hreflang_urls': {},
                    'canonical_path': shared_build_path(char)})
    return set_response(request, 'chardata/wakfu/solution.html', context)


def _posted_item(request):
    item = get_structure(data.GAME_VERSION).get_item_by_id(
        safe_int(request.POST.get('item_id'), None))
    if item is None or item.removed:
        raise Http404
    return item


def _posted_id(request, held):
    """The posted item id: one the build already holds, even lost by the game, else a live one."""
    ident = safe_int(request.POST.get('item_id'), None)
    return ident if ident in held else _posted_item(request).id


def _slot_of(values):
    position = values.get('slot')
    if position not in SOLVED_SLOTS:
        raise Http404
    return position


def _worn_at(char, item_id):
    stored = wakfu_solution.read(char)
    return next((position for position, ident in stored.item_per_slot.items()
                 if ident == item_id), None) if stored is not None else None


def _clashes(char, before, after):
    """Whether the locks of after are refused together while those of before were not."""
    structure = get_structure(data.GAME_VERSION)
    return bool(wakfu_build_options.lock_clash(structure, char.level, after)
                and not wakfu_build_options.lock_clash(structure, char.level, before))


@require_POST
@locks_the_build
def set_item_locked(request, char_id):
    char = get_char_or_raise(request, char_id)
    choices = wakfu_build_options.read(char)
    if choices is None:
        raise Http404
    locking = request.POST.get('locked') == 'true'
    ident = _posted_id(request, () if locking else {one for one, _place in choices.locked})
    if locking:
        item = _posted_item(request)
        position = _slot_of(request.POST)
        _check_fits(item, position)
        if item.level > char.level:
            return _to('solution', char, 'above_level', position)
        if _clashes(char, choices, wakfu_build_options.lock(choices, item.id, position)):
            alone = wakfu_build_options.lock(
                dataclasses.replace(choices, locked=()), item.id, position)
            pairs = wakfu_build_options.locks_missing_a_forbidden(
                get_structure(data.GAME_VERSION), alone)
            if pairs:
                return _to('solution', char, WORN_WITH, position, pairs[0])
            unfit = wakfu_build_options.lock_clash(
                get_structure(data.GAME_VERSION), char.level, alone)
            return _to('solution', char, 'cannot_wear' if unfit else 'lock_clash', position)
        wakfu_build_options.revise(
            char, lambda held: wakfu_build_options.lock(held, item.id, position))
    else:
        wakfu_build_options.revise(
            char, lambda held: wakfu_build_options.unlock(held, ident))
    return _to('solution', char, 'locked' if locking else 'unlocked', _worn_at(char, ident))


@require_POST
@locks_the_build
def set_item_forbidden(request, char_id):
    char = get_char_or_raise(request, char_id)
    choices = wakfu_build_options.read(char)
    if choices is None:
        raise Http404
    forbidding = request.POST.get('forbidden') == 'true'
    ident = _posted_id(request, () if forbidding else choices.forbidden)
    change = wakfu_build_options.forbid if forbidding else wakfu_build_options.allow
    if forbidding:
        pairs = [pair for pair in wakfu_build_options.locks_missing_a_forbidden(
            get_structure(data.GAME_VERSION), change(choices, ident)) if pair[1] == ident]
        if pairs:
            return _to('solution', char, WORN_WITH, _worn_at(char, ident), pairs[0])
    wakfu_build_options.revise(char, lambda held: change(held, ident))
    return _to('solution', char, 'forbidden' if forbidding else 'allowed',
               _worn_at(char, ident))


def _check_fits(item, position):
    if (item.type, position) not in get_structure(data.GAME_VERSION).get_type_positions():
        raise Http404


def _shut_by(stored, position, item_id):
    """('relic' or 'epic', id) of the worn piece that keeps this one out, else None."""
    structure = get_structure(data.GAME_VERSION)
    kind = wakfu_solution_page.limited_kind(structure, item_id)
    if stored is None or kind is None:
        return None
    worn = wakfu_search.with_piece(structure, stored, position, item_id)
    return next(((kind, ident) for place, ident in worn.items() if place != position
                 and wakfu_solution_page.limited_kind(structure, ident) == kind), None)


def _picker_card(source, lines, structure, piece, level):
    return dict(wakfu_solution_page.piece_card(source, piece), level=level,
                lines=wakfu_solution_page.shown_lines(lines, piece, level),
                beside_another=wakfu_solution_page.unlimited_kind(structure, piece))


def _start_change(request, char, position, item_id):
    if wakfu_solution.read(char) is None:
        raise Http404
    if wakfu_search.key_now(char) is None:
        return _to('solution', char, 'choices')
    args = {'slot': position, 'item': item_id}
    response = _queued(request, char, CHANGE, args)
    # The queue answers with the active search of the build, whatever it does
    job = getattr(response, 'search', None)
    if job is not None and (job.kind != CHANGE or not args.items() <= job_args(job).items()):
        return _to('solution', char, 'change_waits', position)
    return response


@require_POST
def exchange(request, char_id):
    char = get_char_or_raise(request, char_id)
    position, item = _slot_of(request.POST), _posted_item(request)
    _check_fits(item, position)
    if position not in COMPANION_SLOTS and item.level > char.level:
        return _to('solution', char, 'above_level', position)
    shut = _shut_by(wakfu_solution.read(char), position, item.id)
    if shut is not None:
        return _to('solution', char, 'second_' + shut[0], position)
    return _start_change(request, char, position, item.id)


@require_POST
def remove(request, char_id):
    char = get_char_or_raise(request, char_id)
    return _start_change(request, char, _slot_of(request.POST), None)


def item_exchange(request, char_id):
    """The pieces a slot takes, to swap one in or to fill an empty slot."""
    char = get_char_or_raise(request, char_id)
    stored = wakfu_solution.read(char)
    if stored is None:
        return _to('solution', char)
    position = _slot_of(request.GET)
    language = get_supported_language()
    wanted = (request.GET.get('q') or '').strip()
    needle = data._normalized(wanted)
    structure = get_structure(data.GAME_VERSION)
    choices = wakfu_build_options.read(char)
    out = wakfu_build_options.rarities_out(choices) if choices is not None else ()
    with contextlib.closing(data.connect()) as conn:
        source = wakfu_game_text.TextSource(conn, language)
        top = wakfu_build_options.top_level(structure) if needle else char.level
        named = [one for one in wakfu_solution_page.candidates(conn, language, position, top)
                 if data.has_words(data._normalized(one.name), needle) and one.rarity not in out
                 and one.id != stored.item_per_slot.get(position)]
        found = [one for one in named
                 if position in COMPANION_SLOTS or one.level <= char.level]
        too_high = [one for one in reversed(named) if one not in found]
        page = Paginator(found, PICKER_PAGE_SIZE).get_page(request.GET.get('page', 1))
        lines = wakfu_solution_page.Lines(
            source, [('ITEM_EQUIP', ident) for ident in (
                *(one.id for one in page.object_list), stored.item_per_slot.get(position))
                if ident is not None], char.level)
        levels = (wakfu_companions.Levels(choices.pet_level, choices.mount_level,
                                           choices.item_levels)
                  if choices else wakfu_companions.Levels())
        cards = []
        for one in page.object_list:
            level = (wakfu_companions.level_of(levels, structure.get_item_by_id(one.id))
                     if position in COMPANION_SLOTS else None)
            card = _picker_card(source, lines, structure, one,
                                one.level if level is None else level)
            shut = _shut_by(stored, position, one.id)
            if shut is not None:
                card['shut_by'] = {'kind': shut[0], 'name': source.item_name(shut[1])}
            cards.append(card)
        page.object_list = cards
        worn = wakfu_solution_page.read_pieces(conn, source, stored.item_per_slot.values())
        held = worn.get(stored.item_per_slot.get(position))
        worn_piece = held and _picker_card(source, lines, structure, held,
                                           stored.levels.get(held.id, held.level))
        rarities_out = [source.rarity_name(number) for number in sorted(out)]
    query = request.GET.copy()
    query.pop('page', None)
    context = _context(request, char)
    context.update({
        'worn_piece': worn_piece, 'rarities_out': rarities_out,
        'too_high': too_high[:TOO_HIGH_SHOWN], 'too_high_more': too_high[TOO_HIGH_SHOWN:],
        'build_level': char.level,
        'past_limit': wakfu_solution_page.past_limit(structure, list(worn.values())),
        'slot': position, 'slot_name': wakfu_solution_page.SLOT_NAMES[position],
        'search_text': wanted, 'items_page': page, 'page_links': pagination_items(page),
        'page_query_prefix': query.urlencode() + '&',
        'game_text_lang': wakfu_solution_page.text_language(language),
    })
    return set_response(request, 'chardata/wakfu/item_picker.html', context)
