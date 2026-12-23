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

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.urls import reverse
from django.http import Http404, HttpResponseRedirect
from django.db import DatabaseError, IntegrityError, transaction
from django.core.signing import (BadSignature, SignatureExpired,
                                 TimestampSigner)
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.http import url_has_allowed_host_and_scheme
from social_django.models import UserSocialAuth
import hashlib
import logging
import requests as http_requests
import unicodedata

from chardata.models import UserAlias
from chardata.public_name import (default_public_name, has_unsafe_character,
                                  public_name_is_taken)
from chardata.util import (HttpResponseText, recaptcha_ok,
                           set_response, version_free_canonical)
from django.utils.translation import gettext as _
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

logger = logging.getLogger(__name__)


# login.js posts SHA256('dofusfashionista' + password), so every stored password
# is make_password(<that hash>). The reset form posts the raw password.
def _prehash_password(raw_password):
    return hashlib.sha256(('dofusfashionista' + raw_password).encode('utf-8')).hexdigest()


# Checked on what the reset form posts, never on a hash
MIN_PASSWORD_LENGTH = 8


# Per-process cache counters: a worker pool multiplies the ceiling, still far from unbounded
LOGIN_FAIL_WINDOW = 15 * 60
LOGIN_FAIL_MAX_PER_USER = 10
LOGIN_FAIL_MAX_PER_IP = 30


def _username_key(username):
    # MySQL's collation logs Bob, BOB and Bób into one account: one counter for all of them
    decomposed = unicodedata.normalize('NFKD', username)
    bare = ''.join(c for c in decomposed
                   if not unicodedata.combining(c) and unicodedata.category(c)[0] != 'C')
    return 'login-fail-user:%s' % bare.casefold().strip()[:80]


def _login_fail_keys(request, username):
    from chardata.solution_view import get_client_ip
    keys = []
    if username:
        keys.append((_username_key(username), LOGIN_FAIL_MAX_PER_USER))
    ip = get_client_ip(request)
    if ip:
        keys.append(('login-fail-ip:%s' % ip, LOGIN_FAIL_MAX_PER_IP))
    return keys


def login_is_throttled(request, username):
    from chardata.rate_limit import hits
    for key, ceiling in _login_fail_keys(request, username):
        if hits(key, LOGIN_FAIL_WINDOW) >= ceiling:
            return True
    return False


def note_login_failure(request, username):
    from chardata.rate_limit import note_hit
    for key, _ceiling in _login_fail_keys(request, username):
        note_hit(key, LOGIN_FAIL_WINDOW)


def clear_login_failures(username):
    # The per-address counter stays: logging into one's own account must not reset a guessing run
    from chardata.rate_limit import clear_hits
    if username:
        clear_hits(_username_key(username))


# Limits reset mails per address; over the limit the page answers the same and sends nothing
RESET_MAIL_WINDOW = 60 * 60
RESET_MAIL_MAX_PER_EMAIL = 3
RESET_MAIL_MAX_PER_IP = 10


def _reset_mail_keys(request, email):
    from chardata.solution_view import get_client_ip
    keys = []
    if email:
        keys.append(('reset-mail:%s' % email.lower()[:120],
                     RESET_MAIL_MAX_PER_EMAIL))
    ip = get_client_ip(request)
    if ip:
        keys.append(('reset-mail-ip:%s' % ip, RESET_MAIL_MAX_PER_IP))
    return keys


def reset_mail_is_throttled(request, email):
    from chardata.rate_limit import hits
    for key, ceiling in _reset_mail_keys(request, email):
        if hits(key, RESET_MAIL_WINDOW) >= ceiling:
            return True
    return False


def note_reset_mail_sent(request, email):
    from chardata.rate_limit import note_hit
    for key, _ceiling in _reset_mail_keys(request, email):
        note_hit(key, RESET_MAIL_WINDOW)

def _get_from_email():
    return getattr(settings, 'DEFAULT_FROM_EMAIL', None) or settings.EMAIL_HOST_USER or 'DofusFashionistaVanced@gmail.com'

def login_page(request, char_id=0):
    return _login_page_generic(request, False, None, char_id, False)

def _page_to_open_next(request):
    address = request.GET.get('next', '')
    if url_has_allowed_host_and_scheme(address, allowed_hosts=None) and address.startswith('/'):
        return address
    return None

