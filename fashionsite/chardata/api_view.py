# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Public read-only REST API, no auth, open CORS."""

from django.db.models import Count, Case, When, F, IntegerField, Value
from chardata import public_counts
from chardata.build_name import display_name
from chardata.char_blobs import read_char_blob
from chardata.data_versions import build_patch_info
from chardata.util import shared_build_path
from django.core.cache import cache
from django.db.models.functions import Least
from django.http import HttpResponse, JsonResponse
from django.utils.cache import get_cache_key, patch_cache_control
from django.views.decorators.cache import cache_page
from functools import wraps

from chardata.encoded_char_id import encode_char_id, decode_char_id
from chardata.models import BuildComment, BuildTag, Char, blobs_a_list_skips
from chardata.public_name import shown_names
from chardata.served_versions import served_versions
from chardata.shared_builds_view import count_votes
from chardata.url_language import SITE_URL

API_VERSION = 'v1'
MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 20


def _add_cors(response):
    response['Access-Control-Allow-Origin'] = '*'
    response['Access-Control-Allow-Methods'] = 'GET, OPTIONS'
    response['Access-Control-Allow-Headers'] = 'Content-Type'
    return response


def _json(data, status=200):
    return _add_cors(JsonResponse(data, status=status, json_dumps_params={'ensure_ascii': False}))


def _api_endpoint(view):
    """GET and OPTIONS with CORS on every answer; keep it above cache_page."""
    @wraps(view)
    def enveloppe(request, *args, **kwargs):
        if request.method == 'OPTIONS':
            return _add_cors(HttpResponse(status=204))
        if request.method not in ('GET', 'HEAD'):
            refus = _json({'error': 'method not allowed',
                           'allowed': ['GET', 'OPTIONS']}, status=405)
            refus['Allow'] = 'GET, OPTIONS'
            return refus
        return view(request, *args, **kwargs)
    return enveloppe


def _kept_while_public(view):
    """Keeps an answer for a minute, or until a build named in its build_ids is no longer public."""
    @wraps(view)
    def computed(request, *args, **kwargs):
        request.just_computed = True
        return view(request, *args, **kwargs)

    @wraps(view)
    def answered(request, *args, **kwargs):
        versions = served_versions()
        version = request.GET.get('game_version', 'dofus3')
        mark = public_counts.mark(version) if version in versions and not (args or kwargs) else ''
        prefix = 'builds:%s:%s' % (mark, ','.join(versions))
        kept = cache_page(60, key_prefix=prefix)(computed)
        response = kept(request, *args, **kwargs)
        build_ids = getattr(response, 'build_ids', ())
        detail = getattr(response, 'detail_version', None)
        if build_ids and not getattr(request, 'just_computed', False) and (
                detail and response.detail_mark != public_counts.mark(detail)
                or len(build_ids) > Char.objects.filter(
                    id__in=build_ids, link_shared=True, deleted=False, game_version__in=versions).count()):
            keys = [get_cache_key(request, key_prefix=prefix, method=method) for method in ('GET', 'HEAD')]
            cache.delete_many([key for key in keys if key])
            response = kept(request, *args, **kwargs)
        patch_cache_control(response, no_cache=True)
        return response
    return answered


def _absent(quoi):
    """JSON 404 with CORS headers."""
    return _json({'error': 'not found', 'resource': quoi}, status=404)


