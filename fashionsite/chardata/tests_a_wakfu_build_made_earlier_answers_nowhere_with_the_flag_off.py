# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A Wakfu build shared while the flag was on is out of reach of every shared route once it is off."""
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client

from chardata.encoded_char_id import encode_char_id
from chardata.models import BuildComment, BuildTag, BuildVote, Char, WorkshopItem
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_solution_for_tests import ResultPageCase


class AWakfuBuildMadeEarlierAnswersNowhereWithTheFlagOff(ResultPageCase):

    def setUp(self):
        super().setUp()
        self.char.link_shared = True
        self.char.save()
        self.code = encode_char_id(self.char.pk)
        self.reader = Client()
        self.reader.force_login(get_user_model().objects.create_user('reader'))
        cache.clear()

    def test_the_sitemap_lists_the_build_only_with_the_flag_on(self):
        address = '/wakfu/s/Braise/%s/' % self.code
        self.assertContains(self.reader.get('/sitemap-pages.xml'), address)
        with wakfu_flag(False):
            self.assertNotContains(self.reader.get('/sitemap-pages.xml'), 'wakfu')

    def test_no_dofus_route_votes_comments_tags_copies_or_crafts_it(self):
        posts = (('/votebuild/%d/' % self.char.pk, {'vote_type': 'like', 'action': 'add'}),
                 ('/postcomment/%d/' % self.char.pk, {'content': 'hello'}),
                 ('/duplicatesomeonesproject/%s/' % self.code, {}),
                 ('/workshop/addsolution/%d/' % self.char.pk, {}),
                 ('/workshop/solutioningredients/%d/' % self.char.pk, {}))
        builds = Char.objects.count()
        with wakfu_flag(False):
            for visitor in (self.client, self.reader):
                for url, form in posts:
                    with self.subTest(url=url):
                        self.assertEqual(visitor.post(url, form).status_code, 404)
            self.assertEqual(self.client.post('/addtag/%d/' % self.char.pk,
                                              {'tag': 'tank'}).status_code, 404)
        self.assertEqual(Char.objects.count(), builds)
        for model in (BuildVote, BuildComment, BuildTag, WorkshopItem):
            self.assertFalse(model.objects.exists(), model)

    def test_the_same_routes_answer_with_the_flag_on(self):
        self.assertEqual(self.reader.post('/wakfu/votebuild/%d/' % self.char.pk, {
            'vote_type': 'like', 'action': 'add'}).status_code, 200)
        self.assertEqual(self.reader.post('/wakfu/postcomment/%d/' % self.char.pk,
                                          {'content': 'hello'}).status_code, 200)
        self.assertEqual(self.client.post('/wakfu/addtag/%d/' % self.char.pk,
                                          {'tag': 'tank'}).status_code, 200)
