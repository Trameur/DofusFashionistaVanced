"""The spells page of a shared Wakfu build is not indexed, the one of a class is."""
from chardata.encoded_char_id import encode_char_id
from chardata.tests_a_shared_spells_page_is_not_indexed import _read
from chardata.wakfu_solution_for_tests import ResultPageCase


class ASharedWakfuSpellsPageIsNotIndexed(ResultPageCase):

    def robots(self, path):
        page = self.client.get(path, follow=True)
        self.assertEqual(200, page.status_code)
        return _read(page.content.decode('utf-8'), 'name="robots"', 'content')

    def test_the_page_of_a_build_is_not_indexed_and_the_list_of_classes_is(self):
        self.char.link_shared = True
        self.char.save()
        self.assertEqual('noindex, follow',
                         self.robots('/wakfu/spells_linked/Build/%s/' % encode_char_id(self.char.id)))
        self.assertEqual('index, follow', self.robots('/wakfu/spells/'))
