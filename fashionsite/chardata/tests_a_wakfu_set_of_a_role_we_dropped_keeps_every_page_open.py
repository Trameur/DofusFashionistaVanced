# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""One stored set whose role left the presets does not close the pages that list builds."""

from chardata.encoded_char_id import encode_char_id
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution


class AWakfuSetOfARoleWeDroppedKeepsEveryPageOpenTests(ResultPageCase):
    def test_the_lists_the_page_and_its_link_answer(self):
        set_minimal_solution(self.char, make_solution(self.char, preset='dropped_role'))
        self.char.link_shared = True
        self.char.save()
        for path in (self.path('solution'), '/wakfu/loadprojects/', '/wakfu/sharedbuilds/',
                     '/wakfu/s/x/%s/' % encode_char_id(self.char.id),
                     '/wakfu/compare_sets/%d/%d' % (self.char.id, self.char.id)):
            with self.subTest(path):
                self.assertEqual(200, self.client.get(path, follow=True).status_code)
