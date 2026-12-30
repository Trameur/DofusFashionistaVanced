# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Once a moderator has reviewed a comment, only the reports sent after that count against it."""
from unittest import mock

from django.contrib.auth.models import User
from django.test import Client

from chardata import admin_tools_view, comment_view
from chardata.shared_build_comments_for_tests import SharedBuildCase


class AReviewedCommentWaitsForNewReports(SharedBuildCase):

    def report(self, comment, count, prefix):
        for number in range(count):
            reader = Client()
            reader.force_login(User.objects.create_user('%s%d' % (prefix, number)))
            self.assertEqual(200, reader.post(
                '/reportcomment/%d/' % comment.id, {'reason': 'spam'}).status_code)
        comment.refresh_from_db()

    def review(self, comment, action):
        with mock.patch.object(admin_tools_view, '_require_admin'):
            self.assertEqual(200, self.client.post(
                '/admin-comment-action/', {'comment_id': comment.id, 'action': action}).status_code)

    def test_a_restored_comment_is_hidden_again_only_by_as_many_new_reports(self):
        comment = self.a_comment()
        limit = comment_view.AUTO_HIDE_REPORT_THRESHOLD
        self.report(comment, limit, 'first')
        self.assertTrue(comment.deleted)
        self.review(comment, 'restore')
        self.report(comment, limit - 1, 'second')
        self.assertFalse(comment.deleted)
        self.report(comment, 1, 'third')
        self.assertTrue(comment.deleted)

    def test_dismissed_reports_no_longer_count(self):
        comment = self.a_comment()
        limit = comment_view.AUTO_HIDE_REPORT_THRESHOLD
        self.report(comment, limit - 1, 'first')
        self.review(comment, 'dismiss_reports')
        self.report(comment, 1, 'second')
        self.assertFalse(comment.deleted)
