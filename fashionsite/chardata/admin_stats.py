# -*- coding: utf-8 -*-
"""Stats for the admin dashboard, and the SVG charts that draw them."""
import datetime
import hashlib
import json
import logging
from collections import Counter, OrderedDict, defaultdict
from contextlib import contextmanager
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth.models import User
from chardata.util import shared_build_path
from django.core.cache import cache
from django.db import IntegrityError, connection
from django.db.models import Count, F, Min, Q, Sum
from django.utils import timezone
from django.utils.html import escape

from fashionistapulp.game_versions import GAME_VERSIONS

from chardata.context_processors import ACTIVE_GAME_VERSIONS, switcher_versions
from chardata.encoded_char_id import encode_char_id

from chardata.models import (AdminSnapshot, BuildComment, BuildVote, Char,
                             ExportHit, ImportSourceHit, PageHit,
                             SolutionMemoryHits, UsageHit, UserAlias)

logger = logging.getLogger(__name__)

CACHE_KEY = 'admin_dashboard_v6'
CACHE_SECONDS = 300
VERSIONS = [slug for slug, _label in ACTIVE_GAME_VERSIONS]
VERSION_LABELS = dict(ACTIVE_GAME_VERSIONS, wakfu=GAME_VERSIONS['wakfu'].label)


def counted_versions():
    """The slugs the dashboard counts: VERSIONS and the games whose flag is on."""
    return [slug for slug, _label in switcher_versions()]


# key -> (label, length in days). None means back to the first row there is.
PERIODS = OrderedDict([
    ('7d', ('7 days', 7)),
    ('30d', ('30 days', 30)),
    ('90d', ('90 days', 90)),
    ('6m', ('6 months', 182)),
    ('12m', ('12 months', 365)),
    ('all', ('All time', None)),
])
DEFAULT_PERIOD = '6m'

# How many rows a table holds.
ROW_CAP = 100
CLASS_CAP = 20


# Floor for every date: keeps date subtraction inside what datetime can hold.
EARLIEST = datetime.date(2000, 1, 1)


class Period(object):
    """A date range, the range just before it, and the buckets to draw it in."""

    def __init__(self, key, start, end, custom=False):
        self.key = key
        self.custom = custom
        self.approximate = False
        self.end = min(max(end, EARLIEST), timezone.localdate())
        self.start = min(max(start, EARLIEST), self.end)
        self.unit = _unit_for((self.end - self.start).days + 1)
        self.days = (self.end - self.start).days + 1
        self.previous_end = self.start - datetime.timedelta(days=1)
        self.previous_start = max(
            self.previous_end - datetime.timedelta(days=self.days - 1), datetime.date.min)
        self.buckets = _bucket_starts(self.start, self.end, self.unit)

    @property
    def label(self):
        if self.custom:
            return '%s to %s' % (self.start.strftime('%d/%m/%Y'), self.end.strftime('%d/%m/%Y'))
        return PERIODS[self.key][0]

    @property
    def previous_label(self):
        return '%s to %s' % (self.previous_start.strftime('%d/%m/%Y'),
                             self.previous_end.strftime('%d/%m/%Y'))

    def bucket_of(self, day):
        return _bucket_start(day, self.unit)

    def series(self, counts):
        return [(_bucket_label(b, self.unit), counts.get(b, 0)) for b in self.buckets]


def _unit_for(days):
    if days <= 31:
        return 'day'
    if days <= 200:
        return 'week'
    return 'month'


def _bucket_start(day, unit):
    if unit == 'day':
        return day
    if unit == 'week':
        return day - datetime.timedelta(days=day.weekday())
    return day.replace(day=1)


def _bucket_starts(start, end, unit):
    out = []
    current = _bucket_start(start, unit)
    while current <= end:
        out.append(current)
        if unit == 'day':
            current += datetime.timedelta(days=1)
        elif unit == 'week':
            current += datetime.timedelta(days=7)
        else:
            current = (current.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)
    return out


def _bucket_label(bucket, unit):
    return bucket.strftime('%m/%y') if unit == 'month' else bucket.strftime('%d/%m')


FIRST_DAY_KEY = 'admin_dashboard_first_day'
FIRST_DAY_SECONDS = 3600


def _first_day_on_record(scan=True):
    """Char.created_time carries no index, so this is a table scan. Without scan, None when not cached."""
    known = cache.get(FIRST_DAY_KEY)
    if known:
        return known
    if not scan:
        return None
    days = [User.objects.aggregate(d=Min('date_joined'))['d'],
            Char.objects.aggregate(d=Min('created_time'))['d']]
    days = [timezone.localtime(d).date() if d and hasattr(d, 'hour') else d
            for d in days if d]
    first = min(days) if days else timezone.localdate()
    cache.set(FIRST_DAY_KEY, first, FIRST_DAY_SECONDS)
    return first


