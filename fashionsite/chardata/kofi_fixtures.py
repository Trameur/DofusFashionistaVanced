# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Invented Ko-fi calls and accounts for the donation tests."""
import itertools
import json
from urllib.parse import urlencode

from django.contrib.auth.models import User
from django.test import override_settings

from chardata.models import Char, UserAlias

HOOK = '/webhooks/kofi/'
TOKEN = 'invented-token-for-tests'
with_webhook = override_settings(KOFI_WEBHOOK_TOKEN=TOKEN, KOFI_COFFEE_PRICE='3',
                                 KOFI_CURRENCY='EUR')
_numbers = itertools.count(1)


def an_account(alias, username=None):
    number = next(_numbers)
    user = User.objects.create_user(username or 'login%d' % number, 'login%d@example.test' % number,
                                    'pw-42-solid')
    if alias:
        UserAlias.objects.create(user=user, alias=alias)
    return user


def a_build(owner, char_name='Unrelated', name='Unrelated', deleted=False):
    return Char.objects.create(owner=owner, name=name, char_name=char_name, char_class='Iop', char_build='',
                               level=200, link_shared=False, deleted=deleted, minimum_stats=b'',
                               minimum_crits=b'', stats_weight=b'', options=b'', inclusions=b'', exclusions=b'')


def a_payload(**changes):
    """A call as Ko-fi's help page shows it, with a new transaction each time."""
    transaction = 'txn-%d' % next(_numbers)
    payload = {
        'verification_token': TOKEN, 'message_id': 'msg-' + transaction,
        'timestamp': '2026-12-20T09:41:00Z', 'type': 'Donation', 'is_public': True,
        'from_name': 'Willowfern', 'message': '', 'amount': '3.00',
        'url': 'https://ko-fi.com/Home/CoffeeShop?txid=' + transaction,
        'email': 'donor@example.test', 'currency': 'EUR', 'is_subscription_payment': False,
        'is_first_subscription_payment': False, 'kofi_transaction_id': transaction,
        'shop_items': None, 'tier_name': None, 'shipping': None,
        'discord_username': None, 'discord_userid': None}
    payload.update(changes)
    return payload


def send(client, payload):
    return client.post(HOOK, urlencode({'data': json.dumps(payload)}),
                       content_type='application/x-www-form-urlencoded')
