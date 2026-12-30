# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Comments on shared builds: posting, deletion, reporting."""

import datetime
import logging

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.db import IntegrityError
from django.http import JsonResponse
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.translation import gettext as _, override as translation_override
from django.views.decorators.http import require_POST

from chardata import user_preferences
from chardata.build_name import display_name, is_placeholder
from chardata.models import BuildComment, Char, CommentReport, UserAlias
from chardata.moderation import validate_comment
from chardata.rate_limit import hits, note_hit, take_hit
from chardata.public_name import shown_name
from chardata.served_versions import is_served
from chardata.supporters import shows_badge, supporter_ids


logger = logging.getLogger(__name__)

MAX_CONTENT_LENGTH = 2000
MIN_CONTENT_LENGTH = 1
AUTO_HIDE_REPORT_THRESHOLD = 3
NOTIFY_EXTRACT_LENGTH = 200

COMMENT_WINDOW = 10 * 60
COMMENTS_PER_USER = 15

NOTIFY_WINDOW = 5 * 60
NOTIFIES_PER_BUILD_AND_OWNER = 1


def _serialize_comment(comment, request_user, supporter=False):
    display_name = shown_name(comment.user)

    can_delete = bool(
        request_user.is_authenticated
        and (request_user.id == comment.user_id or request_user.is_superuser)
    )
    can_report = bool(
        request_user.is_authenticated
        and request_user.id != comment.user_id
    )
    return {
        'id': comment.id,
        'content': comment.content,
        'created_time': comment.created_time.isoformat() if comment.created_time else '',
        'author': display_name,
        'supporter': supporter,
        'can_delete': can_delete,
        'can_report': can_report,
    }


def get_comments_for_build(build, request_user):
    """Return active comments (oldest first) ready for the template."""
    comments = (BuildComment.objects
                .filter(build=build, deleted=False)
                .select_related('user', 'user__useralias')
                .order_by('created_time'))
    comments = list(comments)
    badges = supporter_ids(c.user_id for c in comments)
    return [_serialize_comment(c, request_user, c.user_id in badges) for c in comments]


def _build_share_url(request, build):
    from chardata.solution_view import generate_link
    return generate_link(request, build)


def _author_language(owner):
    """Best-effort language of the build owner. Falls back to LANGUAGE_CODE."""
    chosen = user_preferences.email_language(owner)
    if chosen:
        return chosen
    try:
        if owner.useralias and owner.useralias.language:
            return owner.useralias.language
    except UserAlias.DoesNotExist:
        pass
    return getattr(settings, 'LANGUAGE_CODE', 'en')


def _notify_build_owner(request, build, comment):
    """Email the build owner when someone else comments on their build."""
    owner = build.owner
    if owner is None or not owner.email:
        return
    if owner.id == comment.user_id:
        return  # don't notify self-comments

    # Opt-out check
    try:
        if owner.useralias and not owner.useralias.notify_comments:
            return
    except UserAlias.DoesNotExist:
        pass

    mail_key = 'comment-mail:%s:%s' % (build.id, owner.id)
    if not take_hit(mail_key, NOTIFY_WINDOW, NOTIFIES_PER_BUILD_AND_OWNER):
        return

    try:
        commenter_name = shown_name(comment.user)
        extract = comment.content
        if len(extract) > NOTIFY_EXTRACT_LENGTH:
            extract = extract[:NOTIFY_EXTRACT_LENGTH].rstrip() + '…'

        ctx = {
            'commenter_name': commenter_name,
            'extract': extract,
            'build_url': _build_share_url(request, build),
            'site_name': 'Dofus Fashionista',
        }

        with translation_override(_author_language(owner)):
            named = None if is_placeholder(build.name) else build.name
            ctx['build_name'] = named or build.char_name or display_name(build)
            subject = _('New comment on your build "%(build_name)s"') % {'build_name': ctx['build_name']}
            text_body = render_to_string('chardata/emails/new_comment.txt', ctx)
            html_body = render_to_string('chardata/emails/new_comment.html', ctx)

        try:
            send_mail(
                subject=subject,
                message=text_body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[owner.email],
                html_message=html_body,
            )
        except OSError:
            pass
    except Exception:
        logger.exception('Failed to send new-comment notification',
                         extra={'build_id': build.id, 'comment_id': comment.id})


