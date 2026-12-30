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

import random
from datetime import datetime, time, timezone

from chardata.served_versions import is_served
from chardata.util import set_response, version_reverse
from chardata.build_name import fallback_name, is_placeholder
from chardata.data_versions import (build_patch_info, current_data_version, patch_key,
                                    patch_of, patch_started, previous_patch_window)
from chardata.character_look import CLASS_TO_BREED
from chardata.create_project_view import (has_too_many_projects, is_anon_cant_create,
                                          wants_to_publish)
from chardata.encoded_char_id import decode_char_id, encode_char_id
from chardata.model_wrappers import class_label
from chardata.models import CHAR_BLOBS, BuildVote, Char
from chardata.presets import DEFAULT_STYLE, ELEMENT_BOXES, NO_ELEMENT, NO_ELEMENT_LABEL, play_styles
from chardata.public_name import shown_names
from chardata.setup_preview import MAX_LEVEL
from chardata.smart_build import ASPECT_TO_NAME
from chardata.translation_util import LOCALIZED_CHARACTER_CLASSES, LOCALIZED_ELEMENTS
from chardata.version_compat import filter_classes_for_version
from chardata.views import user_has_projects
from chardata.wakfu_builds import class_picture

from django.conf import settings
from django.core.cache import cache
from django.db.models import (Case, Count, F, IntegerField, Max, OuterRef, Q, Subquery, Sum,
                              Value, When)
from django.db.models.functions import Coalesce, Least
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext as _
from fashionistapulp.dofus_constants import CHARACTER_CLASSES
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import get_supported_language
from chardata.image_store import get_image_url
from static_s3.templatetags.static_s3 import static


_ELEMENT_LOOK = {'str': ('earth', 'terre'), 'int': ('fire', 'feu'),
                 'cha': ('water', 'eau'), 'agi': ('air', 'air')}
FEATURED_BUILDS_COUNT = 12
FEATURED_BUILDS_CACHE_SECONDS = 30 * 60
_CLASS_AVATAR_DIRS = {'Bellaphone', 'Cra', 'Ecaflip', 'Eliotrope', 'Eniripsa', 'Enutrof',
                      'Feca', 'Foggernaut', 'Forgelance', 'Huppermage', 'Iop', 'Masqueraider',
                      'Osamodas', 'Ouginak', 'Pandawa', 'Rogue', 'Sacrier', 'Sadida', 'Sram',
                      'Xelor'}


def _featured_avatar(char):
    cls = char.char_class or ''
    if char.game_version == 'wakfu':
        return class_picture(cls)
    if cls not in _CLASS_AVATAR_DIRS:
        return static('chardata/QuestionMark-missing.png')
    idx = 1 + (int(char.id or 0) % 6)
    return static('chardata/designs/wizard/%s/myWizard%s%d.png' % (cls, cls, idx))


def quick_start_classes(game_version):
    """The classes of the version in the game's own order, each with its figure (None when the game files have none)."""
    offered = set(filter_classes_for_version(CHARACTER_CLASSES, game_version))
    ordered = sorted(offered, key=lambda key: (CLASS_TO_BREED.get(key, len(CLASS_TO_BREED) + 1), key))
    return [{'key': key,
             'label': LOCALIZED_CHARACTER_CLASSES.get(key, key),
             'figure': (static('chardata/designs/wizard/%s/myWizard%s1.png' % (key, key))
                        if key in _CLASS_AVATAR_DIRS else None),
             'initials': key[:2]}
            for key in ordered]


def quick_start_elements():
    """The choices the quick start accepts: the four elements, all of them, and none."""
    choices = []
    for key in ELEMENT_BOXES:
        look = _ELEMENT_LOOK.get(key)
        choices.append({'key': key,
                        'label': LOCALIZED_ELEMENTS[look[0]] if look else ASPECT_TO_NAME[key],
                        'title': ASPECT_TO_NAME[key],
                        'icon': static('chardata/originals/%s.webp' % look[1]) if look else None})
    choices.append({'key': NO_ELEMENT, 'label': _('None'), 'title': NO_ELEMENT_LABEL, 'icon': None})
    return choices


def _still_public(rows, game_version):
    """The cached rows whose build is still shared and not deleted, read again when it or its author's name changed."""
    if not rows:
        return rows
    cached = {decode_char_id(row['encoded_char_id']): row for row in rows}
    public = {pk: (modified, alias) for pk, modified, alias in
              Char.objects.filter(pk__in=cached, game_version=game_version, link_shared=True, deleted=False)
              .values_list('pk', 'modified_time', 'owner__useralias__alias')}
    kept = [pk for pk in cached if pk in public]
    changed = [pk for pk in kept if cached[pk].get('stamp', public[pk]) != public[pk]]
    cached.update((decode_char_id(row['encoded_char_id']), row) for row in _featured_rows(changed))
    return [cached[pk] for pk in kept]


