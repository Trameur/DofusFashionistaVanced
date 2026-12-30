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

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.http import HttpResponseRedirect
from django.conf import settings
from chardata.models import ContactForm
from chardata.rate_limit import note_hit, take_hit
from django.core.mail import send_mail
from smtplib import SMTPException
from chardata.util import (recaptcha_ok, set_response,
                           version_free_canonical, version_reverse)
import logging

logger = logging.getLogger(__name__)

def contact(request):
    # The template shows separate fields when the account has no address.
    known_email = ''
    if request.user.is_authenticated:
        known_email = (request.user.email or '').strip()
    return set_response(request,
                        'chardata/contacts.html',
                        {'form': ContactForm(),
                         'canonical_path': version_free_canonical('contact'),
                         'known_email': known_email})

MAX_SUBJECT = 200
MAX_NAME = 100
MAX_EMAIL = 254
MAX_MESSAGE = 10000  # Matches the contact form textarea limit.

MAIL_FAILED_PARAM = 'mail_failed'
TOO_MANY_PARAM = 'too_many'

MESSAGE_WINDOW = 3600
MESSAGES_PER_WINDOW = 5

NO_NAME = '(no name given)'
NO_ADDRESS = '(no address given)'


def _sender_key(request):
    if request.user.is_authenticated:
        return 'contact-user:%s' % request.user.id
    from chardata.fashionista_build_view import _caller
    return 'contact-address:%s' % _caller(request)


def send_email(request):
    if request.method != 'POST':
        return HttpResponseRedirect(version_reverse(request, 'contact'))

    subject = request.POST.get('topic', '').strip()
    # A form sends each line break as two characters, the page counts one
    message = request.POST.get('message', '').replace('\r\n', '\n').strip()
    from_email = request.POST.get('email', '').strip()
    name = request.POST.get('name', '').strip()

    if not subject or not message:
        return HttpResponseRedirect(version_reverse(request, 'nomessage'))
    if (len(subject) > MAX_SUBJECT or len(message) > MAX_MESSAGE
            or len(name) > MAX_NAME or len(from_email) > MAX_EMAIL):
        return HttpResponseRedirect(version_reverse(request, 'nomessage'))

    reply_to = NO_ADDRESS
    if from_email:
        reply_to = from_email
        try:
            validate_email(from_email)
        except ValidationError:
            reply_to = '%s (not a usable address)' % from_email

    if not settings.DEBUG and not recaptcha_ok(request):
        return HttpResponseRedirect(version_reverse(request, 'nomessage'))

    sender = _sender_key(request)
    if not take_hit(sender, MESSAGE_WINDOW, MESSAGES_PER_WINDOW):
        return HttpResponseRedirect(version_reverse(request, 'nomessage') + '?%s=1' % TOO_MANY_PARAM)

    try:
        send_mail(
            "Fashionista Form: " + subject,
            message + "\n\nfrom: " + (name or NO_NAME) + "\n" + reply_to,
            'DofusFashionistaVanced@gmail.com',
            ['DofusFashionistaVanced@gmail.com']
        )
    except (ValueError, SMTPException, OSError) as e:
        logger.error('Contact form email send failed: %s', e)
        note_hit(sender, MESSAGE_WINDOW, -1)
        return HttpResponseRedirect(version_reverse(request, 'nomessage') + '?%s=1' % MAIL_FAILED_PARAM)

    return HttpResponseRedirect(version_reverse(request, 'thankyou'))
        
def thankyou(request):
    return set_response(request,
                        'chardata/thankyou.html',
                        {})
def nomessage(request):
    return set_response(request,
                        'chardata/nomessage.html',
                        {'mail_failed': MAIL_FAILED_PARAM in request.GET,
                         'too_many': TOO_MANY_PARAM in request.GET})
