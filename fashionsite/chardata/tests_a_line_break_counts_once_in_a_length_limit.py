# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A comment or a message as long as its field allows is taken, line breaks included."""
from unittest import mock

from django.core import mail
from django.test import TestCase

from chardata import comment_view, contact_view
from chardata.models import BuildComment
from chardata.shared_build_comments_for_tests import SharedBuildCase


def _lines(length):
    return ('abc def' + '\r\n') * (length // 8)


class ALineBreakOfACommentCountsOnce(SharedBuildCase):

    def test_a_comment_that_fills_its_field_is_posted(self):
        self.assertEqual(200, self.comment(_lines(comment_view.MAX_CONTENT_LENGTH)).status_code)
        self.assertNotIn('\r', BuildComment.objects.get().content)

    def test_one_character_more_than_the_field_holds_is_refused(self):
        self.assertEqual(400, self.comment('a b ' * (comment_view.MAX_CONTENT_LENGTH // 4) + 'c').status_code)


class ALineBreakOfAMessageCountsOnce(TestCase):

    def test_a_message_that_fills_its_field_is_sent(self):
        mail.outbox = []
        with mock.patch.object(contact_view, 'recaptcha_ok', return_value=True):
            self.client.post('/send/', {'topic': 'Hello', 'message': _lines(contact_view.MAX_MESSAGE)})
        self.assertEqual(1, len(mail.outbox))
