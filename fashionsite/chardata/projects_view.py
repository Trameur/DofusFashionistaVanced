# -*- coding: utf-8 -*-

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

from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.utils.translation import get_language
from django.views.decorators.http import require_http_methods, require_POST
import json
import pickle

from chardata import wakfu_enchant
from chardata.aim_choice import without_aim
from chardata.anon_projects import forget_anon_char, remember_anon_char
from chardata.build_card import forget_cards
from chardata.build_name import COPY_SUFFIXES
from chardata.char_blobs import read_char_blob
from chardata.create_project_view import project_cap_reached
from chardata.encoded_char_id import decode_char_id
from chardata.fashionista_build_view import _caller as trusted_client_address
from chardata.guest_replace import guest_replace_asked
from chardata.just_deleted import builds_just_deleted, forget_deleted, remember_deleted
from chardata.models import CharBaseStats, Char
from chardata.rate_limit import hits, note_hit
from chardata.served_versions import is_served
from chardata.solution_view import shared_build_path
from chardata.util import get_char_or_raise, HttpResponseText, safe_int, version_reverse
from chardata.version_copy import (copy_build, copy_publishes, crosses_games,
                                   guest_holds_a_build_there, version_path)
from fashionistapulp.game_versions import DEFAULT_VERSION, sibling_versions

GUEST_COPY_WINDOW = 60 * 60
GUEST_COPIES_PER_IP = 10
GUEST_COPIES_ALL = 300


@require_POST
def delete_projects(request):
    projects_json = request.POST.get('projects', None)
    if projects_json is None:
        return HttpResponseText('error')
    try:
        projects = json.loads(projects_json)
    except (ValueError, TypeError, RecursionError):
        return HttpResponseText('error')
    if not isinstance(projects, list):
        return HttpResponseText('error')
    deleted = []
    for proj_id in dict.fromkeys(safe_int(project) for project in projects):
        char = get_char_or_raise(request, proj_id)
        char.deleted = True
        char.save()
        forget_anon_char(request, char.pk)
        forget_cards([char.pk])
        deleted.append(char.pk)
        remember_deleted(request, deleted)
    return HttpResponseText('ok')


@require_POST
def restore_projects(request):
    for char in builds_just_deleted(request):
        if project_cap_reached(request.user, char.game_version):
            return HttpResponseRedirect(version_reverse(request, 'load_projects_error', 'too_many'))
        char.deleted = False
        char.save()
        if request.user.is_anonymous:
            remember_anon_char(request, char)
    forget_deleted(request)
    return HttpResponseRedirect(version_reverse(request, 'load_projects'))


@require_POST
def duplicate_project(request):
    if request.user is None or request.user.is_anonymous:
        return HttpResponseText('error')

    project_id_json = request.POST.get('project_id', None)
    if project_id_json is None:
        return HttpResponseText('error')
    try:
        proj_id_to_copy = json.loads(project_id_json)
    except (ValueError, TypeError):
        return HttpResponseText('error')
    # get_char_or_raise is what every other route on someone's own build uses.
    get_char_or_raise(request, proj_id_to_copy)
    worked = _unchecked_duplicate_project(request, proj_id_to_copy)
    if worked:
        return HttpResponseText('ok')
    else:
        return HttpResponseText('too_many')

def _list_url(request, char, name, *args):
    """The build list a copy lands on; the list of one game shows no build of the other."""
    if crosses_games(char.game_version, getattr(request, 'game_version', DEFAULT_VERSION)):
        return version_path(char.game_version, name, *args)
    return version_reverse(request, name, *args)


@require_POST
def duplicate_my_project(request, char_id):
    if request.user is None or request.user.is_anonymous:
        raise PermissionDenied

    # "my" was the only thing saying so: the id came straight off the URL and
    # nothing checked the owner. A stranger's build is duplicate_someones_
    # project's business, and only when it is shared by link.
    char = get_char_or_raise(request, char_id)
    copy = _unchecked_duplicate_project(request, char_id)
    if copy:
        return HttpResponseRedirect(_list_url(request, char, 'load_a_project', copy.id))
    else:
        return HttpResponseRedirect(_list_url(request, char, 'load_projects_error', 'too_many'))


def _guest_copy_limits(request):
    address = trusted_client_address(request)
    return (('guest-copy-ip:%s' % address, GUEST_COPIES_PER_IP),
            ('guest-copy-all', GUEST_COPIES_ALL))


def _guest_copy_limit_reached(request):
    return any(hits(key, GUEST_COPY_WINDOW) >= ceiling
               for key, ceiling in _guest_copy_limits(request))


