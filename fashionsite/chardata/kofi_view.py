# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The address Ko-fi posts each payment to.

Ko-fi sends a payment again until it gets a 200, so a call that is refused or not
counted gets one too; only a failure on our side asks for another try.
https://help.ko-fi.com/hc/en-us/articles/360004162298-Does-Ko-fi-have-an-API-or-webhook
"""
import json
import logging
from urllib.parse import parse_qs

from django.conf import settings
from django.http import HttpResponse, HttpResponseNotAllowed, HttpResponseNotFound, UnreadablePostError
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables

from chardata import kofi

logger = logging.getLogger(__name__)

MAX_BODY = 32768


def _payload(request):
    """The posted JSON object, in the form field `data` or as the whole body; ValueError otherwise."""
    body = request.read(MAX_BODY + 1)
    if len(body) > MAX_BODY:
        raise ValueError('too large')
    text = body.decode('utf-8')
    if not text.lstrip().startswith('{'):
        text = parse_qs(text, max_num_fields=20).get('data', [''])[0]
    payload = json.loads(text)
    if not isinstance(payload, dict):
        raise ValueError('not an object')
    return payload


def _is_from_kofi(payload):
    token = payload.get('verification_token')
    return isinstance(token, str) and constant_time_compare(
        token.encode('utf-8', 'replace'), settings.KOFI_WEBHOOK_TOKEN)


@csrf_exempt
@sensitive_post_parameters()
@sensitive_variables()
def kofi_webhook(request):
    if not settings.KOFI_WEBHOOK_TOKEN:
        return HttpResponseNotFound()
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    try:
        payload = _payload(request)
        if not _is_from_kofi(payload):
            kofi.note_refused('wrong token')
            return HttpResponse()
    except (ValueError, RecursionError, UnreadablePostError):
        kofi.note_refused('unreadable call')
        return HttpResponse()
    try:
        if payload.get('kofi_transaction_id') == kofi.TEST_TRANSACTION:
            kofi.note_test()
            return HttpResponse()
        try:
            payment = kofi.read_payment(payload)
        except ValueError:
            logger.error('ko-fi webhook: a verified call could not be read, look for the donation on Ko-fi')
            kofi.note_refused('verified donation that could not be read, look for it on Ko-fi')
            return HttpResponse()
        if payment is None:
            kofi.note_refused('payment type that does not count')
        else:
            kofi.record(payment)
    except Exception as error:
        # The type alone: the traceback would carry the payload
        logger.error('ko-fi webhook: donation not noted, %s', type(error).__name__)
        return HttpResponse(status=503)
    return HttpResponse()
