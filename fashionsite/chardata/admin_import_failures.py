# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Import failures tab: what failed or partial imports pasted, and the current reader run on it again."""

from django.db.models import Count, Prefetch
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import translation
from django.views.decorators.http import require_POST

from chardata.models import ImportAttempt, ImportAttemptImage

ROWS = 50


def _require_admin(request):
    from chardata.admin_tools_view import _require_admin as require
    require(request)


def _failures(period, version):
    attempts = ImportAttempt.objects.filter(
        created__date__gte=period.start, created__date__lte=period.end).exclude(
            outcome='imported')
    if version:
        attempts = attempts.filter(build_version=version)
    return attempts


def panel(request, period, version):
    """The tab's context: counts per source and reason, then the latest attempts."""
    source = request.GET.get('source') or ''
    reason = request.GET.get('reason') or ''
    attempts = _failures(period, version)
    by_source = list(attempts.values('source').annotate(n=Count('id')).order_by('-n', 'source'))
    by_reason = list(attempts.values('reason').annotate(n=Count('id')).order_by('-n', 'reason'))
    if source:
        attempts = attempts.filter(source=source)
    if reason:
        attempts = attempts.filter(reason='' if reason == '-' else reason)
    images = ImportAttemptImage.objects.only('id', 'attempt_id', 'width', 'height')
    rows = list(attempts.order_by('-created')
                .prefetch_related(Prefetch('images', queryset=images))[:ROWS])
    # A template reads summary.items as the key 'items'
    for row in rows:
        row.unread_pairs = sorted((row.unread or {}).items())
        row.summary_pairs = sorted((row.summary or {}).items())
    base = '%s?tab=import_failures' % reverse('admin_tools')
    if version:
        base += '&version=%s' % version
    return {
        'failures': {
            'rows': rows,
            'total': sum(row['n'] for row in by_source),
            'by_source': by_source,
            'by_reason': by_reason,
            'source': source,
            'reason': reason,
            'base_url': base,
            'shown': ROWS,
        },
        'csrf_token': get_token(request),
    }


def rerun(attempt, request):
    """What the current readers make of the stored input; creates nothing."""
    from chardata import fashionista_build, text_build_view
    from chardata.dofusbook_import import ImportError_
    from chardata.text_build_import import read_items
    from fashionistapulp.structure import (get_current_game_version,
                                           set_current_game_version)
    version = attempt.build_version or attempt.page_version
    language = attempt.language or 'en'
    if not attempt.text:
        return {'error': 'nothing stored to read again'}
    before = get_current_game_version()
    set_current_game_version(version)
    try:
        with translation.override(language):
            result = {'version': version, 'language': language}
            if fashionista_build.looks_sent(attempt.text):
                try:
                    build = fashionista_build.read_build(attempt.text, language)
                except ImportError_ as error:
                    return dict(result, error=error.reason)
                return dict(result, items=len(build['item_ids']),
                            missing=[str(name) for name in build.get('missing') or []],
                            game_version=build['game_version'])
            reste, lisibles, illisibles = text_build_view.separe_les_liens(attempt.text)
            result['unread_links'] = illisibles
            if lisibles:
                try:
                    build = text_build_view._lis_le_lien(request, lisibles[0])
                    result['link'] = {
                        'items': len(build['item_ids']),
                        'missing': [str(name) for name in build.get('missing') or []],
                        'game_version': build['game_version']}
                    version = build['game_version']
                except ImportError_ as error:
                    result['link'] = {'error': error.reason,
                                      'http_status': getattr(error, 'status', None)}
            lu = read_items(reste, version, language)
            result.update({
                'matched': [{'line': piece['line'], 'name': str(piece['name']),
                             'approximate': piece['approximate']}
                            for piece in lu['matched']],
                'ignored': lu['ignored'],
                'truncated': lu['truncated'],
                'stated_version': lu['stated_version'],
                'char_class': lu['char_class'],
                'char_level': lu['char_level'],
            })
            return result
    finally:
        set_current_game_version(before)


@require_POST
def reread(request, attempt_id):
    """The stored input read again by the current parser, as JSON."""
    _require_admin(request)
    attempt = get_object_or_404(ImportAttempt, pk=attempt_id)
    response = JsonResponse(rerun(attempt, request),
                            json_dumps_params={'indent': 1, 'ensure_ascii': False})
    response['Cache-Control'] = 'private, no-store'
    response['X-Robots-Tag'] = 'noindex'
    return response


@require_POST
def delete(request, attempt_id):
    _require_admin(request)
    ImportAttempt.objects.filter(pk=attempt_id).delete()
    return HttpResponseRedirect('%s?tab=import_failures' % reverse('admin_tools'))


def image(request, image_id):
    _require_admin(request)
    shot = get_object_or_404(ImportAttemptImage, pk=image_id)
    response = HttpResponse(bytes(shot.image), content_type='image/png')
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    response['X-Robots-Tag'] = 'noindex'
    response['Content-Security-Policy'] = "default-src 'none'"
    return response
