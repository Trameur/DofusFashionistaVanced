# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Link Ko-fi webhook donations to site accounts."""
import datetime
import decimal
import hashlib
import logging
import re
import unicodedata
from collections import namedtuple
from string import punctuation
from urllib.parse import unquote

from django.conf import settings
from django.core.cache import cache
from django.db import DatabaseError, IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from chardata import supporters
from chardata.models import Char, KofiDonation, KofiName, SiteSetting
from chardata.public_name import folded_name, looks_like_an_address

logger = logging.getLogger(__name__)

COUNTED_TYPES = ('Donation', 'Subscription')
TEST_TRANSACTION = '00000000-1111-2222-3333-444444444444'
TEST_SETTING = 'kofi_last_test'
REFUSED_SETTING = 'kofi_last_refused'
MESSAGE_DAYS = 30
NAME_DAYS = 365
CANDIDATES = 5
WAITING_SHOWN = 20
LONGEST_TEXT = 2000
CLOSE_ENOUGH = 0.5
BUILDS_SECONDS = 3600

_TRANSACTION = re.compile(r'^[A-Za-z0-9_-]{1,64}$')
_GENERIC = frozenset((
    '', 'kofi', 'kofisupporter', 'supporter', 'asupporter', 'somebody', 'someone', 'anonymous',
    'anonymoussupporter', 'anonyme', 'anonimo', 'anonym', 'unknown', 'guest', 'none', 'null'))
_COURTESY = frozenset((
    'merci', 'bravo', 'super', 'site', 'thanks', 'thank', 'you', 'love', 'great', 'good', 'work',
    'the', 'and', 'for', 'your', 'gracias', 'obrigado', 'obrigada', 'danke', 'dofus', 'build',
    'builds', 'pour', 'les', 'des', 'est', 'coffee', 'cafe', 'kofi', 'fashionista'))
_SEPARATED = (
    r'\b(?:pseudo|pseudonyme|login|username|user name|nick|nickname|ign|account|compte|name|nom|utilisateur|'
    r'nombre|nome|usuario|cuenta|conta|konto|benutzername|profil|profile|perfil)'
    r'(?: (?:on|of|in|sur|du|de|del|en|no|do|auf|der|the|le|la|el|il|site|sitio|seite|dofus|fashionista)){0,5}'
    r' ?[:=] ?["\'\u00ab\u201c]? ?@?(?=\S)(?!https?:)')
_SHOWN = re.compile(r'(?P<separated>' + _SEPARATED + r')|(?<!\w)@(?=\w)'
                    r'|(?P<link>(?<![\w.-])(?:www\.)?dofusfashionista\.gg/(?:[a-z0-9]+/){0,2}user/(?=\S))')
_CLOSING = '.,;:!?)]}>"\'\u00bb\u201d\u2019'

Payment = namedtuple('Payment', 'transaction_id name message day coffees private')
Account = namedtuple('Account', 'user_id name folded')
Mention = namedtuple('Mention', 'user_id start end told')


class CountNeeded(ValueError):
    """The donation needs a coffee count."""


class GenericName(ValueError):
    """The Ko-fi name cannot identify one donor."""


class NameTaken(ValueError):

    def __init__(self, user):
        super().__init__()
        self.user = user


class CapReached(ValueError):
    """The account would exceed the coffee cap."""


def _text(value):
    """Return printable text on one line, or an empty string."""
    if not isinstance(value, str):
        return ''
    words = value[:LONGEST_TEXT].split()
    if len(value) > LONGEST_TEXT:
        words = words[:-1]
    return ''.join(c for c in ' '.join(words) if c.isprintable())


def _is_address(word):
    parts = word.split('@')
    return any(before and '.' in after for before, after in zip(parts, parts[1:]))


def _shortened(text):
    return text if len(text) <= 500 else text[:501].rpartition(' ')[0]


def _without_addresses(text):
    return ' '.join(word for word in text.split(' ') if not _is_address(word))


def coffee_price():
    """Return the price per coffee, or None without a positive price."""
    try:
        price = decimal.Decimal(str(settings.KOFI_COFFEE_PRICE).strip().replace(',', '.'))
    except decimal.InvalidOperation:
        return None
    return price if price.is_finite() and price > 0 else None


def currency():
    return settings.KOFI_CURRENCY.strip().upper()


def _coffees(amount, paid_in):
    """Return a capped coffee count, or None without a price in the payment currency."""
    amount = decimal.Decimal(str(amount).strip())
    if not amount.is_finite() or not 0 < amount < 10 ** 9:
        raise ValueError('amount')
    price = coffee_price()
    if price is None or _text(paid_in).upper() != currency():
        return None
    return int(min(supporters.MAX_COFFEES, max(1, amount / price)))


