# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The same words sent again at once for the same build answer with the comment already there."""
from django.core import mail

from chardata.models import BuildComment
from chardata.shared_build_comments_for_tests import SharedBuildCase


class ACommentSentAgainIsKeptOnce(SharedBuildCase):

    def test_the_second_answer_names_the_first_comment(self):
        first, second = self.comment('a fine build').json(), self.comment('a fine build').json()
        self.assertTrue(second['success'])
        self.assertEqual(first['comment']['id'], second['comment']['id'])
        self.assertEqual(1, BuildComment.objects.count())
        self.assertEqual(1, len(mail.outbox))

    def test_other_words_make_another_comment(self):
        self.comment('a fine build')
        self.comment('with a good ring')
        self.comment('a fine build')
        self.assertEqual(3, BuildComment.objects.count())

    def test_words_deleted_before_can_be_posted_again(self):
        self.comment('a fine build')
        BuildComment.objects.update(deleted=True)
        self.comment('a fine build')
        self.assertEqual(1, BuildComment.objects.filter(deleted=False).count())
