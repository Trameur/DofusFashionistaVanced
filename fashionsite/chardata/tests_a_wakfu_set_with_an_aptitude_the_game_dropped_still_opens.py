# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A stored set whose aptitude left the game opens on every page that shows it."""

from chardata.encoded_char_id import encode_char_id
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution

LOST = 999999999


class AWakfuSetWithAnAptitudeTheGameDroppedStillOpensTests(ResultPageCase):
    def test_the_pages_the_link_and_the_codes_answer(self):
        set_minimal_solution(self.char, make_solution(self.char, aptitudes={LOST: 3}))
        self.char.link_shared = True
        self.char.save()
        for path in (self.path('solution'), self.path('export/codes'),
                     '/wakfu/s/x/%s/' % encode_char_id(self.char.id),
                     '/wakfu/compare_sets/%d/%d' % (self.char.id, self.char.id)):
            with self.subTest(path):
                self.assertEqual(200, self.client.get(path, follow=True).status_code)
