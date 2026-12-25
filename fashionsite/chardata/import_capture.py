# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""What an import attempt keeps so the reader can be fixed: the input when it fails or leaves something out, never who sent it."""

import datetime
import io
import logging
import re
import secrets
import urllib.parse

from django.conf import settings
from django.db import Error as DatabaseErrors, transaction
from django.db.models import Count, Sum
from django.utils import timezone

from chardata.models import ImportAttempt, ImportAttemptImage

logger = logging.getLogger(__name__)

TEXT_CAP = 20000
LINK_CAP = 2000
UNREAD_LINES = 50
UNREAD_LINKS = 12
LINE_CAP = 300

CONTENT_DAYS = 90
IMAGE_DAYS = 30
HASH_HOURS = 1
PURGE_PER_IMPORT = 50

MAX_IMAGES = 3
MAX_IMAGE_UPLOAD = 2 * 1024 * 1024
MAX_IMAGE_PIXELS = 16 * 1000 * 1000
IMAGE_FORMATS = ('PNG', 'JPEG', 'WEBP', 'BMP', 'GIF')
MAX_IMAGE_SIDE = 1600
MAX_IMAGE_STORED = 600 * 1024

# IANA example domains, what the developer page sends
EXAMPLE_HOSTS = frozenset(('example.org', 'example.com', 'example.net'))

SESSION_KEY = 'import_builds'
SESSION_BUILDS = 20

# A query parameter whose name holds one of these is never stored
SECRET_WORDS = ('token', 'key', 'sig', 'auth', 'session', 'password', 'secret', 'code')

_URL = re.compile(
    r'(?<![A-Za-z0-9.-])(?:https?://)?(?:[A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,}(?::\d+)?'
    r'(?:/[^\s?#<>"\']*)?(?:\?[^\s#<>"\']*)?(?:#[^\s<>"\']*)?')


def keeps_content():
    return bool(getattr(settings, 'IMPORT_CAPTURE_CONTENT', False))


def is_example(host):
    host = (host or '').lower()
    if host.startswith('www.'):
        host = host[4:]
    return host in EXAMPLE_HOSTS


def _is_secret(pair):
    name = urllib.parse.unquote_plus(pair.split('=', 1)[0]).lower()
    return any(word in name for word in SECRET_WORDS)


def _scrubbed_url(match):
    url = match.group(0).split('#', 1)[0]
    path, question, query = url.partition('?')
    if not question:
        return url
    kept = [pair for pair in query.split('&') if pair and not _is_secret(pair)]
    return path + ('?' + '&'.join(kept) if kept else '')


def scrub(text):
    """The text with every link's #fragment and secret-looking query parameters removed."""
    return _URL.sub(_scrubbed_url, text or '')


def _cut(value, cap=LINE_CAP):
    return scrub(str(value))[:cap]


def _capped(unread):
    capped = {}
    for key, values in (unread or {}).items():
        if not values:
            continue
        if isinstance(values, (list, tuple)):
            limit = UNREAD_LINKS if key == 'links' else UNREAD_LINES
            capped[key] = [v if isinstance(v, int) and not isinstance(v, bool)
                           else _cut(v) for v in list(values)[:limit]]
        else:
            capped[key] = _cut(values)
    return capped


def recent(paste_hash, seconds):
    """The latest attempt of that visitor with that paste, within the last seconds."""
    since = timezone.now() - datetime.timedelta(seconds=seconds)
    return (ImportAttempt.objects.filter(paste_hash=paste_hash, created__gte=since)
            .order_by('-created').first())


def _drop_the_expired():
    """Deletes a few rows past their retention: each new import pays for its share. Never raises."""
    plan = purge_plan()
    # An attempt takes its screenshots with it: those still waiting for their turn keep it
    plan['attempts'] = plan['attempts'].filter(images__isnull=True)
    try:
        plan['hashes'].update(paste_hash='')
        for name, model in (('images', ImportAttemptImage), ('attempts', ImportAttempt)):
            with transaction.atomic():
                old = list(plan[name].order_by('created').values_list('pk', flat=True)[:PURGE_PER_IMPORT])
                if old:
                    model.objects.filter(pk__in=old).delete()
    except DatabaseErrors:
        logger.warning('expired imports not dropped', exc_info=True)


def start(request, paste_hash, source, page_version, build_version, text='',
          link='', ocr_language=''):
    """A new attempt row, with its nonce."""
    from fashionistapulp.translation import get_supported_language
    contenu = keeps_content()
    user = getattr(request, 'user', None)
    _drop_the_expired()
    return ImportAttempt.objects.create(
        nonce=secrets.token_hex(8), paste_hash=paste_hash,
        source=source[0][:20], host=(source[1] or '')[:190],
        page_version=page_version[:20], build_version=(build_version or '')[:20],
        language=(get_supported_language() or '')[:8],
        ocr_language=(ocr_language or '')[:8],
        text=scrub(text)[:TEXT_CAP] if contenu else '',
        link=scrub(link)[:LINK_CAP] if contenu else '',
        logged_in=user is not None and not user.is_anonymous)


def _status(value):
    try:
        value = int(value)
    except (TypeError, ValueError):
        return None
    return value if 100 <= value <= 599 else None


