# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The page kept for a shared build is dropped when the build changes: the next visitor reads the new set."""
import pickle

from chardata.char_blobs import read_char_blob
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import A_READER, _Doors
from fashionistapulp.structure import get_structure


class TheSharedPageFollowsTheBuildTests(_Doors):

    def wear(self, hat):
        self.live.refresh_from_db()
        worn = read_char_blob(self.live.minimal_solution, None, 'minimal_solution', self.live)
        worn.item_per_slot = {'hat': hat.id}
        self.live.minimal_solution = pickle.dumps(worn)
        self.live.save()

    def test_a_changed_hat_replaces_the_one_shown(self):
        first, second = [hat for hat in get_structure('dofus3').types[200]['Hat']
                         if not hat.removed and hat.name.isalpha()][:2]
        for hat, other in ((first, second), (second, first)):
            with self.subTest(hat=hat.name):
                self.wear(hat)
                for _ in range(2):
                    html = self.client.get('/s/livebuild/%s/' % self.live_code,
                                           HTTP_USER_AGENT=A_READER).content.decode('utf-8')
                    self.assertIn(hat.name, html)
                    self.assertNotIn(other.name, html)