def _day(stamp):
    today = timezone.localdate()
    try:
        moment = parse_datetime(_text(stamp))
        if moment is None:
            return today
        if timezone.is_naive(moment):
            moment = timezone.make_aware(moment, datetime.timezone.utc)
        return max(supporters.EARLIEST_DAY, min(today, timezone.localdate(moment)))
    except (ValueError, OverflowError):
        return today


def _name(value):
    name = _text(value)
    return name[:100].strip() if _without_addresses(name) == name else ''


def read_payment(payload):
    """Return a Payment, or None for a payment type that does not count."""
    if payload.get('type') not in COUNTED_TYPES:
        return None
    transaction_id = payload.get('kofi_transaction_id')
    if not isinstance(transaction_id, str) or not _TRANSACTION.match(transaction_id):
        raise ValueError('transaction')
    try:
        coffees = _coffees(payload.get('amount'), payload.get('currency'))
    except decimal.DecimalException:
        raise ValueError('amount')
    return Payment(transaction_id, _name(payload.get('from_name')),
                   _shortened(_without_addresses(_text(payload.get('message')))),
                   _day(payload.get('timestamp')), coffees, payload.get('is_public') is not True)


def is_generic(name):
    return ''.join(c for c in folded_name(name) if c.isalnum()) in _GENERIC


def name_key(name):
    return hashlib.sha256(folded_name(name).encode('utf-8')).hexdigest()


def _remembered(name):
    return None if is_generic(name) else KofiName.objects.filter(key=name_key(name)).first()


def remember(typed, user):
    name = _name(typed)
    if is_generic(name):
        raise GenericName()
    with transaction.atomic():
        row, _created = KofiName.objects.get_or_create(
            key=name_key(name), defaults={'user': user, 'by_hand': True})
        if row.user_id != user.pk:
            raise NameTaken(row.user)
        if not row.by_hand:
            row.by_hand = True
            row.save(update_fields=['by_hand'])


def accounts():
    """Return accounts as (ID, public name, folded name) records, excluding email addresses."""
    return [Account(user_id, name, folded_name(name))
            for user_id, name in supporters.every_public_name() if not looks_like_an_address(name)]


def _mentions(message, everyone):
    """Return matched accounts with explicit-name flags, plus a flag for unresolved mentions."""
    text = ' '.join(folded_name(unquote(message)).split())
    shown = {place.end(): place.lastgroup for place in _SHOWN.finditer(text)}
    found, whole = [], set()
    for account in everyone:
        name = account.folded
        start = text.find(name) if name else -1
        while start >= 0:
            end = start + len(name)
            alone = not (start and name[0].isalnum() and text[start - 1].isalnum()
                         or name[-1].isalnum() and text[end:end + 1].isalnum())
            kind = shown.get(start)
            ends = alone and start in shown and _ends(text, end, kind == 'link')
            if ends:
                whole.add((start, end))
            if alone and (ends and kind == 'separated' or not _is_everyday(name)):
                found.append(Mention(account.user_id, start, end, bool(ends and kind)))
            start = text.find(name, start + 1)
    kept = [one for one in found
            if not any(other.start <= one.start and one.end <= other.end
                       and other.end - other.start > one.end - one.start for other in found)]
    return kept, bool(set(shown) - {one.start for one in kept if (one.start, one.end) in whole})


def _ends(text, end, in_link):
    rest = text[end:]
    if in_link:
        rest = rest.removeprefix('/')
    rest = rest.lstrip(_CLOSING)
    if not rest:
        return True
    if rest[0] != ' ':
        return False
    after = rest.split()[0]
    return len(rest) < len(text) - end or not after.strip(_CLOSING) or after.strip(punctuation) in _COURTESY


def _is_everyday(name):
    return len(name) < 3 or name.isdigit() or name in _COURTESY


def _undecided(name):
    key = name_key(name)
    return any(name_key(other) == key for other in KofiDonation.objects.filter(
        state__in=(KofiDonation.WAITING, KofiDonation.ANONYMOUS)).exclude(kofi_name='')
        .values_list('kofi_name', flat=True))


def sure_account(name, message, private=False):
    """Return a single matching account ID, or None when the match is uncertain."""
    generic = is_generic(name)
    if generic and not message:
        return None
    owner = _remembered(name)
    trusted = owner is not None and owner.by_hand
    if trusted and not message:
        return owner.user_id
    everyone = accounts()
    mentions, unknown = _mentions(message, everyone)
    told = {one.user_id for one in mentions if one.told}
    by_name = {owner.user_id} if owner is not None else set()
    if not generic and not trusted:
        folded = folded_name(name)
        by_name |= {one.user_id for one in everyone if one.folded == folded}
    named = by_name | {one.user_id for one in mentions}
    if unknown or len(named) != 1 or not (told or trusted or by_name and not private):
        return None
    if owner is None and not generic and _undecided(name):
        return None
    return named.pop()