def _same_comment_just_posted(user, build, content):
    since = timezone.now() - datetime.timedelta(seconds=COMMENT_WINDOW)
    latest = (BuildComment.objects.filter(user=user, build=build, deleted=False, created_time__gte=since)
              .order_by('-created_time', '-id').first())
    return latest if latest is not None and latest.content == content else None


@login_required
@require_POST
def post_comment(request, build_id):
    if hits('comment-user:%s' % request.user.id, COMMENT_WINDOW) >= COMMENTS_PER_USER:
        return JsonResponse(
            {'error': _('You are posting comments too fast. Please try again in a few minutes.')},
            status=429)
    # A form sends each line break as two characters, the page counts one
    content = (request.POST.get('content') or '').replace('\r\n', '\n').strip()
    if len(content) < MIN_CONTENT_LENGTH:
        return JsonResponse({'error': _('Comment is empty')}, status=400)
    if len(content) > MAX_CONTENT_LENGTH:
        return JsonResponse({'error': _('Comment is too long')}, status=400)

    try:
        build = Char.objects.select_related('owner', 'owner__useralias').get(
            id=build_id, link_shared=True, deleted=False)
    except Char.DoesNotExist:
        return JsonResponse({'error': _('Build not found')}, status=404)
    if not is_served(build.game_version):
        return JsonResponse({'error': _('Build not found')}, status=404)

    is_clean, error_message = validate_comment(content, build.game_version)
    if not is_clean:
        return JsonResponse({'error': str(error_message)}, status=400)

    # Sent again after an answer that never came back
    comment = _same_comment_just_posted(request.user, build, content)
    if comment is None:
        comment = BuildComment.objects.create(user=request.user, build=build, content=content)
        note_hit('comment-user:%s' % request.user.id, COMMENT_WINDOW)
        _notify_build_owner(request, build, comment)

    return JsonResponse({'success': True, 'comment': _serialize_comment(
        comment, request.user, shows_badge(request.user))})


def _discussion_is_visible(build):
    return build.link_shared and not build.deleted and is_served(build.game_version)


@login_required
@require_POST
def delete_comment(request, comment_id):
    try:
        comment = BuildComment.objects.get(id=comment_id, deleted=False)
    except BuildComment.DoesNotExist:
        return JsonResponse({'error': _('Comment not found')}, status=404)

    if comment.user_id != request.user.id and not request.user.is_superuser:
        return JsonResponse({'error': _('Not allowed')}, status=403)

    comment.deleted = True
    comment.save(update_fields=['deleted'])
    return JsonResponse({'success': True, 'comment_id': comment.id})


@login_required
@require_POST
def report_comment(request, comment_id):
    try:
        comment = BuildComment.objects.select_related('user', 'build').get(
            id=comment_id, deleted=False)
    except BuildComment.DoesNotExist:
        return JsonResponse({'error': _('Comment not found')}, status=404)

    if not _discussion_is_visible(comment.build):
        return JsonResponse({'error': _('Comment not found')}, status=404)
    if comment.user_id == request.user.id:
        return JsonResponse({'error': _('You cannot report your own comment')}, status=400)

    reason = request.POST.get('reason', 'other')
    if reason not in dict(CommentReport.REASON_CHOICES):
        reason = 'other'

    try:
        CommentReport.objects.create(user=request.user, comment=comment, reason=reason)
    except IntegrityError:
        return JsonResponse({'error': _('You already reported this comment')}, status=400)

    # Notify admins: logger.error routes to the django.request mail_admins
    # handler, whose rate-limit filter dedupes by log location.
    logger.error(
        'Comment %s reported by user %s (reason=%s, build=%s, author=%s): %r',
        comment.id, request.user.id, reason, comment.build_id, comment.user_id,
        comment.content[:200],
    )

    # Auto-hide once enough distinct users have reported it since the last review.
    distinct_reports = (CommentReport.objects
                        .filter(comment=comment, processed=False)
                        .values_list('user_id', flat=True)
                        .distinct()
                        .count())
    auto_hidden = False
    if distinct_reports >= AUTO_HIDE_REPORT_THRESHOLD:
        comment.deleted = True
        comment.save(update_fields=['deleted'])
        auto_hidden = True

    return JsonResponse({
        'success': True,
        'comment_id': comment.id,
        'auto_hidden': auto_hidden,
        'distinct_reports': distinct_reports,
    })