def get_featured_builds(request, game_version):
    """Links and the anonymous name are built per request, never cached; a build deleted or unshared since is dropped."""
    if not is_served(game_version):
        return []
    cache_key = 'home_featured_builds:8:%s:%s' % (
        game_version, patch_of(current_data_version(game_version)))
    cached = cache.get(cache_key)
    if cached is None:
        cached = _score_featured_builds(game_version)
        cache.set(cache_key, cached, FEATURED_BUILDS_CACHE_SECONDS)
    return [dict(build,
                 name=build['name'] or fallback_name(build['char_class'], build['level']),
                 named=bool(build['name']),
                 owner=build['creator'],
                 class_label=class_label(build['char_class'], game_version),
                 creator=build['creator'] or _('Anonymous'),
                 link=version_reverse(request, 'solution_linked',
                                      build['char_name'],
                                      build['encoded_char_id']))
            for build in _still_public(cached, game_version)]


def _featured_versions(shared, game_version):
    """Solved versions of the current patch and of the latest recorded patch below it."""
    current = patch_of(current_data_version(game_version))
    if current is None:
        return [], []
    by_patch = {}
    for version in (shared.exclude(solved_version='').order_by()
                    .values_list('solved_version', flat=True).distinct()):
        by_patch.setdefault(patch_of(version), []).append(version)
    try:
        current_key = patch_key(current)
    except ValueError:
        return by_patch.get(current, []), []
    below = []
    for patch in by_patch:
        try:
            key = patch_key(patch)
        except ValueError:
            continue
        if key < current_key:
            below.append((key, patch))
    previous = max(below)[1] if below else None
    return by_patch.get(current, []), by_patch.get(previous, [])


def _typed_name(char):
    """The name the player typed, None when made up or only the class and level in some language."""
    stand_ins = set()
    for language, unused in settings.LANGUAGES:
        with translation.override(language):
            stand_ins.add(fallback_name(char.char_class, char.level).casefold())
    for name in (char.char_name, char.name):
        if not is_placeholder(name) and name.strip().casefold() not in stand_ins:
            return name
    return None


def _score_featured_builds(game_version):
    shared = (Char.objects
              .filter(link_shared=True, deleted=False, game_version=game_version)
              .exclude(minimal_solution=b''))
    current, previous = _featured_versions(shared, game_version)
    in_current = Q(solved_version__in=current)
    in_previous = Q(solved_version__in=previous)
    started = patch_started(game_version)
    if started is not None:
        # Not stamped, but its set changed during the current update
        in_current |= Q(solved_version='', stuff_time__gte=datetime.combine(
            started, time.min, timezone.utc))
    window = previous_patch_window(game_version)
    if window is not None:
        in_previous |= Q(solved_version='', stuff_time__gte=window[0],
                         stuff_time__lt=window[1])
    candidates = shared.filter(in_current | in_previous)
    votes = (BuildVote.objects.filter(build=OuterRef('pk')).order_by().values('build')
             .annotate(points=Sum(Case(When(vote_type='like', then=3),
                                       When(vote_type='favorite', then=5), default=0)))
             .values('points'))
    ids = list(candidates
               .annotate(tier=Case(When(in_current, then=Value(1)),
                                   default=Value(0), output_field=IntegerField()),
                         score=(Coalesce(Subquery(votes), 0)
                                + Least(F('view_count'), Value(50))))
               .order_by('-tier', '-score', F('solved_time').desc(nulls_last=True), '-id')
               .values_list('id', flat=True)[:FEATURED_BUILDS_COUNT])
    return _featured_rows(ids)


def _featured_rows(ids):
    if not ids:
        return []
    builds = sorted(Char.objects.filter(id__in=ids)
                    .select_related('owner').defer(*CHAR_BLOBS)
                    .annotate(owner_alias=F('owner__useralias__alias'),
                              like_count=Count(Case(When(buildvote__vote_type='like', then=1))),
                              favorite_count=Count(Case(
                                  When(buildvote__vote_type='favorite', then=1)))),
                    key=lambda b: ids.index(b.id))
    from chardata.solution_view import _shared_build_slug
    names = shown_names({b.owner for b in builds if b.owner})

    featured = []
    for b in builds:
        # Left as None rather than translated here: the name the reader sees
        # for an owner-less build is their language's word, not the cache's.
        creator = names.get(b.owner_id)
        featured.append({
            'name': _typed_name(b),
            'char_class': b.char_class,
            'level': b.level,
            'creator': creator,
            'like_count': b.like_count or 0,
            'favorite_count': b.favorite_count or 0,
            'view_count': b.view_count or 0,
            'char_name': _shared_build_slug(b),
            'encoded_char_id': encode_char_id(int(b.id)),
            'avatar': _featured_avatar(b),
            'patch': build_patch_info(b, has_solution=True),
            'stamp': (b.modified_time, b.owner_alias),
        })
    return featured