def _pairs(folded):
    return {folded[i:i + 2] for i in range(len(folded) - 1)}


def _spellings(name):
    """MySQL folds case and accents in this query. SQLite does not."""
    bases = name, unicodedata.normalize('NFC', name), folded_name(name)
    return {spelling for base in bases for spelling in (base, base.lower(), base.upper(), base.title())}


def builds_named(names):
    """Return {folded name: {owner ID: builds}} for admin suggestions."""
    keys = {'kofi:builds:' + name_key(name): folded_name(name) for name in names if not is_generic(name)}
    known = cache.get_many(keys)
    missing = {folded: {} for key, folded in keys.items() if key not in known}
    if missing:
        spellings = set().union(*(_spellings(name) for name in names if folded_name(name) in missing))
        for owner, *carried in (Char.objects.filter(Q(name__in=spellings) | Q(char_name__in=spellings),
                                                    owner__isnull=False, deleted=False)
                                .values_list('owner_id', 'name', 'char_name')):
            for folded in {folded_name(name) for name in carried} & missing.keys():
                missing[folded][owner] = missing[folded].get(owner, 0) + 1
        cache.set_many({key: missing[folded] for key, folded in keys.items() if folded in missing},
                       BUILDS_SECONDS)
    return {folded: known[key] if key in known else missing[folded] for key, folded in keys.items()}


def candidates(donation, everyone, named=None):
    """Return (user ID, public name, reason) matches in order of likelihood."""
    generic = is_generic(donation.kofi_name)
    mentioned = {one.user_id: one.told for one in _mentions(donation.message, everyone)[0]}
    owner = _remembered(donation.kofi_name)
    folded = folded_name(donation.kofi_name)
    pairs = set() if generic else _pairs(folded)
    builds = (named or {}).get(folded, {})
    ranked = []
    for one in everyone:
        if owner is not None and one.user_id == owner.user_id:
            score, why = 4, 'already linked to this Ko-fi name'
        elif not generic and one.folded == folded:
            score, why = 3, 'same name'
        elif one.user_id in mentioned:
            score, why = 2 + mentioned[one.user_id] / 2, 'named in the message'
        elif one.user_id in builds:
            count = builds[one.user_id]
            score = 2 - 1 / (count + 1)
            why = '1 build carries this name' if count == 1 else '%d builds carry this name' % count
        else:
            theirs = _pairs(one.folded) if pairs else ()
            score = 2 * len(pairs & theirs) / (len(pairs) + len(theirs)) if theirs else 0
            why = 'close name'
        if score >= CLOSE_ENOUGH:
            ranked.append((-score, one.name, one.user_id, why))
    return [(user_id, name, why) for _score, name, user_id, why in sorted(ranked)[:CANDIDATES]]


def record(payment):
    """Return the recorded donation, or None for a duplicate transaction."""
    if KofiDonation.objects.filter(transaction_id=payment.transaction_id).exists():
        return None
    user_id = None
    if payment.coffees is not None:
        user_id = sure_account(payment.name, payment.message, payment.private)
    try:
        with transaction.atomic():
            donation = KofiDonation.objects.create(
                transaction_id=payment.transaction_id, kofi_name=payment.name, day=payment.day,
                coffees=payment.coffees, message=payment.message)
            if user_id:
                from django.contrib.auth.models import User
                try:
                    with transaction.atomic():
                        _give(donation, User.objects.get(pk=user_id), KofiDonation.AUTOMATIC)
                except CapReached:
                    pass
            if payment.coffees is not None and donation.user_id is None:
                donation.entry = supporters.add_anonymous(payment.coffees, payment.day)
                donation.save(update_fields=['entry'])
    except IntegrityError:
        if KofiDonation.objects.filter(transaction_id=payment.transaction_id).exists():
            return None
        raise
    return donation


def _give(donation, user, state):
    row, created = supporters.credit(donation.coffees, donation.day, user=user, by_hand=False)
    if row.capped:
        raise CapReached()
    # Donations linked since the last badge end share that end date.
    since_the_end = KofiDonation.objects.filter(user=user, ended__isnull=False)
    donation.ended = row.ended
    if created or row.ended:
        since_the_end.update(ended=None)
    else:
        donation.ended = since_the_end.values_list('ended', flat=True).first()
    donation.user, donation.state, donation.message, donation.entry = user, state, '', None
    donation.save()
    if not is_generic(donation.kofi_name):
        key = name_key(donation.kofi_name)
        if state == KofiDonation.BY_HAND:
            KofiName.objects.update_or_create(key=key, defaults={'user': user, 'by_hand': True})
        else:
            KofiName.objects.get_or_create(key=key, defaults={'user': user})
    return row


