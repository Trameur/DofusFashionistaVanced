# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A lock no search could keep is refused where the player makes it, with the pieces to unlock."""
from bs4 import BeautifulSoup
from django.utils.html import escape

from chardata import wakfu_build_options as options
from chardata import wakfu_search
from chardata.models import Char
from chardata.wakfu_create_view import MESSAGES
from chardata.wakfu_form_for_tests import wakfu_form
from chardata.wakfu_solution_for_tests import LEVEL, ResultPageCase
from fashionistapulp.structure import get_structure
from fashionistapulp.wakfu_model import WakfuBuild


class LockClashTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        structure = get_structure('wakfu')
        self.places = {}
        for type_id, position in structure.get_type_positions():
            self.places.setdefault(type_id, []).append(position)
        self.heads = self.ordinary(['HEAD'])[:2]
        self.belt = self.ordinary(['BELT'])[0]
        self.rings = self.ordinary(['LEFT_HAND', 'RIGHT_HAND'])

    def ordinary(self, positions, low=LEVEL - 30, high=LEVEL):
        """Pieces of these positions anyone can wear, one per name."""
        found = {}
        for item in get_structure('wakfu').get_available_items_list():
            if (sorted(self.places.get(item.type, ())) == positions and low <= item.level <= high
                    and not {'relic', 'epic'}.intersection(item.flags or ())
                    and not getattr(item, 'not_worn_with', ()) and not getattr(item, 'worn_with', ())):
                try:
                    WakfuBuild(get_structure('wakfu'), high, {}, locked=[(item.id, None)], class_id=8)
                except ValueError:
                    continue
                found.setdefault(item.name, item)
        return list(found.values())

    def refusal(self, path, items):
        response = self.client.post(path, wakfu_form(locked=[str(item.id) for item in items]))
        self.assertEqual(400, response.status_code)
        html = response.content.decode('utf-8')
        start = html.index(str(MESSAGES[options.LOCK_CLASH]))
        return html[start:html.index('</li>', start)]

    def test_two_helmets_are_refused_at_creation_and_only_they_are_named(self):
        count = Char.objects.count()
        line = self.refusal('/wakfu/createproject/', [self.belt, *self.heads])
        for item in self.heads:
            self.assertIn(escape(item.name), line)
        self.assertNotIn(escape(self.belt.name), line)
        self.assertEqual(count, Char.objects.count())

    def test_two_helmets_are_refused_in_the_settings_and_the_build_stays(self):
        before = self.choices()
        self.refusal(self.path('saveproject'), self.heads)
        self.assertEqual(before, self.choices())

    def test_two_rings_and_a_helmet_are_accepted(self):
        items = [*self.rings[:2], self.heads[0]]
        self.assertEqual(302, self.client.post(self.path('saveproject'), wakfu_form(
            locked=[str(item.id) for item in items])).status_code)
        self.assertEqual({item.id for item in items}, {ident for ident, _place in self.choices().locked})

    def test_a_third_ring_is_one_too_many(self):
        locked = tuple((item.id, None) for item in self.rings[:3])
        choices = options.WakfuChoices(class_id=8, locked=locked)
        self.assertEqual({item.id for item in self.rings[:3]},
                         set(options.lock_clash(get_structure('wakfu'), LEVEL, choices)))

    def test_a_helmet_locked_in_another_tab_is_named_too(self):
        page = self.client.get(self.path('project')).content.decode('utf-8')
        token = BeautifulSoup(page, 'html.parser').find('input', attrs={'name': 'baseline'})['value']
        options.change(self.char, locked=((self.heads[0].id, None),))
        response = self.client.post(self.path('saveproject'), wakfu_form(
            baseline=token, locked=[str(self.heads[1].id)]))
        self.assertEqual(400, response.status_code)
        self.assertIn(escape(self.heads[0].name), response.content.decode('utf-8').split(
            str(MESSAGES[options.LOCK_CLASH]))[1].split('</li>')[0])

    def lock(self, item, slot):
        return self.client.post(self.path('setitemlocked'),
                                {'locked': 'true', 'item_id': item.id, 'slot': slot}).url

    def test_an_old_result_cannot_lock_a_piece_above_the_new_level(self):
        high = self.ordinary(['HEAD'], LEVEL + 1, LEVEL + 60)[0]
        self.assertIn('done=above_level', self.lock(high, 'HEAD'))
        self.assertEqual((), self.choices().locked)
        self.assertIsNotNone(wakfu_search.key_now(self.char))
        self.assertIn('done=locked', self.lock(self.heads[0], 'HEAD'))

    def test_a_result_piece_cannot_be_locked_against_the_one_of_the_settings(self):
        options.change(self.char, locked=((self.heads[0].id, None),))
        self.assertIn('done=lock_clash', self.lock(self.heads[1], 'HEAD'))
        self.assertEqual(((self.heads[0].id, None),), self.choices().locked)
        self.assertIn('done=locked', self.lock(self.belt, 'BELT'))
        self.assertIn('done=locked', self.lock(self.heads[0], 'HEAD'))

    def test_a_build_already_stored_with_such_locks_opens_and_can_release_one(self):
        options.change(self.char, locked=tuple((item.id, None) for item in self.heads))
        self.text(self.path('project'))
        self.text()
        self.assertIsNotNone(wakfu_search.key_now(self.char))
        self.client.post(self.path('setitemlocked'), {'locked': 'false', 'item_id': self.heads[0].id})
        self.assertEqual(((self.heads[1].id, None),), self.choices().locked)