def _login_page_generic(request, from_confirmation, prefilled_user, char_id, already_confirmed):
    from chardata.SocialAuthExceptionMiddleware import (SOCIAL_FAILED_PARAM,
                                                        SOCIAL_FAILED_VALUE)
    return set_response(request,
                        'chardata/login.html',
                        {'request': request,
                         'user': request.user,
                         'char_id': char_id,
                         'next_page': _page_to_open_next(request),
                         # Same form under every version
                         'canonical_path': version_free_canonical(
                             'login_page'),
                         'from_confirmation': from_confirmation,
                         'prefilled_user': prefilled_user,
                         'already_confirmed': already_confirmed == 'yes',
                         'min_password_length': MIN_PASSWORD_LENGTH,
                         # Back from a failed Google login: the middleware adds this marker
                         'social_failed': (request.GET.get(SOCIAL_FAILED_PARAM)
                                           == SOCIAL_FAILED_VALUE)})

@sensitive_post_parameters('password')
def register(request):
    if request.method != 'POST':
        ns = request.resolver_match.namespace
        target = f'{ns}:login_page' if ns else 'login_page'
        return HttpResponseRedirect(reverse(target))

    if not settings.DEBUG and not recaptcha_ok(request):
        raise PermissionDenied

    username = unicodedata.normalize('NFC', (request.POST.get('username') or '').strip())
    password = request.POST.get('password', None)
    email = request.POST.get('email', None)

    # The username has to fit UserAlias.alias (50), not just auth_user (150).
    max_username = UserAlias._meta.get_field('alias').max_length
    max_email = User._meta.get_field('email').max_length
    if (not username or not password or len(username) > max_username
            or not email or len(email) > max_email):
        raise PermissionDenied
    try:
        validate_email(email)
    except ValidationError:
        raise PermissionDenied

    if has_unsafe_character(username) or public_name_is_taken(username):
        raise PermissionDenied
        
    if _get_non_social_users_for_email(email):
        return _recover_password_page(request, email, from_register=True)

    try:
        user = User.objects.create_user(username, email, password)
    except IntegrityError:
        raise PermissionDenied
    link = request.build_absolute_uri(
        reverse('confirm_email', args=(username, _generate_token_for_user(user))))
    user.is_active = False
    user.save()
    alias = UserAlias()
    alias.user = user
    alias.alias = default_public_name(user)
    alias.save()

    try:
        send_mail(_('Welcome to The Dofus Fashionista!'),
                  _('Please click the link below to confirm your email and activate your '
                    'account.') + '\n' + link,
                  _get_from_email(),
                  [email])
    # A refused connection or a timeout raises a bare OSError, not SMTPException
    except (OSError, ValueError) as error:
        # The text of the error can hold the address
        logger.error('Registration email could not be sent: %s', type(error).__name__)
        user.delete()
        return set_response(request,
                            'chardata/recover_password.html',
                            {'request': request,
                             'email': email,
                             'from_register': False,
                             'email_send_failed': True})
    
    ns = request.resolver_match.namespace
    target = f'{ns}:check_your_email' if ns else 'check_your_email'
    return HttpResponseRedirect(reverse(target))

def check_your_email(request):
    return set_response(request,
                        'chardata/check_your_email.html', 
                        {'request': request})

def _is_closed(user):
    """An inactive account that logged in before; one waiting for its confirmation never did."""
    return not user.is_active and user.last_login is not None


def confirm_email(request, username, confirmation_token):
    users = User.objects.filter(username=username)

    if not users or len(users) != 1:
        return HttpResponseText('invalid token')

    user = users[0]
    # Constant-time comparison, like the reset token
    if not constant_time_compare(confirmation_token,
                                 _generate_token_for_user(user)) or _is_closed(user):
        return HttpResponseText('invalid token')

    if user.is_active:
        return HttpResponseRedirect(reverse('email_confirmed_page',
                                            args=(username, 'yes')))
    
    user.is_active = True
    try:
        # A save of the whole row would bring back an account deleted meanwhile
        with transaction.atomic():
            user.save(update_fields=['is_active'])
    except DatabaseError:
        return HttpResponseText('invalid token')
    return HttpResponseRedirect(reverse('email_confirmed_page',
                                        args=(username, 'no')))

