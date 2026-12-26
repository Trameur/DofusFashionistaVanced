import pickle

from chardata.char_blobs import read_char_blob
from chardata.tests_a_piece_its_build_cannot_wear_is_refused_at_every_door import _Build
from fashionistapulp.structure import get_structure


class MalformedExclusionListTests(_Build):

    def test_an_object_a_string_or_an_overflow_cannot_clear_a_visible_exclusion(self):
        char = self._char('dofus3')
        hat = get_structure().get_unique_items_by_type_and_level('Hat', 200)[0].id
        char.exclusions = pickle.dumps([hat])
        char.save()
        for raw in ('{}', '""', '[1e999]'):
            with self.subTest(raw=raw):
                answer = self.client.post('/exclusionspost/%d/' % char.pk, {'exclusions': raw})
                self.assertEqual(400, answer.status_code)
                char.refresh_from_db()
                self.assertEqual([hat], read_char_blob(char.exclusions, [], 'exclusions', char))
