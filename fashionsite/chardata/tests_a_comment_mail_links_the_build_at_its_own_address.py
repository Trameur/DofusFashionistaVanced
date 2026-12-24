# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The mail about a new comment links the build under its own version, with its name escaped."""
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client

from chardata.solution_view import shared_build_path
from chardata.url_language import SITE_URL
from chardata.wakfu_solution_for_tests import ResultPageCase


class ACommentMailLinksTheBuildAtItsOwnAddress(ResultPageCase):

    def test_a_comment_posted_through_another_version_links_the_wakfu_page(self):
        self.owner.email = 'owner@example.com'
        self.owner.save()
        self.char.link_shared = True
        self.char.char_name = 'a/b ?c#d'
        self.char.save()
        reader = Client()
        reader.force_login(get_user_model().objects.create_user('reader'))
        self.assertEqual(reader.post('/postcomment/%d/' % self.char.pk,
                                     {'content': 'hello'}).status_code, 200)
        path = shared_build_path(self.char)
        self.assertTrue(path.startswith('/wakfu/s/'), path)
        self.assertIn(SITE_URL + path, mail.outbox[0].body)
        self.assertEqual(reader.get(path).status_code, 200)