def email_confirmed_page(request, username, already_confirmed):
    if _name_check_refused(request):
        return HttpResponseRedirect(reverse('login_page'))
    # The url segment is echoed back into the page, so only echo a name that
    # exists: this route takes no token and anyone can put anything in it.
    if not User.objects.filter(username=username).exists():
        raise Http404
    return _login_page_generic(request, True, username, 0, already_confirmed)

NAME_CHECK_WINDOW = 15 * 60
NAME_CHECKS_PER_SESSION = 40
NAME_CHECKS_PER_ADDRESS = 120


def _name_check_refused(request):
    from chardata import visitor_throttle
    limits = ('name-check', NAME_CHECK_WINDOW, NAME_CHECKS_PER_SESSION,
              NAME_CHECKS_PER_ADDRESS)
    if visitor_throttle.reached(request, *limits):
        return True
    visitor_throttle.note(request, *limits)
    return False


@require_POST
def check_if_taken(request):
    if _name_check_refused(request):
        return HttpResponseText('too-many')
    username = (request.POST.get('username') or '').strip()
    if username and (has_unsafe_character(username) or public_name_is_taken(username)):
        return HttpResponseText('username-error')
    return HttpResponseText('ok')
  
@sensitive_post_parameters('password')
@require_POST
def local_login(request):
    username = request.POST.get('username', None)
    password = request.POST.get('password', None)
    if login_is_throttled(request, username):
        return HttpResponseText('too-many')
    user = authenticate(username=username, password=password)
    if user is not None:
        clear_login_failures(username)
        if user.is_active:
            login(request, user)
            return HttpResponseText('ok')
        else:
            return HttpResponseText('confirm-email')
    else:
        # ModelBackend rejects an inactive account first, so a right password here is not a failure
        pending = User.objects.filter(username=username, is_active=False).first()
        if pending is not None and pending.check_password(password):
            return HttpResponseText('confirm-email')
        note_login_failure(request, username)
        return HttpResponseText('invalid')

@require_POST
def logout_view(request):
    next_url = request.POST.get('next') or request.GET.get('next')
    
    # Validate the redirect URL - only use if safe, otherwise default to '/'
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        safe_url = next_url
    else:
        safe_url = '/'

    logout(request)
    return HttpResponseRedirect(safe_url)
        
@sensitive_post_parameters('password', 'newPassword')
@require_POST
def change_password(request):
    username = request.POST.get('username', None)
    password = request.POST.get('password', None)
    new_password = request.POST.get('newPassword', None)
    if not new_password:
        return HttpResponseText('invalid')
    if login_is_throttled(request, username):
        return HttpResponseText('too-many')
    user = authenticate(username=username, password=password)
    if user is not None:
        clear_login_failures(username)
        user.set_password(new_password)
        try:
            with transaction.atomic():
                user.save(update_fields=['password'])
        except DatabaseError:
            return HttpResponseText('invalid')
        return HttpResponseText('ok')
    else:
        note_login_failure(request, username)
        return HttpResponseText('invalid')

def recover_password_email_page(request):
    return set_response(request, 
                        'chardata/pw_recovery_email.html', 
                        {'request': request})
    
    
def recover_password_page(request):
    email = request.POST.get('email', None)
    return _recover_password_page(request, email, from_register=False)
    
def _recover_password_page(request, email, from_register):
    non_social_users = _get_non_social_users_for_email(email)
    
    if not non_social_users:
        return set_response(request,
                            'chardata/recover_password.html',
                            {'request': request,
                             'email': email,
                             'from_register': from_register,
                             'email_send_failed': False})

    # The stored address, never the submitted one: the database collation also
    # matches other spellings, which would receive the link to this account
    stored_address = non_social_users[0].email

    if reset_mail_is_throttled(request, stored_address):
        logger.info('reset mail not sent, over the limit for this hour')
        return set_response(request,
                            'chardata/recover_password.html',
                            {'request': request,
                             'email': email,
                             'from_register': from_register,
                             'email_send_failed': False})

    username = non_social_users[0].username
    password = non_social_users[0].password
    
    link = request.build_absolute_uri(
        reverse('recover_password',
                args=(username, _generate_token_for_password_reset(
                    username, password, stored_address))))
    try:
        send_mail(_('Password change requested for The Dofus Fashionista'),
                  _('A password reset has been requested for The Dofus Fashionista!\n'
                    'Your username is: {username}\n'
                    'Please click the link below to generate a new one for your account.\n'
                    '{link}\n\n'
                    'If you don\'t want to reset your password, just ignore this email.').format(
                        username=username, link=link),
                  _get_from_email(),
                  [stored_address])
    # A refused connection or a timeout raises a bare OSError, not SMTPException
    except (OSError, ValueError) as error:
        logger.error('Password recovery email could not be sent: %s', type(error).__name__)
        return set_response(request,
                            'chardata/recover_password.html',
                            {'request': request,
                             'email': email,
                             'from_register': from_register,
                             'email_send_failed': True})
    note_reset_mail_sent(request, stored_address)
    return set_response(request,
                        'chardata/recover_password.html', 
                        {'request': request,
                         'email': email,
                         'from_register': from_register,
                         'email_send_failed': False})

