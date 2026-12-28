from chardata import wakfu_build_options as options
from chardata.wakfu_solution_for_tests import LEVEL, ResultPageCase
from chardata.wakfu_solution_view import NOTES
from fashionistapulp.structure import get_structure


class LonePieceTests(ResultPageCase):
    def lock(self, item, slot):
        return self.client.post(self.path('setitemlocked'),
                                {'locked': 'true', 'item_id': item.id, 'slot': slot}).url

    def setUp(self):
        super().setUp()
        self.structure = get_structure('wakfu')
        places = {}
        for type_id, position in self.structure.get_type_positions():
            places.setdefault(type_id, position)
        self.unfit, self.fit = None, None
        choices = self.choices()
        for item in self.structure.get_available_items_list():
            if item.level > LEVEL or item.type not in places:
                continue
            place = places[item.type]
            refused = options.lock_clash(self.structure, LEVEL, options.lock(
                options.dataclasses.replace(choices, locked=()), item.id, place))
            if refused and self.unfit is None:
                self.unfit = (item, place)
            elif not refused and self.fit is None:
                self.fit = (item, place)
            if self.unfit and self.fit and self.unfit[1] != self.fit[1]:
                break

    def test_the_refusal_does_not_speak_of_other_locks(self):
        item, place = self.unfit
        for before in ((), ((self.fit[0].id, self.fit[1]),)):
            with self.subTest(before=before):
                options.change(self.char, locked=before)
                url = self.lock(item, place)
                self.assertIn('done=cannot_wear', url)
                self.assertEqual(before, self.choices().locked)
                self.assertIn(str(NOTES['cannot_wear']), self.text(url.split('#')[0]))