def _note_guest_copy(request):
    for key, _ceiling in _guest_copy_limits(request):
        note_hit(key, GUEST_COPY_WINDOW)


@require_http_methods(['GET', 'HEAD', 'POST'])
def duplicate_someones_project(request, encoded_char_id):
    char_id = decode_char_id(encoded_char_id)
    if char_id is None:
        raise PermissionDenied

    char = get_object_or_404(Char, pk=char_id)
    if not char.link_shared or char.deleted:
        raise PermissionDenied
    if not is_served(char.game_version):
        raise Http404

    if request.method != 'POST':
        return HttpResponseRedirect(shared_build_path(char))

    signed_out = (request.user is None or request.user.is_anonymous)
    if signed_out and _guest_copy_limit_reached(request):
        return HttpResponseRedirect(_list_url(request, char, 'load_projects_error', 'copy_limit'))
    asked = guest_replace_asked(request, char.game_version)
    if asked is not None:
        return asked

    copy = _unchecked_duplicate_project(request, char_id)
    if copy:
        if signed_out:
            _note_guest_copy(request)
        return HttpResponseRedirect(_list_url(request, char, 'load_a_project', copy.id))
    else:
        return HttpResponseRedirect(_list_url(request, char, 'load_projects_error', 'too_many'))

def _drop_the_aim(char):
    options = read_char_blob(char.options, {}, 'options', char)
    kept = without_aim(options)
    if kept != options:
        char.options = pickle.dumps(kept)


def _unchecked_duplicate_project(request, proj_id_to_copy):
    signed_out = (request.user is None or request.user.is_anonymous)
    
    char_to_copy = get_object_or_404(Char, pk=proj_id_to_copy)
    if not signed_out:
        # The project cap is per game version.
        if project_cap_reached(request.user, char_to_copy.game_version):
            return None
    
    # Refetched: the copy is made by clearing the pk of this instance.
    char_to_duplicate = get_object_or_404(Char, pk=proj_id_to_copy)
    new_char = char_to_duplicate;
    new_char.owner = None if signed_out else request.user
    new_char.pk = None;
    suffix = COPY_SUFFIXES.get((get_language() or 'en')[:2], COPY_SUFFIXES['en'])
    name_limit = Char._meta.get_field('name').max_length
    new_char.name = char_to_duplicate.name[:name_limit - len(suffix)] + suffix
    new_char.link_shared = False
    new_char.auto_publish = copy_publishes(request, char_to_copy)
    new_char.view_count = 0
    if signed_out or char_to_copy.owner_id != request.user.id:
        _drop_the_aim(new_char)
        if new_char.game_version == 'wakfu':
            wakfu_enchant.drop_the_story(new_char)
    new_char.save()
    
    stats = CharBaseStats.objects.filter(char_id__exact=proj_id_to_copy)
    if len(stats) > 0:
        for stat in stats:
            new_stat = stat;
            new_stat.pk = None;
            new_stat.char = new_char;
            new_stat.save()
    
    if signed_out:
        remember_anon_char(request, new_char)
    
    return new_char


def _copy_to_version(request, char, guest_capped=False):
    target = request.POST.get('version', '')
    if crosses_games(char.game_version, target):
        return HttpResponseRedirect(version_path(char.game_version, 'load_projects_error',
                                                 'other_game'))
    if target not in sibling_versions(char.game_version):
        raise Http404
    if guest_holds_a_build_there(request, target):
        return HttpResponseRedirect(version_path(target, 'load_projects_error',
                                                 'guest_has_one'))
    capped = guest_capped and (request.user is None or request.user.is_anonymous)
    if capped and _guest_copy_limit_reached(request):
        return HttpResponseRedirect(version_path(target, 'load_projects_error',
                                                 'copy_limit'))
    new_char, _missing = copy_build(request, char, target)
    if new_char is None:
        return HttpResponseRedirect(version_path(target, 'load_projects_error',
                                                 'too_many'))
    if capped:
        _note_guest_copy(request)
    return HttpResponseRedirect(version_path(target, 'load_a_project', new_char.id))


@require_POST
def copy_my_build_to_version(request, char_id):
    return _copy_to_version(request, get_char_or_raise(request, char_id))


@require_POST
def copy_someones_build_to_version(request, encoded_char_id):
    char_id = decode_char_id(encoded_char_id)
    if char_id is None:
        raise PermissionDenied
    char = get_object_or_404(Char, pk=char_id)
    if not char.link_shared or char.deleted:
        raise PermissionDenied
    return _copy_to_version(request, char, guest_capped=True)