@sensitive_post_parameters('new_password', 'confirm_password')
def recover_password(request, username, recover_token):
    users = User.objects.filter(username=username)
    
    if not users or len(users) != 1:
        raise PermissionDenied
    
    user = users[0]
    current_password = user.password
    if (_is_closed(user)
            or not _password_reset_token_is_valid(username, current_password, user.email, recover_token)):
        raise PermissionDenied

    username = user.username
    if request.method != 'POST':
        return set_response(request,
                            'chardata/password_reset_form.html',
                            {'request': request,
                             'username': username,
                             'min_password_length': MIN_PASSWORD_LENGTH,
                             'recover_token': recover_token})

    new_password = request.POST.get('new_password', None)
    confirm_password = request.POST.get('confirm_password', None)
    error_message = None

    if not new_password:
        error_message = _('You need to enter a new password.')
    elif len(new_password) < MIN_PASSWORD_LENGTH:
        error_message = (_('Your password must have at least %(count)s characters.')
                         % {'count': MIN_PASSWORD_LENGTH})
    elif new_password != confirm_password:
        error_message = _('The passwords do not match.')

    if error_message:
        return set_response(request,
                            'chardata/password_reset_form.html',
                            {'request': request,
                             'username': username,
                             'min_password_length': MIN_PASSWORD_LENGTH,
                             'recover_token': recover_token,
                             'error_message': error_message})

    user.set_password(_prehash_password(new_password))
    # Completing the reset proves the email, and local_login rejects inactive
    # accounts.
    user.is_active = True
    try:
        with transaction.atomic():
            user.save(update_fields=['password', 'is_active'])
    except DatabaseError:
        raise PermissionDenied
    clear_login_failures(user.username)

    return set_response(request,
                        'chardata/password_was_reset.html',
                        {'request': request,
                         'username': username})

EMAIL_CONFIRMATION_SALT = settings.GEN_CONFIGS["EMAIL_CONFIRMATION_SALT"]
def _generate_token_for_user(user):
    # The id keeps a link from activating a later account that takes the same name
    return salted_hmac(EMAIL_CONFIRMATION_SALT,
                       '%s|%d' % (user.username, user.pk),
                       algorithm='sha1').hexdigest()

PASSWORD_RESET_SALT = settings.GEN_CONFIGS["PASSWORD_RESET_SALT"]


def _password_reset_hmac(username, password, email):
    return salted_hmac(PASSWORD_RESET_SALT, '%s|%s|%s' % (username, password, email),
                       algorithm='sha1').hexdigest()


def _generate_token_for_password_reset(username, password, email):
    """A reset token that expires after PASSWORD_RESET_TIMEOUT, and with the address it went to."""
    return TimestampSigner(salt=PASSWORD_RESET_SALT).sign(
        _password_reset_hmac(username, password, email))


def _password_reset_token_is_valid(username, password, email, token):
    try:
        signed = TimestampSigner(salt=PASSWORD_RESET_SALT).unsign(
            token, max_age=settings.PASSWORD_RESET_TIMEOUT)
    except (BadSignature, SignatureExpired):
        return False
    return constant_time_compare(signed, _password_reset_hmac(username, password, email))

def _get_non_social_users_for_email(email):
    non_social_users = []
    email = (email or '').strip()
    if not email:
        return non_social_users
    wanted = email.casefold()
    for user in User.objects.filter(email__iexact=email):
        # The collation also matches accented spellings, which are other mailboxes
        if user.email.casefold() != wanted:
            continue
        # An account made with a password keeps its reset link once Google is linked to it
        if (user.has_usable_password()
                or not UserSocialAuth.objects.filter(user_id=user.id).exists()):
            non_social_users.append(user)
    return non_social_users