def _parse_day(text):
    try:
        day = datetime.datetime.strptime(text, '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return None
    return min(max(day, EARLIEST), timezone.localdate())


def last_full_day():
    """Yesterday: a day shows once it is over, never while it runs."""
    return timezone.localdate() - datetime.timedelta(days=1)


def resolve_period(key=None, start=None, end=None, scan=True):
    """A custom start and end wins over the preset key. Bad input falls back.

    Without scan, the all time preset never reads the tables: its start is the
    cached first day, else the earliest date, and the period is flagged approximate.
    """
    today = last_full_day()
    first, last = _parse_day(start), _parse_day(end)
    if first or last:
        first = first or EARLIEST
        last = last or today
        if first > last:
            first, last = last, first
        return Period('custom', first, last, custom=True)
    if key not in PERIODS:
        key = DEFAULT_PERIOD
    length = PERIODS[key][1]
    approximate = False
    if length is None:
        begin = _first_day_on_record(scan)
        if begin is None:
            begin, approximate = EARLIEST, True
    else:
        begin = today - datetime.timedelta(days=length - 1)
    period = Period(key, begin, today)
    period.approximate = approximate
    return period


def resolve_version(slug):
    return slug if slug in counted_versions() else None


def _midnight(day):
    return timezone.make_aware(datetime.datetime.combine(max(day, EARLIEST), datetime.time.min))


def _days(field, start, end):
    """field__date between start and end, as a plain range the database need not cast row by row."""
    return Q(**{field + '__gte': _midnight(start),
                field + '__lt': _midnight(end + datetime.timedelta(days=1))})


def _within(queryset, field, period):
    return queryset.filter(_days(field, period.start, period.end))


def _for_version(queryset, version, field='game_version'):
    return queryset.filter(**{field: version}) if version else queryset


def _by_bucket(queryset, field, period):
    """{bucket start: count}. Grouped in Python: sqlite and mysql truncate dates differently."""
    buckets = Counter()
    for value in queryset.values_list(field, flat=True):
        if value is None:
            continue
        day = timezone.localtime(value).date() if hasattr(value, 'hour') else value
        buckets[period.bucket_of(day)] += 1
    return buckets


def _change(recent, previous):
    if not previous:
        return None
    return round((recent - previous) * 100.0 / previous)


def _period_counts(queryset, field, period):
    counts = queryset.filter(_days(field, period.previous_start, period.end)).aggregate(
        recent=Count('pk', filter=_days(field, period.start, period.end)),
        previous=Count('pk', filter=_days(field, period.previous_start, period.previous_end)))
    recent, previous = counts['recent'] or 0, counts['previous'] or 0
    return {'recent': recent, 'previous': previous, 'change': _change(recent, previous)}


COPY_SAVE_TOLERANCE = datetime.timedelta(seconds=60)
COPY_RUN_TOLERANCE = datetime.timedelta(seconds=1)


def untouched_copy_q():
    """An anonymous copy nobody touched: following a copy link makes one, and crawlers follow links.

    A batch save moves modified_time, so an untouched copy it reached still counts.
    """
    from chardata.projects_view import COPY_SUFFIXES
    created = F('created_time')
    named_as_a_copy = Q()
    for suffix in COPY_SUFFIXES.values():
        named_as_a_copy |= Q(name__endswith=suffix)
    return (
        named_as_a_copy
        & Q(owner__isnull=True, link_shared=False,
          created_time__isnull=False,
          modified_time__lte=created + COPY_SAVE_TOLERANCE)
        & (Q(solved_time__isnull=True) | Q(solved_time__lte=created + COPY_RUN_TOLERANCE))
        & (Q(stuff_time__isnull=True) | Q(stuff_time__lte=created + COPY_RUN_TOLERANCE)))


def _builds_in_use():
    """Alive builds, without the anonymous copies nobody touched."""
    return Char.objects.filter(deleted=False).exclude(untouched_copy_q())


def overview(period, version):
    builds = _for_version(_builds_in_use(), version)
    comments = _for_version(BuildComment.objects.filter(deleted=False), version,
                            'build__game_version')
    votes = _for_version(BuildVote.objects.all(), version, 'build__game_version')

    accounts = _by_bucket(_within(User.objects.all(), 'date_joined', period),
                          'date_joined', period)
    shown = counted_versions() if not version else [version]
    buckets = defaultdict(Counter)
    for slug, created in (_within(builds, 'created_time', period)
                          .filter(game_version__in=shown)
                          .values_list('game_version', 'created_time')):
        if created is not None:
            buckets[slug][period.bucket_of(timezone.localtime(created).date())] += 1
    per_version = OrderedDict((slug, period.series(buckets[slug])) for slug in shown)
    return {
        'accounts': period.series(accounts),
        'builds_by_version': per_version,
        'tiles': [
            ('New accounts', _period_counts(User.objects.all(), 'date_joined', period)),
            ('Builds created', _period_counts(builds, 'created_time', period)),
            ('Comments', _period_counts(comments, 'created_time', period)),
            ('Votes', _period_counts(votes, 'created_time', period)),
        ],
        'signup_methods': _signup_methods(),
        'languages': _languages(),
    }


def _signup_methods():
    try:
        from social_django.models import UserSocialAuth
    except ImportError:
        return []
    social = list(UserSocialAuth.objects.values('provider')
                  .annotate(n=Count('user_id', distinct=True)).order_by('-n'))
    social_ids = set(UserSocialAuth.objects.values_list('user_id', flat=True))
    rows = [(row['provider'], row['n']) for row in social]
    rows.append(('email', User.objects.exclude(id__in=social_ids).count()))
    return sorted(rows, key=lambda r: -r[1])


def _languages():
    rows = Counter()
    for language in UserAlias.objects.values_list('language', flat=True):
        rows[language or 'unknown'] += 1
    known = sum(rows.values())
    rows['no profile'] = max(User.objects.count() - known, 0)
    return sorted(rows.items(), key=lambda r: -r[1])


def versions(period, version):
    in_period = _days('created_time', period.start, period.end)
    builds = {row['game_version']: row for row in _builds_in_use()
              .filter(game_version__in=counted_versions()).values('game_version')
              .annotate(total=Count('id'), shared=Count('id', filter=Q(link_shared=True)),
                        new=Count('id', filter=in_period)).order_by()}
    comments = {row['build__game_version']: row['n'] for row in BuildComment.objects
                .filter(in_period, deleted=False, build__game_version__in=counted_versions())
                .values('build__game_version').annotate(n=Count('id')).order_by()}
    rows = []
    for slug in counted_versions():
        counts = builds.get(slug, {})
        total, shared = counts.get('total', 0), counts.get('shared', 0)
        rows.append({
            'slug': slug,
            'label': VERSION_LABELS.get(slug, slug),
            'selected': slug == version,
            'total': total,
            'new_in_period': counts.get('new', 0),
            'shared': shared,
            'share_rate': round(shared * 100.0 / total) if total >= 20 else None,
            'comments_in_period': comments.get(slug, 0),
        })
    shown = [version] if version else counted_versions()
    return {'rows': rows, 'classes': _classes(shown), 'levels': _levels(shown)}


def _classes(shown):
    counts = Counter()
    for row in (_builds_in_use()
                .values('game_version', 'char_class').annotate(n=Count('id'))):
        counts[(row['game_version'], row['char_class'])] = row['n']
    per_version = OrderedDict()
    for slug in shown:
        rows = [(cls, n) for (v, cls), n in counts.items() if v == slug and cls]
        total = sum(n for _c, n in rows) or 1
        per_version[slug] = [(cls, n, round(n * 100.0 / total))
                             for cls, n in sorted(rows, key=lambda r: -r[1])[:CLASS_CAP]]
    return per_version


LEVEL_BANDS = ((1, 20), (21, 50), (51, 100), (101, 150), (151, 199), (200, 200))


def _levels(shown):
    per_version = OrderedDict()
    grouped = {row['game_version']: row for row in _builds_in_use()
               .filter(game_version__in=shown).values('game_version')
               .annotate(**{'band%d' % i: Count('id', filter=Q(level__gte=low, level__lte=high))
                            for i, (low, high) in enumerate(LEVEL_BANDS)}).order_by()}
    for slug in shown:
        counts = grouped.get(slug, {})
        bands = []
        for i, (low, high) in enumerate(LEVEL_BANDS):
            label = str(low) if low == high else '%d-%d' % (low, high)
            bands.append((label, counts.get('band%d' % i) or 0))
        per_version[slug] = bands
    return per_version


def community(period, version):
    comments = _for_version(BuildComment.objects.filter(deleted=False), version,
                            'build__game_version')
    votes = _for_version(BuildVote.objects.all(), version, 'build__game_version')
    shared = _for_version(Char.objects.filter(link_shared=True, deleted=False,
                                              game_version__in=counted_versions()), version)

    leaders = list(shared.only('name', 'char_name', 'char_class', 'level', 'game_version',
                               'view_count').order_by('-view_count')[:ROW_CAP])
    total = shared.count() if len(leaders) == ROW_CAP else len(leaders)
    ids = shared.values('pk')
    comment_counts = _build_counts(BuildComment.objects.filter(deleted=False), ids) if total else {}
    vote_counts = _build_counts(BuildVote.objects.all(), ids) if total else {}
    top = []
    for build in leaders:
        top.append({
            'name': build.name or build.char_name or '-',
            'version': VERSION_LABELS.get(build.game_version, build.game_version),
            'views': build.view_count,
            'comments': comment_counts.get(build.pk, 0),
            'votes': vote_counts.get(build.pk, 0),
            'url': shared_build_path(build),
        })
    return {
        'comments': period.series(_by_bucket(_within(comments, 'created_time', period),
                                             'created_time', period)),
        'votes': period.series(_by_bucket(_within(votes, 'created_time', period),
                                          'created_time', period)),
        'top_builds': top,
        'engagement': _engagement(total, comment_counts, vote_counts),
        'real_browsers_since': REAL_BROWSERS_SINCE,
    }


ENGAGEMENT_BANDS = (('0', 0, 0), ('1-2', 1, 2), ('3-5', 3, 5), ('6-10', 6, 10), ('11+', 11, 10 ** 9))


def _build_counts(rows, ids):
    return dict(rows.filter(build_id__in=ids).values('build_id')
                .annotate(n=Count('id')).values_list('build_id', 'n'))


def _engagement(total, comments, votes):
    """Shared builds bucketed by how many comments and votes they got."""
    if not total:
        return []
    counts = Counter(comments)
    counts.update(votes)
    return [(label, total - len(counts) if high == 0 else
             sum(low <= n <= high for n in counts.values()))
            for label, low, high in ENGAGEMENT_BANDS]


#: The day pages started counting once a browser shows them. Older page reads and
#: direct arrivals also hold crawlers posing as browsers, and cannot be corrected:
#: the user agent was never stored.
REAL_BROWSERS_SINCE = datetime.date(2026, 11, 8)

#: Rows of readers, and rows counted before readers and robots were told apart
NOT_A_ROBOT = Q(human=True) | Q(human__isnull=True)


def sorted_since(model):
    """The first day readers and robots were counted apart in this table, or None."""
    return (model.objects.filter(human__isnull=False).order_by('day')
            .values_list('day', flat=True).first())


def robots(queryset, counted):
    """What robots add in this range, and their share of everything counted there."""
    n = queryset.filter(human=False).aggregate(n=Sum('count'))['n'] or 0
    return {'count': n, 'share': _percent(n, n + counted)}


def pages(period, version):
    # Older rows are hundreds of times larger: drawn together, today's bars vanish
    shown = period
    if period.start < REAL_BROWSERS_SINCE:
        shown = Period('custom', REAL_BROWSERS_SINCE,
                       max(period.end, REAL_BROWSERS_SINCE), custom=True)
    every_row = PageHit.objects.filter(day__gte=shown.start, day__lte=period.end)
    in_range = every_row.filter(NOT_A_ROBOT)
    hits = _for_version(in_range, version)
    total = hits.aggregate(n=Sum('count'))['n'] or 0
    rows = hits.values('path').annotate(n=Sum('count')).order_by('-n')[:ROW_CAP]
    per_version = (in_range.filter(game_version__in=counted_versions())
                   .values('game_version').annotate(n=Sum('count')).order_by('-n'))
    buckets = Counter()
    for row in hits.values('day').annotate(n=Sum('count')):
        buckets[shown.bucket_of(row['day'])] += row['n']
    return {
        'top': [(r['path'], r['n']) for r in rows],
        'by_version': [(VERSION_LABELS.get(r['game_version'], r['game_version']), r['n'])
                       for r in per_version],
        'per_week': shown.series(buckets),
        'unit_word': UNIT_WORD[shown.unit],
        'collecting_since': PageHit.objects.order_by('day').values_list('day', flat=True).first(),
        'real_browsers_since': REAL_BROWSERS_SINCE,
        'hides_older_days': period.start < REAL_BROWSERS_SINCE,
        'total': total,
        'robots': robots(_for_version(every_row, version), total),
        'sorted_since': sorted_since(PageHit),
    }


IMPORT_SOURCES_READ = ('link', 'link_failed')
IMPORT_SOURCES = IMPORT_SOURCES_READ + ('text', 'screenshot', 'link_unknown')
UNNAMED_SITE = 'Other addresses'
SENT_SOURCE = 'api'
EXAMPLE_SOURCE = 'api_example'
UNNAMED_SENDER = 'No source named'


def _percent(part, whole):
    """part of whole in percent to one decimal, halves rounded up; None when whole is 0."""
    if not whole:
        return None
    return (part * 2000 + whole) // (2 * whole) / 10.0


def _shares(counts):
    """Each count's percent of their sum to one decimal, adding up to exactly 100.0 (largest remainders)."""
    total = sum(counts)
    if not total:
        return [0.0] * len(counts)
    tenths = [count * 1000 // total for count in counts]
    by_remainder = sorted(range(len(counts)), key=lambda i: -(counts[i] * 1000 % total))
    for i in by_remainder[:1000 - sum(tenths)]:
        tenths[i] += 1
    return [tenth / 10.0 for tenth in tenths]


def imports(period, version):
    """Where pasted builds come from: each site we read, pasted text, screenshots, sites we cannot read yet."""
    from chardata.text_build_view import UNKNOWN_SITES_PER_DAY
    hits = _for_version(ImportSourceHit.objects.filter(
        day__gte=period.start, day__lte=period.end,
        source__in=IMPORT_SOURCES), version)
    sums = {'attempts_sum': Sum('attempts'), 'imported_sum': Sum('imported')}
    read = (hits.filter(source__in=IMPORT_SOURCES_READ).values('host')
            .annotate(**sums).order_by('-attempts_sum', 'host'))
    by_source = {row['source']: row for row in hits.values('source').annotate(**sums)}
    nothing = {'attempts_sum': 0, 'imported_sum': 0}
    text = by_source.get('text', nothing)
    shots = by_source.get('screenshot', nothing)
    unknown = by_source.get('link_unknown', nothing)
    lines = ([(row['host'], row['attempts_sum'], row['imported_sum']) for row in read]
             + [('Pasted text', text['attempts_sum'], text['imported_sum']),
                ('Screenshots', shots['attempts_sum'], shots['imported_sum']),
                ('Sites we cannot read yet', unknown['attempts_sum'], None)])
    total = sum(attempts for _label, attempts, _imported in lines)
    rows = [{'label': label, 'attempts': attempts, 'imported': imported,
             'share': share,
             'rate': None if imported is None else _percent(imported, attempts)}
            for (label, attempts, imported), share
            in zip(lines, _shares([attempts for _l, attempts, _i in lines]))]

    unknown_hits = hits.filter(source='link_unknown')
    unknown_rows = [{'label': row['host'] or UNNAMED_SITE,
                     'attempts': row['attempts_sum'],
                     'share': _percent(row['attempts_sum'], total)}
                    for row in unknown_hits.values('host')
                    .annotate(attempts_sum=Sum('attempts'))
                    .order_by('-attempts_sum', 'host')[:ROW_CAP]]

    sent = _for_version(ImportSourceHit.objects.filter(
        day__gte=period.start, day__lte=period.end, source=SENT_SOURCE), version)
    sent_rows = [{'label': row['host'] or UNNAMED_SENDER,
                  'attempts': row['attempts_sum'],
                  'imported': row['imported_sum'],
                  'rate': _percent(row['imported_sum'], row['attempts_sum'])}
                 for row in sent.values('host').annotate(**sums)
                 .order_by('-attempts_sum', 'host')[:ROW_CAP]]

    examples = _for_version(ImportSourceHit.objects.filter(
        day__gte=period.start, day__lte=period.end, source=EXAMPLE_SOURCE),
        version).aggregate(**sums)

    buckets = Counter()
    for row in hits.values('day').annotate(n=Sum('attempts')):
        buckets[period.bucket_of(row['day'])] += row['n']
    return {
        'rows': rows,
        'sent': sent_rows,
        'examples': {'attempts': examples['attempts_sum'] or 0,
                     'imported': examples['imported_sum'] or 0},
        'unknown': unknown_rows,
        'unknown_not_listed': max(0, unknown_hits.values('host').distinct().count()
                                  - len(unknown_rows)),
        'total': total,
        'per_bucket': period.series(buckets),
        'collecting_since': (ImportSourceHit.objects.order_by('day')
                             .values_list('day', flat=True).first()),
        'unknown_sites_per_day': UNKNOWN_SITES_PER_DAY,
    }


EXPORT_DESTINATIONS = (('dofusbook', 'DofusBook'), ('json', 'JSON file'),
                       ('api', 'Other sites through the API'))
UNNAMED_PULLER = 'No site named'


def exports(period, version):
    """Where builds go: DofusBook, the JSON file, other sites through the API."""
    from chardata.text_build_view import UNKNOWN_SITES_PER_DAY
    hits = _for_version(ExportHit.objects.filter(
        day__gte=period.start, day__lte=period.end,
        destination__in=[key for key, _label in EXPORT_DESTINATIONS]), version)
    by_destination = {row['destination']: row['n'] for row
                      in hits.values('destination').annotate(n=Sum('count'))}
    counts = [by_destination.get(key, 0) for key, _label in EXPORT_DESTINATIONS]
    rows = [{'label': label, 'count': count, 'share': share}
            for (_key, label), count, share
            in zip(EXPORT_DESTINATIONS, counts, _shares(counts))]

    pulls = hits.filter(destination='api')
    pulled = by_destination.get('api', 0)
    sites = [{'label': row['host'] or UNNAMED_PULLER, 'count': row['n'],
              'share': _percent(row['n'], pulled)}
             for row in pulls.values('host').annotate(n=Sum('count'))
             .order_by('-n', 'host')[:ROW_CAP]]

    buckets = Counter()
    for row in hits.values('day').annotate(n=Sum('count')):
        buckets[period.bucket_of(row['day'])] += row['n']
    return {
        'rows': rows,
        'sites': sites,
        'sites_not_listed': max(0, pulls.values('host').distinct().count()
                                - len(sites)),
        'total': sum(counts),
        'pulled': pulled,
        'per_bucket': period.series(buckets),
        'collecting_since': (ExportHit.objects.order_by('day')
                             .values_list('day', flat=True).first()),
        'sites_per_day': UNKNOWN_SITES_PER_DAY,
    }


def solver(period, version):
    in_period = SolutionMemoryHits.objects.filter(day__gte=period.start, day__lte=period.end)
    per_bucket_hit, per_bucket_miss = Counter(), Counter()
    for row in in_period.values('day', 'count_hit', 'count_miss'):
        start = period.bucket_of(row['day'])
        per_bucket_hit[start] += row['count_hit']
        per_bucket_miss[start] += row['count_miss']
    totals = in_period.aggregate(hit=Sum('count_hit'), miss=Sum('count_miss'))
    total_hit, total_miss = totals['hit'] or 0, totals['miss'] or 0
    shown = counted_versions() if not version else [version]
    unsolved = {row['game_version']: row['n'] for row in _builds_in_use()
                .filter(minimal_solution=b'', game_version__in=shown)
                .values('game_version').annotate(n=Count('id')).order_by()}
    return {
        'hits': period.series(per_bucket_hit),
        'misses': period.series(per_bucket_miss),
        'hit_rate': (round(total_hit * 100.0 / (total_hit + total_miss))
                     if (total_hit + total_miss) else None),
        'no_solution': [(VERSION_LABELS.get(slug, slug), unsolved.get(slug, 0))
                        for slug in shown],
    }


DESIGNS = (('atelier', 'New design'), ('enhanced', 'Enhanced'), ('classic', 'Classic'))
THEMES = (('light', 'Light'), ('dark', 'Dark'))
THEME_MODES = (('auto', 'Automatic, follows the system'), ('chosen', 'Chosen on the site'))
DEVICES = (('phone', 'Phone, up to 760 px'), ('tablet', 'Tablet, 761 to 1024 px'),
           ('desktop', 'Desktop, wider'))
DESIGN_COLOURS = {'atelier': 'var(--ad-s1)', 'enhanced': 'var(--ad-s4)', 'classic': 'var(--ad-s2)'}
THEME_COLOURS = {'light': 'var(--ad-s1)', 'dark': 'var(--ad-s2)'}
SPLIT_COLOURS = ('var(--ad-s1)', 'var(--ad-s2)', 'var(--ad-s3)', 'var(--ad-s4)',
                 'var(--ad-s5)', 'var(--ad-est)')


def _split(counts, choices):
    """[{key, label, count, share}] in the order of choices, shares adding up to 100."""
    values = [counts.get(key, 0) for key, _label in choices]
    return [{'key': key, 'label': label, 'count': count, 'share': share}
            for (key, label), count, share in zip(choices, values, _shares(values))]


def usage(period, version):
    """Pages shown per design, theme, theme mode, screen class, language and version."""
    every_row = _for_version(UsageHit.objects.filter(day__gte=period.start, day__lte=period.end),
                             version)
    hits = every_row.filter(NOT_A_ROBOT)

    def by(*fields):
        return {tuple(row[f] for f in fields) if len(fields) > 1 else row[fields[0]]: row['n']
                for row in hits.values(*fields).annotate(n=Sum('count')).order_by()}

    designs = by('design')
    total = sum(designs.values())
    languages = by('language')
    language_choices = [(code, name) for code, name in settings.LANGUAGES]
    if languages.get(''):
        language_choices.append(('', 'Other'))
    pairs = by('design', 'theme')
    looks = [((design, theme), '%s, %s' % (design_label, theme_label.lower()))
             for design, design_label in DESIGNS for theme, theme_label in THEMES]
    per_device = by('device', 'design')
    per_day = defaultdict(Counter)
    for (day, design), n in by('day', 'design').items():
        per_day[design][period.bucket_of(day)] += n
    return {
        'total': total,
        'designs': _split(designs, DESIGNS),
        'themes': _split(by('theme'), THEMES),
        'theme_modes': _split(by('theme_mode'), THEME_MODES),
        'devices': _split(by('device'), DEVICES),
        'languages': _split(languages, language_choices),
        'versions': _split(by('game_version'), [(slug, VERSION_LABELS.get(slug, slug))
                                                for slug in counted_versions()]),
        'looks': _split(pairs, looks),
        'design_by_device': [{'label': label, 'total': sum(per_device.get((device, d), 0)
                                                           for d, _l in DESIGNS),
                              'designs': _split({d: per_device.get((device, d), 0)
                                                 for d, _l in DESIGNS}, DESIGNS)}
                             for device, label in DEVICES],
        'per_bucket': OrderedDict((key, period.series(per_day[key])) for key, _l in DESIGNS),
        'collecting_since': UsageHit.objects.order_by('day').values_list('day', flat=True).first(),
        'robots': robots(every_row, total),
        'sorted_since': sorted_since(UsageHit),
    }


UNIT_WORD = {'day': 'per day', 'week': 'per week', 'month': 'per month'}


def _url(period_key=None, start=None, end=None, version=None, tab=None):
    parts = []
    if start and end:
        parts.append('from=%s&to=%s' % (start, end))
    elif period_key:
        parts.append('period=%s' % period_key)
    if version:
        parts.append('version=%s' % version)
    if tab:
        parts.append('tab=%s' % tab)
    return '?' + '&'.join(parts) if parts else '?'


def filters(period, version, tab=None):
    """What the toolbar needs to draw itself, links included."""
    start, end = period.start.strftime('%Y-%m-%d'), period.end.strftime('%Y-%m-%d')
    keep = (start, end) if period.custom else (None, None)
    if period.approximate:
        start = ''
    return {
        'periods': [{'key': key, 'label': label, 'on': not period.custom and key == period.key,
                     'url': _url(period_key=key, version=version, tab=tab)}
                    for key, (label, _d) in PERIODS.items()],
        'period_key': period.key,
        'period_label': period.label,
        'start': start,
        'end': end,
        'unit': period.unit,
        'unit_word': UNIT_WORD[period.unit],
        'custom': period.custom,
        'versions': [{'slug': None, 'label': 'All versions', 'on': not version,
                      'url': _url(period.key, keep[0], keep[1], None, tab)}] +
                    [{'slug': slug, 'label': VERSION_LABELS.get(slug, slug),
                      'on': slug == version,
                      'url': _url(period.key, keep[0], keep[1], slug, tab)}
                     for slug in counted_versions()],
        'version': version,
        'version_label': VERSION_LABELS.get(version, 'All versions'),
        'previous_label': period.previous_label,
        'today': timezone.localdate().strftime('%Y-%m-%d'),
        'refresh_url': (_url(period.key, keep[0], keep[1], version) + '&refresh=1'
                        + ('&tab=%s' % tab if tab else '')),
        'tab': tab,
    }


def dashboard(refresh=False, period_key=None, version=None, start=None, end=None):
    if refresh:
        cache.delete(FIRST_DAY_KEY)
    period = resolve_period(period_key, start, end)
    version = resolve_version(version)
    # Only presets are cached: a custom range mints a key per date pair, in a
    # cache the whole site shares.
    key = None if period.custom else '%s:%s:%s:%s' % (
        CACHE_KEY, period.key, version or 'all', ','.join(counted_versions()))
    if key and not refresh:
        cached = cache.get(key)
        if cached:
            return cached
    data = {'overview': overview(period, version), 'versions': versions(period, version),
            'community': community(period, version), 'pages': pages(period, version),
            'imports': imports(period, version),
            'exports': exports(period, version),
            'solver': solver(period, version), 'filters': filters(period, version),
            'generated': stamp(timezone.now())}
    if key:
        cache.set(key, data, CACHE_SECONDS)
    return data


SECTIONS = OrderedDict([
    ('overview', overview), ('versions', versions), ('community', community),
    ('pages', pages), ('imports', imports), ('exports', exports), ('solver', solver),
    ('usage', usage),
])

#: Bump it whenever a section's output changes shape: snapshots of another shape are never read
SNAPSHOT_VERSION = 2
#: The "data" stamp of every tab is shown in this zone
STAMP_ZONE = ZoneInfo('Europe/Paris')
SNAPSHOT_LOCK_SECONDS = 600


def _encode(value):
    if isinstance(value, datetime.date) and not isinstance(value, datetime.datetime):
        return {'__date__': value.isoformat()}
    raise TypeError('%r is not stored in a snapshot' % type(value))


def _decode(value):
    if set(value) == {'__date__'}:
        return datetime.date.fromisoformat(value['__date__'])
    return value


def snapshot_key(name, period, version):
    """None for a custom or approximate range: those mint a key per date pair."""
    if period.custom or period.approximate:
        return None
    return 'v%d:%s:%s:%s:%s' % (
        SNAPSHOT_VERSION, name, period.key, version or 'all', ','.join(counted_versions()))


def bounds(period):
    """A snapshot is fresh while the live period still has these bounds, in the zone the periods use."""
    return [period.start.isoformat(), period.end.isoformat()]


def stamp(made):
    return made.astimezone(STAMP_ZONE).strftime('%d/%m %H:%M')


def store_snapshot(key, data, period, made=None):
    made = made or timezone.now()
    payload = json.dumps({'period': bounds(period), 'data': data},
                         default=_encode, separators=(',', ':'))
    try:
        AdminSnapshot.objects.update_or_create(key=key, defaults={'made': made, 'payload': payload})
    except IntegrityError:
        # Another worker stored the same key first
        AdminSnapshot.objects.filter(key=key).update(made=made, payload=payload)
    return made


def read_snapshot(key):
    """(data, made, period bounds) of the stored snapshot, or None."""
    row = AdminSnapshot.objects.filter(key=key).values_list('payload', 'made').first()
    if row is None:
        return None
    try:
        stored = json.loads(row[0], object_hook=_decode)
        return stored['data'], row[1], stored['period']
    except (ValueError, KeyError, TypeError):
        return None


@contextmanager
def _snapshot_lock(key, local=False):
    if connection.vendor != 'mysql':
        if not local:
            yield True
            return
        lock = 'admin_snapshot_lock:' + key
        held = cache.add(lock, 1, SNAPSHOT_LOCK_SECONDS)
        try:
            yield held
        finally:
            if held:
                cache.delete(lock)
        return

    lock = 'dash:' + hashlib.sha256(key.encode()).hexdigest()[:56]
    with connection.cursor() as cursor:
        cursor.execute('SELECT GET_LOCK(%s, 0)', [lock])
        held = cursor.fetchone()[0] == 1
        try:
            yield held
        finally:
            if held:
                try:
                    cursor.execute('SELECT RELEASE_LOCK(%s)', [lock])
                except Exception:
                    connection.close()
                    raise


def _rebuild_snapshot(key, name, period, version, stored, force, local=False):
    with _snapshot_lock(key, local) as held:
        if not held:
            return None
        if connection.vendor == 'mysql':
            current = read_snapshot(key)
            if current and current[2] == bounds(period) and (
                    not force or not stored or current[1] != stored[1]):
                return None
        data = SECTIONS[name](period, version)
        made = store_snapshot(key, data, period)
        return data, made


def section(name, period, version, refresh=False):
    """Return data and its stamp, or (None, None) during a first build elsewhere."""
    key = snapshot_key(name, period, version)
    if key is None:
        return SECTIONS[name](period, version), stamp(timezone.now())
    stored = read_snapshot(key) if not refresh or connection.vendor == 'mysql' else None
    if not refresh and stored and stored[2] == bounds(period):
        return stored[0], stamp(stored[1])
    try:
        built = _rebuild_snapshot(key, name, period, version, stored, refresh, local=bool(stored))
    except Exception:
        if not stored:
            raise
        logger.warning('admin snapshot %s: rebuild failed, serving the one made %s',
                       key, stamp(stored[1]), exc_info=True)
        return stored[0], stamp(stored[1])
    if built is None:
        kept = (read_snapshot(key) or stored) if connection.vendor == 'mysql' else stored
        return (kept[0], stamp(kept[1])) if kept else (None, None)
    data, made = built
    return json.loads(json.dumps(data, default=_encode), object_hook=_decode), stamp(made)


def snapshot_plan():
    plan = [(key, None) for key in PERIODS]
    plan += [(DEFAULT_PERIOD, slug) for slug in counted_versions()]
    return plan


def build_snapshots(force=False):
    """Store every planned section whose snapshot is missing or stale. Answers (stored, skipped).

    Snapshots of another shape version are dropped first.
    """
    AdminSnapshot.objects.exclude(key__startswith='v%d:' % SNAPSHOT_VERSION).delete()
    stored = skipped = 0
    for period_key, version in snapshot_plan():
        period = resolve_period(period_key)
        for name in SECTIONS:
            key = snapshot_key(name, period, version)
            if key is None:
                continue
            kept = read_snapshot(key) if not force or connection.vendor == 'mysql' else None
            if not force and kept and kept[2] == bounds(period):
                skipped += 1
            elif _rebuild_snapshot(key, name, period, version, kept, force) is None:
                skipped += 1
            else:
                stored += 1
    return stored, skipped


# --- charts ---------------------------------------------------------------

# One day of data must not fill the whole chart
WIDEST_BAR = 40


def bar_chart(series, width=560, height=150, colour='var(--ad-s1)'):
    """series is [(label, value)]."""
    if not series:
        return ''
    top = max(v for _l, v in series) or 1
    step = width / float(len(series))
    bar = min(max(step * 0.6, 2), WIDEST_BAR)
    parts = ['<svg viewBox="0 0 %d %d" class="admin-chart" role="img" aria-label="Bar chart" tabindex="0">'
             % (width, height + 18)]
    for i, (label, value) in enumerate(series):
        tall = (value / float(top)) * height
        x = i * step + (step - bar) / 2
        parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" data-tip="%s" data-v="%d"/>'
                     % (x, height - tall, bar, tall, colour, escape(label), value))
    every = max(1, len(series) // 8)
    for i, (label, _v) in enumerate(series):
        if i % every == 0:
            parts.append('<text x="%.1f" y="%d" class="admin-chart-label">%s</text>'
                         % (i * step + step / 2, height + 14, label))
    parts.append('</svg>')
    return ''.join(parts)


def split_bar(rows, colours=None):
    """One bar cut by share, with a legend that says each share; rows come from _split."""
    shown = [row for row in rows if row['count']]
    if not shown:
        return ''
    colour = lambda i, row: (colours or {}).get(row['key']) or SPLIT_COLOURS[i % len(SPLIT_COLOURS)]
    parts = ['<div class="admin-split" role="img" aria-label="%s">' % escape(', '.join(
        '%s %.1f%%' % (row['label'], row['share']) for row in shown))]
    for i, row in enumerate(shown):
        parts.append('<span style="width:%.1f%%;background:%s" title="%s: %d, %.1f%%"></span>'
                     % (row['share'], colour(i, row), escape(row['label']), row['count'], row['share']))
    parts.append('</div><div class="ah-legend">')
    for i, row in enumerate(shown):
        parts.append('<span><i class="ah-sw" style="--ad-c:%s;background-color:%s"></i>%s <b>%.1f%%</b></span>'
                     % (colour(i, row), colour(i, row), escape(row['label']), row['share']))
    parts.append('</div>')
    return ''.join(parts)


def _legend(keys, colours, hatched):
    items = []
    for k in keys:
        colour = colours.get(k, '#888')
        items.append('<span><i class="ah-sw%s" style="--ad-c:%s;background-color:%s"></i>%s</span>'
                     % (' ah-sw-e' if k in hatched else '', colour, colour, escape(k)))
    return '<div class="ah-legend">%s</div>' % ''.join(items)


def stacked_chart(series_by_key, colours, width=560, height=150, hatched=(), pattern_id='est'):
    """{key: [(label, value)]}, every series with the same labels in the same order.

    The keys in hatched are drawn with a hatch pattern instead of a flat fill.
    """
    keys = [k for k in series_by_key if series_by_key[k]]
    if not keys:
        return ''
    length = len(series_by_key[keys[0]])
    totals = [sum(series_by_key[k][i][1] for k in keys) for i in range(length)]
    top = max(totals) or 1
    step = width / float(length)
    bar = min(max(step * 0.6, 2), WIDEST_BAR)
    parts = ['<svg viewBox="0 0 %d %d" class="admin-chart" role="img" aria-label="Stacked bar chart" tabindex="0">'
             % (width, height + 18)]
    fills = {}
    for k in keys:
        if k in hatched:
            colour = colours.get(k, '#888')
            fills[k] = 'url(#%s-%d)' % (pattern_id, len(fills))
            parts.append('<defs><pattern id="%s-%d" width="9" height="9" patternUnits="userSpaceOnUse" '
                         'patternTransform="rotate(45)"><rect width="9" height="9" fill="%s" fill-opacity="0.36"/>'
                         '<rect width="1.4" height="9" fill="%s" fill-opacity="0.55"/></pattern></defs>'
                         % (pattern_id, len(fills) - 1, colour, colour))
    for i in range(length):
        bottom = height
        for k in keys:
            value = series_by_key[k][i][1]
            if not value:
                continue
            tall = (value / float(top)) * height
            bottom -= tall
            parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" '
                         'data-tip="%s" data-s="%s" data-v="%d"/>'
                         % (i * step + (step - bar) / 2, bottom, bar, tall,
                            fills.get(k) or colours.get(k, '#888'),
                            escape(series_by_key[keys[0]][i][0]), escape(k), value))
    every = max(1, length // 8)
    for i in range(length):
        if i % every == 0:
            parts.append('<text x="%.1f" y="%d" class="admin-chart-label">%s</text>'
                         % (i * step + step / 2, height + 14, series_by_key[keys[0]][i][0]))
    parts.append('</svg>')
    parts.append(_legend(keys, colours, hatched))
    return ''.join(parts)
