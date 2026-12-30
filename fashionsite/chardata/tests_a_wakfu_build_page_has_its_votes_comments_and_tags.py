# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A Wakfu build page shows votes, comments and tags."""

from django.contrib.auth import get_user_model

from chardata.encoded_char_id import encode_char_id
from chardata.models import BuildComment, BuildTag, UserAlias
from chardata.wakfu_solution_for_tests import ResultPageCase


class WakfuBuildToolsTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.reader = get_user_model().objects.create_user('wakfu_reader', password='x')

    def share(self):
        self.char.link_shared = True
        self.char.save()
        return '/wakfu/s/%s/%s/' % (self.char.char_name, encode_char_id(self.char.id))

    def test_a_private_build_shows_no_vote_and_hides_its_comments(self):
        page = self.text()
        self.assertNotIn('data-wt-vote', page)
        self.assertRegex(page, r'<section [^>]*hidden[^>]*id="comments"')
        self.assertIn('action="/wakfu/addtag/%d/"' % self.char.id, page)
        self.assertIn('/wakfu/workshop/addsolution/%d/' % self.char.id, page)

    def test_a_reader_gets_the_votes_the_comments_and_a_copy_button_that_posts(self):
        shared = self.share()
        UserAlias.objects.update_or_create(user=self.owner, defaults={'alias': 'Pandawa'})
        BuildTag.objects.create(char=self.char, name='donjon', display_name='Donjon')
        self.client.force_login(self.reader)
        self.client.post('/wakfu/votebuild/%d/' % self.char.id,
                         {'vote_type': 'favorite', 'action': 'add'})
        page = self.text(shared)
        self.assertEqual(2, page.count('data-wt-vote='))
        self.assertIn('aria-pressed="true"', page)
        self.assertIn('/wakfu/user/Pandawa/', page)
        self.assertIn('/wakfu/sharedbuilds/?tag=donjon', page)
        self.assertNotIn('/removetag/', page)
        self.assertNotIn('/export/fashionista/', page)
        self.assertNotIn('/piecesource/', page)
        self.assertRegex(page, r'<form [^>]*action="/wakfu/duplicatesomeonesproject/')
        self.assertNotRegex(page, r'href="[^"]*duplicatesomeonesproject')

    def test_a_comment_can_be_deleted_by_its_author_and_reported_by_the_owner(self):
        shared = self.share()
        said = BuildComment.objects.create(user=self.reader, build=self.char, content='<b>Hi</b>')
        page = self.text()
        self.assertIn('&lt;b&gt;Hi&lt;/b&gt;', page)
        self.assertIn('chardata/local_time', page)
        self.assertIn('/wakfu/reportcomment/%d/' % said.id, page)
        self.assertNotIn('/deletecomment/', page)
        self.client.force_login(self.reader)
        self.assertIn('/wakfu/deletecomment/%d/' % said.id, self.text(shared))

    def test_a_visitor_reads_the_counts_and_is_sent_to_sign_in(self):
        shared = self.share()
        self.client.logout()
        page = self.text(shared)
        self.assertNotIn('data-wt-vote', page)
        self.assertNotIn('/workshop/', page.split('<h1')[1])
        self.assertIn('fm-st-like', page)
        self.assertIn('duplicatesomeonesproject', page)