def _build_payload(char, names, tags_by_char=None, include_tags=True,
                   has_solution=None):
    """One shared build, as all three endpoints render it."""
    encoded = encode_char_id(int(char.id))
    patches = build_patch_info(char, has_solution=has_solution)
    level = char.level
    if char.game_version == 'wakfu':
        from chardata.wakfu_builds import shown_level
        level = char._gallery_level = shown_level(char)
    payload = {
        'id': encoded,
        # Never empty, consumers print it as is
        'name': display_name(char),
        'char_name': char.char_name,
        'char_class': char.char_class,
        'level': level,
        'game_version': char.game_version,
        'creator': names.get(char.owner_id),
        'like_count': getattr(char, 'like_count', None) or 0,
        'favorite_count': getattr(char, 'favorite_count', None) or 0,
        'view_count': char.view_count,
        'created_at': char.created_time.isoformat() if char.created_time else None,
        'modified_at': char.modified_time.isoformat() if char.modified_time else None,
        'stuff_changed_at': char.stuff_time.isoformat() if char.stuff_time else None,
        'created_version': char.created_version or None,
        'solved_version': char.solved_version or None,
        'solved_patch': patches['patch'],
        'last_update_patch': patches['patch'],
    }
    # Canonical address, not the request host
    payload['url'] = SITE_URL + shared_build_path(char)
    if include_tags:
        if tags_by_char is None:
            tags = list(BuildTag.objects.filter(char=char).order_by('created_time')
                        .values_list('display_name', flat=True))
        else:
            tags = [t['display_name'] for t in tags_by_char.get(char.id, [])]
        payload['tags'] = tags
    return payload


@_api_endpoint
@cache_page(300)
def api_meta(request):
    return _json({
        'api_version': API_VERSION,
        'endpoints': [
            'GET /api/v1/shared-builds/?game_version=dofus3&page=1&page_size=20',
            'GET /api/v1/shared-builds/<encoded_id>/',
            'GET /api/v1/shared-builds/<encoded_id>/fashionista-build/',
            'GET /api/v1/tier-list/?game_version=dofus3&char_class=Iop',
            'POST /api/v1/import/validate/?lang=en',
            'GET /api/v1/import/schema/1/',
            'GET /import/build/?data=<base64url of a fashionista-build>',
            'POST /import/build/ (form field data)',
        ],
        'docs': 'https://dofusfashionista.gg/about/#api',
        'send_a_build': SITE_URL + '/developers/send-a-build/',
    })


# Past any real gallery, small enough for a SQL OFFSET
MAX_PAGE = 100000


@_api_endpoint
@_kept_while_public
def api_shared_builds(request):
    game_version = request.GET.get('game_version', 'dofus3')
    try:
        page = max(1, min(int(request.GET.get('page', 1)), MAX_PAGE))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = int(request.GET.get('page_size', DEFAULT_PAGE_SIZE))
    except (TypeError, ValueError):
        page_size = DEFAULT_PAGE_SIZE
    page_size = max(1, min(page_size, MAX_PAGE_SIZE))

    # No stored solution means no /s/ page
    qs = (Char.objects
          .filter(link_shared=True, deleted=False, game_version=game_version)
          .filter(game_version__in=served_versions())
          .exclude(minimal_solution=b''))

    total = qs.count()
    start = (page - 1) * page_size
    ids = (list(qs.order_by('-modified_time', '-created_time', '-id')
                .values_list('id', flat=True)[start:start + page_size])
           if start < total else [])
    rows = list(qs.filter(id__in=ids).select_related('owner')
                .defer(*blobs_a_list_skips(game_version)))
    rows.sort(key=lambda row: ids.index(row.id))
    count_votes(rows)

    names = shown_names({r.owner for r in rows if r.owner})

    tags_by_char = {}
    if rows:
        for t in BuildTag.objects.filter(char_id__in=[r.id for r in rows]).order_by('created_time'):
            tags_by_char.setdefault(t.char_id, []).append({'display_name': t.display_name})

    response = _json({
        'page': page,
        'page_size': page_size,
        'total': total,
        'results': [_build_payload(r, names, tags_by_char, has_solution=True) for r in rows],
    })
    response.build_ids = [row.id for row in rows]
    return response


