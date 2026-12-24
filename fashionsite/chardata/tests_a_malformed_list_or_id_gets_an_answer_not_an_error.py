# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Values no page of ours sends are refused by the build list and the workshop."""
from chardata.wakfu_solution_for_tests import ResultPageCase


class AMalformedListOrIdGetsAnAnswerNotAnError(ResultPageCase):

    def test_deleting_something_else_than_a_list_deletes_nothing(self):
        for prefix in ('', '/wakfu'):
            for sent in ('5', 'null', 'true', '1.5', '{"a": 1}', '"12"', 'x'):
                with self.subTest(prefix=prefix, sent=sent):
                    answer = self.client.post(prefix + '/deleteprojects/', {'projects': sent})
                    self.assertEqual((answer.status_code, answer.content), (200, b'error'))
        self.char.refresh_from_db()
        self.assertFalse(self.char.deleted)

    def test_an_id_too_long_for_the_database_is_refused_by_the_sources(self):
        for prefix in ('', '/wakfu'):
            for ident in ('9' * 25, '-' + '9' * 25):
                with self.subTest(prefix=prefix, ident=ident):
                    answer = self.client.get(
                        prefix + '/workshop/sources/', {'keys': ident + ':item'})
                    self.assertEqual(answer.status_code, 400)
