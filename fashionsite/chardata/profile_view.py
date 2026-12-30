# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Public profiles, follow actions and the build feed."""

import logging

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import IntegrityError
from django.db.models import Count, Q, Sum
from django.http import JsonResponse, Http404
from django.utils.translation import gettext as _, ngettext, npgettext
from django.views.decorators.http import require_POST

from chardata.encoded_char_id import encode_char_id
from chardata.models import BuildVote, Char, UserAlias, UserFollow, blobs_a_list_skips
from chardata.model_wrappers import char_build_label
from chardata.shared_builds_view import count_votes
from chardata.util import set_response, version_reverse
from chardata.public_name import default_public_name, shown_name, shown_names
from chardata.readable_versions import native_name
from chardata.served_versions import served_versions
from chardata.solution_view import _shared_build_slug
from chardata.supporters import badge_since
from chardata.url_language import SITE_URL
from chardata.version_copy import version_path


logger = logging.getLogger(__name__)
PROFILE_BUILDS_PAGE_SIZE = 20
FEED_BUILDS = 50


def _latest_builds(owner_ids, game_version, count):
    visible = Char.objects.filter(owner_id__in=owner_ids, link_shared=True, deleted=False,
                                  game_version=game_version).exclude(minimal_solution=b'')
    ids = list(visible.order_by('-modified_time', '-id').values_list('id', flat=True)[:count])
    rows = (visible.filter(id__in=ids).select_related('owner')
            .defer(*blobs_a_list_skips(game_version)).in_bulk())
    latest = [rows[i] for i in ids if i in rows]
    count_votes(latest)
    return latest


def _shared_by_version(owner_ids):
    """{version: (builds with a set, views)} of what these accounts share."""
    return {version: (builds, views or 0) for version, builds, views in
            Char.objects.filter(owner_id__in=owner_ids, link_shared=True, deleted=False)
            .order_by().values_list('game_version')
            .annotate(builds=Count('id', filter=~Q(minimal_solution=b'')), views=Sum('view_count'))}


def _elsewhere(shared, game_version, *route):
    """The same page on the other versions that have builds to show."""
    return [{'name': native_name(version), 'url': version_path(version, *route),
             'builds': '%d %s' % (shared[version][0], ngettext('shared build', 'shared builds',
                                                               shared[version][0]))}
            for version in served_versions()
            if version != game_version and shared.get(version, (0, 0))[0]]


def _followers(count):
    return '%d %s' % (count, npgettext('counter', 'follower', 'followers', count))


def _resolve_user(alias_or_username):
    """Look for a case-insensitive alias before falling back to the username."""
    matches = list(UserAlias.objects
                   .filter(alias__iexact=alias_or_username)
                   .select_related('user').order_by('pk')[:10])
    # The database collation folds case and accents.
    by_alias = next((row for row in matches if row.alias == alias_or_username),
                    matches[0] if matches else None)
    if by_alias and by_alias.alias:
        return by_alias.user
    try:
        user = User.objects.get(username__iexact=alias_or_username)
    except User.DoesNotExist:
        return None
    if default_public_name(user) != user.username:
        return None
    return user


def user_profile(request, alias):
    target = _resolve_user(alias)
    if target is None:
        raise Http404

    game_version = getattr(request, 'game_version', 'dofus3')
    latest = _latest_builds([target.id], game_version, PROFILE_BUILDS_PAGE_SIZE)

    builds = []
    for b in latest:
        encoded = encode_char_id(int(b.id))
        char_name = _shared_build_slug(b)
        builds.append({
            'char': b,
            'link': request.build_absolute_uri(
                version_reverse(request, 'solution_linked', char_name, encoded)),
            'like_count': b.like_count or 0,
            'favorite_count': b.favorite_count or 0,
            'view_count': b.view_count or 0,
            'build_name_translated': char_build_label(b),
        })

    total_likes_received = (BuildVote.objects
                            .filter(build__owner=target, build__link_shared=True,
                                    build__deleted=False, vote_type='like')
                            .count())
    total_favorites_received = (BuildVote.objects
                                .filter(build__owner=target, build__link_shared=True,
                                        build__deleted=False, vote_type='favorite')
                                .count())
    shared = _shared_by_version([target.id])
    follower_count = UserFollow.objects.filter(followed=target).count()
    following_count = UserFollow.objects.filter(follower=target).count()

    is_following = False
    is_self = False
    if request.user.is_authenticated:
        is_self = (request.user.id == target.id)
        if not is_self:
            is_following = UserFollow.objects.filter(
                follower=request.user, followed=target).exists()

    versionnee = game_version != 'dofus3'
    vide = not builds
    canonique = None
    if versionnee and vide:
        canonique = '%s/user/%s/' % (SITE_URL, alias)

    return set_response(request, 'chardata/user_profile.html', {
        'profile_user': target,
        'profile_display_name': shown_name(target),
        'supporter_since': badge_since(target),
        'canonical_url': canonique,
        'noindex': True,
        'builds': builds,
        'total_likes_received': total_likes_received,
        'total_favorites_received': total_favorites_received,
        'total_views': sum(views for _builds, views in shared.values()),
        'total_builds': shared.get(game_version, (0, 0))[0],
        'elsewhere': _elsewhere(shared, game_version, 'user_profile', alias) if vide else [],
        'followers': _followers(follower_count),
        'following_count': following_count,
        'is_following': is_following,
        'is_self': is_self,
    })


@login_required
@require_POST
def follow_user(request, user_id):
    if int(user_id) == request.user.id:
        return JsonResponse({'error': _('You cannot follow yourself')}, status=400)
    try:
        target = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return JsonResponse({'error': _('User not found')}, status=404)
    try:
        UserFollow.objects.create(follower=request.user, followed=target)
        created = True
    except IntegrityError:
        created = False
    follower_count = UserFollow.objects.filter(followed=target).count()
    return JsonResponse({'success': True, 'created': created,
                         'follower_count': follower_count,
                         'followers': _followers(follower_count)})


@login_required
def feed(request):
    game_version = getattr(request, 'game_version', 'dofus3')
    followed_ids = list(UserFollow.objects
                        .filter(follower=request.user)
                        .values_list('followed_id', flat=True))

    builds_data = []
    if followed_ids:
        latest = _latest_builds(followed_ids, game_version, FEED_BUILDS)
        names = shown_names({b.owner for b in latest if b.owner})

        for b in latest:
            encoded = encode_char_id(int(b.id))
            char_name = _shared_build_slug(b)
            creator = names.get(b.owner_id) or _('Anonymous')
            builds_data.append({
                'char': b,
                'link': request.build_absolute_uri(
                    version_reverse(request, 'solution_linked', char_name, encoded)),
                'creator': creator,
                'like_count': b.like_count or 0,
                'favorite_count': b.favorite_count or 0,
                'view_count': b.view_count or 0,
                'build_name_translated': char_build_label(b),
            })

    return set_response(request, 'chardata/feed.html', {
        'builds': builds_data,
        'follow_count': len(followed_ids),
        'elsewhere': (_elsewhere(_shared_by_version(followed_ids), game_version, 'feed')
                      if followed_ids and not builds_data else []),
    })


@login_required
@require_POST
def unfollow_user(request, user_id):
    deleted, _details = UserFollow.objects.filter(
        follower=request.user, followed_id=user_id).delete()
    target_id = int(user_id)
    follower_count = UserFollow.objects.filter(followed_id=target_id).count()
    return JsonResponse({'success': True, 'removed': bool(deleted),
                         'follower_count': follower_count,
                         'followers': _followers(follower_count)})