@_api_endpoint
@_kept_while_public
def api_shared_build_detail(request, encoded_id):
    try:
        char_id = decode_char_id(encoded_id)
    except Exception:
        return _absent('shared build')
    try:
        char = (Char.objects
                .select_related('owner')
                .annotate(
                    like_count=Count(Case(When(buildvote__vote_type='like', then=1),
                                          output_field=IntegerField())),
                    favorite_count=Count(Case(When(buildvote__vote_type='favorite', then=1),
                                              output_field=IntegerField())),
                )
                .filter(game_version__in=served_versions())
                .get(id=char_id, link_shared=True, deleted=False))
    except Char.DoesNotExist:
        return _absent('shared build')

    names = shown_names([char.owner] if char.owner else [])
    payload = _build_payload(char, names)
    payload['comment_count'] = BuildComment.objects.filter(build=char, deleted=False).count()
    # proven is None when nothing can be said of the score shown, or only among some sets
    from chardata.proof import stated_proof
    from chardata.solution import get_solver_facts
    from fashionistapulp.lpproblem import TIME_LIMIT_SECONDS
    _proven, seconds, _pool = get_solver_facts(char.minimal_solution)
    minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
    proven, _tolerance, above_zero = stated_proof(char, minimal)
    payload['solver'] = {
        'proven': None if proven and above_zero else proven,
        'seconds': None if seconds is None else round(seconds, 1),
        'time_limit_seconds': TIME_LIMIT_SECONDS,
    }
    response = _json(payload)
    response.build_ids = [char.id]
    response.detail_version = char.game_version
    response.detail_mark = public_counts.mark(char.game_version)
    return response


@_api_endpoint
@_kept_while_public
def api_tier_list(request):
    game_version = request.GET.get('game_version', 'dofus3')
    char_class = request.GET.get('char_class')
    try:
        top_n = max(1, min(int(request.GET.get('top', 5)), 20))
    except (TypeError, ValueError):
        top_n = 5

    # No stored solution means no /s/ page
    qs = (Char.objects
          .filter(link_shared=True, deleted=False, game_version=game_version)
          .filter(game_version__in=served_versions())
          .exclude(minimal_solution=b'')
          .select_related('owner')
          .annotate(
              like_count=Count(Case(When(buildvote__vote_type='like', then=1),
                                    output_field=IntegerField())),
              favorite_count=Count(Case(When(buildvote__vote_type='favorite', then=1),
                                        output_field=IntegerField())),
          ))
    if char_class:
        qs = qs.filter(char_class=char_class)

    # Load only the top few per class, a Char row carries pickled columns
    counts = {row['char_class'] or 'Unknown': row['n']
              for row in qs.values('char_class').annotate(n=Count('id', distinct=True))}
    ranked = (qs
              .annotate(score=(F('like_count') * 3 + F('favorite_count') * 5
                               + Least(F('view_count'), Value(50))))
              # owner__username or each creator costs a query
              .only('id', 'name', 'char_name', 'char_class', 'level',
                    'game_version', 'view_count', 'created_time',
                    'modified_time', 'created_version', 'solved_version',
                    'solved_time', 'stuff_time', 'owner', 'owner__username')
              .order_by('-score', '-id'))

    wanted = {cls: min(top_n, n) for cls, n in counts.items()}
    picked = {}
    owners = set()
    for row in ranked.iterator(chunk_size=100):
        cls = row.char_class or 'Unknown'
        bucket = picked.setdefault(cls, [])
        if len(bucket) >= wanted.get(cls, top_n):
            if all(len(picked.get(c, [])) >= w for c, w in wanted.items()):
                break
            continue
        bucket.append(row)
        if row.owner:
            owners.add(row.owner)

    names = shown_names(owners)
    if game_version == 'wakfu':
        selected = [row for rows in picked.values() for row in rows]
        solutions = dict(Char.objects.filter(pk__in=[row.pk for row in selected])
                         .values_list('pk', 'minimal_solution'))
        for row in selected:
            row.minimal_solution = solutions.get(row.pk, b'')

    sections = []
    for cls, rows in picked.items():
        top = []
        for row in rows:
            payload = _build_payload(row, names, include_tags=False,
                                     has_solution=True)
            payload['score'] = row.score
            top.append(payload)
        sections.append({'char_class': cls, 'count': counts.get(cls, len(rows)),
                         'top': top})
    sections.sort(key=lambda s: s['count'], reverse=True)

    response = _json({'game_version': game_version, 'sections': sections})
    response.build_ids = [row.id for rows in picked.values() for row in rows]
    return response