def note(attempt_id, outcome, reason='', http_status=None, unread=None,
         summary=None):
    """Write what the attempt ended on; never raises."""
    if not attempt_id:
        return
    fields = {'outcome': outcome, 'reason': (reason or '')[:30],
              'http_status': _status(http_status)}
    if summary is not None:
        fields['summary'] = summary
    fields['unread'] = _capped(unread) if keeps_content() else {}
    try:
        ImportAttempt.objects.filter(pk=attempt_id).update(**fields)
    except DatabaseErrors:
        logger.warning('import attempt not noted', exc_info=True)


def confirm(nonce):
    """True for the first confirm of that preview, whichever worker sees it."""
    if ImportAttempt.objects.filter(nonce=nonce, confirmed_at__isnull=True).update(
            confirmed_at=timezone.now()) != 1:
        return False
    row = ImportAttempt.objects.filter(nonce=nonce).only('pk', 'unread').first()
    if row is not None:
        if row.unread:
            ImportAttempt.objects.filter(pk=row.pk).update(outcome='partial')
        else:
            ImportAttempt.objects.filter(pk=row.pk).update(outcome='imported',
                                                           text='', link='')
            ImportAttemptImage.objects.filter(attempt_id=row.pk).delete()
    return True


def remember_build(request, nonce, char_id):
    """The build a confirm made, in the visitor's own session."""
    builds = dict(request.session.get(SESSION_KEY) or {})
    builds[nonce] = char_id
    while len(builds) > SESSION_BUILDS:
        builds.pop(next(iter(builds)))
    request.session[SESSION_KEY] = builds


def build_already_made(request, nonce, char_class, level, game_version):
    """The visitor's build a first confirm of that preview made with that class, level and version, or None."""
    from chardata.models import Char
    from chardata.util import char_belongs_to_user
    char_id = (request.session.get(SESSION_KEY) or {}).get(nonce)
    if not char_id:
        return None
    char = Char.objects.filter(id=char_id, deleted=False).first()
    if char is None or not char_belongs_to_user(request, char):
        return None
    if (char.char_class, char.level, char.game_version) != (char_class, level,
                                                            game_version):
        return None
    return char


def _png(upload):
    """(png bytes, width, height) re-encoded without any metadata, or None."""
    from PIL import Image, UnidentifiedImageError
    if upload.size > MAX_IMAGE_UPLOAD:
        return None
    try:
        with Image.open(upload, formats=list(IMAGE_FORMATS)) as original:
            width, height = original.size
            if width * height > MAX_IMAGE_PIXELS:
                return None
            if original.format == 'JPEG':
                original.draft('RGB', (MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
            image = original.convert('RGB')
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError,
            Image.DecompressionBombError):
        return None
    try:
        image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
        for candidate in (image, image.quantize(256)):
            # PNG save writes the ICC profile and text chunks it finds in info
            candidate.info = {}
            out = io.BytesIO()
            candidate.save(out, format='PNG', optimize=True)
            if out.tell() <= MAX_IMAGE_STORED:
                return out.getvalue(), image.width, image.height
        return None
    finally:
        image.close()


def _day_so_far():
    """(images, bytes) stored site-wide over the last 24 hours."""
    since = timezone.now() - datetime.timedelta(hours=24)
    totals = ImportAttemptImage.objects.filter(created__gte=since).aggregate(
        images=Count('id'), size=Sum('size'))
    return totals['images'] or 0, totals['size'] or 0


def store_images(attempt_id, uploads):
    """(how many sent screenshots the attempt kept, True when the site's daily share stopped them)."""
    if not attempt_id or ImportAttemptImage.objects.filter(attempt_id=attempt_id).exists():
        return 0, False
    # Its build is made: nothing would take a screenshot away before its retention
    if not ImportAttempt.objects.filter(pk=attempt_id, confirmed_at__isnull=True).exists():
        return 0, False
    images, size = _day_so_far()
    if images >= settings.IMPORT_SHOTS_PER_DAY:
        return 0, True
    kept = 0
    for upload in list(uploads)[:MAX_IMAGES]:
        png = _png(upload)
        if png is None:
            continue
        if (images + 1 > settings.IMPORT_SHOTS_PER_DAY
                or size + len(png[0]) > settings.IMPORT_SHOT_BYTES_PER_DAY):
            return kept, True
        with transaction.atomic():
            # Another tab may have made the build while this one was encoding
            if ImportAttempt.objects.select_for_update().filter(
                    pk=attempt_id, confirmed_at__isnull=True).first() is None:
                return kept, False
            ImportAttemptImage.objects.create(attempt_id=attempt_id, image=png[0],
                                              size=len(png[0]), width=png[1],
                                              height=png[2])
        images += 1
        size += len(png[0])
        kept += 1
    return kept, False


def purge_plan(now=None, content_days=CONTENT_DAYS, image_days=IMAGE_DAYS):
    """{name: queryset} of what the retention rules remove or blank."""
    now = now or timezone.now()
    days = datetime.timedelta
    return {
        'attempts': ImportAttempt.objects.filter(created__lt=now - days(days=content_days)),
        'images': ImportAttemptImage.objects.filter(created__lt=now - days(days=image_days)),
        'hashes': ImportAttempt.objects.filter(
            created__lt=now - days(hours=HASH_HOURS)).exclude(paste_hash=''),
    }