def _count(donation, coffees):
    if donation.entry is not None:
        donation.coffees = donation.entry.coffees
    elif donation.coffees is None:
        if coffees is None:
            raise CountNeeded()
        donation.coffees = coffees


def link(donation_id, user, coffees=None, only_waiting=False):
    """Return the credited account row, or None if no donation can be linked."""
    linkable = Q(state=KofiDonation.WAITING)
    if not only_waiting:
        linkable |= Q(entry__isnull=False)
    with transaction.atomic():
        donation = KofiDonation.objects.select_for_update().filter(linkable, pk=donation_id).first()
        if donation is None:
            return None
        _count(donation, coffees)
        entry = donation.entry
        row = _give(donation, user, KofiDonation.BY_HAND)
        if entry is not None:
            entry.delete()
    return row


def keep_anonymous(donation_id, coffees=None):
    """Return the anonymous donation, or None if none is waiting."""
    with transaction.atomic():
        donation = (KofiDonation.objects.select_for_update()
                    .filter(pk=donation_id, state=KofiDonation.WAITING).first())
        if donation is None:
            return None
        _count(donation, coffees)
        if donation.entry is None:
            donation.entry = supporters.add_anonymous(donation.coffees, donation.day)
        donation.state, donation.message = KofiDonation.ANONYMOUS, ''
        donation.save()
    return donation


def undo(donation_id, state=KofiDonation.WAITING, recipient=None):
    """Return (donation, account) after unlinking, or None if there is no link."""
    with transaction.atomic():
        donation = (KofiDonation.objects.select_for_update()
                    .filter(pk=donation_id, user__isnull=False).first())
        if donation is None or (recipient is not None and donation.user_id != recipient):
            return None
        user = donation.user
        supporters.take_back(user, donation)
        KofiName.objects.filter(key=name_key(donation.kofi_name), user=user).delete()
        donation.user, donation.state, donation.ended = None, state, None
        donation.entry = supporters.add_anonymous(donation.coffees, donation.day)
        donation.save()
    return donation, user


def _note(key, words=''):
    SiteSetting.objects.update_or_create(
        key=key, defaults={'value': timezone.now().strftime('%Y-%m-%d %H:%M UTC') + words})


def note_test():
    _note(TEST_SETTING)


def note_refused(reason):
    logger.warning('ko-fi webhook: %s', reason)
    if cache.add('kofi:refused:' + reason.replace(' ', '-'), 1, 60):
        try:
            _note(REFUSED_SETTING, ', ' + reason)
        except DatabaseError as error:
            logger.warning('ko-fi webhook: refusal not kept, %s', type(error).__name__)


def forget_old_texts():
    today = timezone.localdate()
    (KofiDonation.objects.filter(day__lte=today - datetime.timedelta(days=MESSAGE_DAYS))
     .exclude(message='').update(message=''))
    (KofiDonation.objects.filter(user__isnull=True, day__lte=today - datetime.timedelta(days=NAME_DAYS))
     .exclude(kofi_name='').update(kofi_name=''))


def forget_old_texts_hourly():
    if cache.add('kofi:old-texts', 1, 3600):
        forget_old_texts()


def waiting_count():
    return KofiDonation.objects.filter(state=KofiDonation.WAITING).count()


def panel():
    """Return the webhook status, waiting donations and recent links."""
    forget_old_texts()
    waiting = list(KofiDonation.objects.filter(state=KofiDonation.WAITING)
                   .order_by('day', 'pk')[:WAITING_SHOWN])
    everyone = accounts() if waiting else ()
    named = builds_named([donation.kofi_name for donation in waiting])
    recent = list(KofiDonation.objects.filter(user__isnull=False).select_related('user')
                  .order_by('-day', '-pk')[:20])
    notes = dict(SiteSetting.objects.filter(key__in=(TEST_SETTING, REFUSED_SETTING)).values_list('key', 'value'))
    return {
        'on': bool(settings.KOFI_WEBHOOK_TOKEN), 'price': coffee_price(), 'currency': currency(),
        'last_test': notes.get(TEST_SETTING), 'last_refused': notes.get(REFUSED_SETTING),
        'waiting_total': waiting_count(),
        'waiting': [(donation, candidates(donation, everyone, named), not is_generic(donation.kofi_name))
                    for donation in waiting],
        'recent': [(donation, supporters.public_name(donation.user)) for donation in recent],
    }