def home(request, char_id=0):
    items = []
    for unused in range(13):
        item_row = []
        for unused in range(13):
            item_obj = get_structure().get_random_item()
            item = {}
            item['name'] = item_obj.localized_names[get_supported_language()]
            item['file'] = static(get_image_url(get_structure().get_type_name_by_id(item_obj.type), item_obj.name))
            item_row.append(item)
        items.append(item_row)
    
    buttons = []
    if not is_anon_cant_create(request) and not has_too_many_projects(request) and len(buttons) < 3:
        button = {}
        button['pic'] = static('chardata/LoadProj2.png')
        button['label'] = _('Create a build')
        button['link'] = version_reverse(request, 'setup')
        button['class'] = get_button_pos(buttons)
        buttons.append(button)
    if user_has_projects(request) and len(buttons) < 3:
        button = {}
        button['pic'] = static('chardata/NewProj1.png')
        button['label'] = _('My builds')
        button['link'] = version_reverse(request, 'load_projects')
        button['class'] = get_button_pos(buttons)
        buttons.append(button)
    if request.user.is_anonymous and len(buttons) < 3:
        button = {}
        button['pic'] = static('chardata/Login1.png')
        button['label'] = _('Login')
        button['link'] = version_reverse(request, 'login_page')
        button['class'] = get_button_pos(buttons)
        buttons.append(button)
    if len(buttons) < 3:
        button = {}
        button['pic'] = static('chardata/Faq2.png')
        button['label'] = _('FAQ')
        button['link'] = version_reverse(request, 'faq')
        button['class'] = get_button_pos(buttons)
        buttons.append(button)
    if len(buttons) < 3:
        button = {}
        button['pic'] = static('chardata/About2.png')
        button['label'] = _('Help & About')
        button['link'] = version_reverse(request, 'about')
        button['class'] = get_button_pos(buttons)
        buttons.append(button)
    
    
    game_version = getattr(request, 'game_version', 'dofus3')
    featured_builds = get_featured_builds(request, game_version)

    return set_response(request,
                        'chardata/home.html',
                        {'request': request,
                         'home': True,
                         'items': items,
                         'buttons': buttons,
                         'featured_builds': featured_builds,
                         'quick_classes': quick_start_classes(game_version),
                         'quick_elements': quick_start_elements(),
                         'quick_styles': play_styles(game_version),
                         'quick_default_style': DEFAULT_STYLE,
                         'quick_level': MAX_LEVEL,
                         'quick_max_level': MAX_LEVEL,
                         'publish_default': wants_to_publish(request),
                         'user': request.user,
                         'char_id': char_id})

RANDOM_DRAWS = 200


def _drawn_ids(builds):
    """The ids of builds in random order, without sorting them in the database."""
    highest = Char.objects.aggregate(highest=Max('pk'))['highest'] or 0
    drawn = random.sample(range(1, highest + 1), min(RANDOM_DRAWS, highest))
    found = list(builds.filter(pk__in=drawn).order_by().values_list('pk', flat=True))
    random.shuffle(found)
    yield from found
    if len(drawn) < highest:
        others = list(builds.exclude(pk__in=drawn).order_by().values_list('pk', flat=True))
        random.shuffle(others)
        yield from others


def random_build(request):
    """Redirect to a random shared build of the current game version."""
    from chardata.shared_builds_view import _shared_chars, readable_build
    from chardata.solution_view import _shared_build_slug
    game_version = getattr(request, 'game_version', 'dofus3')
    builds = _shared_chars(game_version)
    for pk in _drawn_ids(builds):
        char = builds.filter(pk=pk).first()
        if char and readable_build(char):
            return HttpResponseRedirect(version_reverse(
                request, 'solution_linked', _shared_build_slug(char), encode_char_id(char.pk)))
    return HttpResponseRedirect(version_reverse(request, 'shared_builds'))


def get_button_pos(buttons):
    if len(buttons) == 0:
        return 'first-button'
    if len(buttons) == 1:
        return 'second-button'
    if len(buttons) == 2:
        return 'third-button'

def _process_post(post):
    post['message'] = _process_message(post['message'])
    return post

def _process_message(msg):
    return (msg.replace('[CREATE_PROJECT_LINK]',
                       reverse('setup'))
               .replace('[LOGIN_LINK]',
                       reverse('login_page'))
               .replace('[CONTACT_LINK]',
                       reverse('contact')))
