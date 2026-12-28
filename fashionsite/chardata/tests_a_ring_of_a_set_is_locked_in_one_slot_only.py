import pickle
from types import SimpleNamespace
from unittest.mock import patch

from django.test import RequestFactory
from django.utils.translation import gettext, override

from chardata.fashion_action import _model_input
from chardata.inclusions_view import store_locks
from chardata.tests_the_build_details_page_edits_the_locked_items import _Locks
from fashionistapulp.structure import get_structure, set_current_game_version


class SetRingLockTests(_Locks):

    def build(self, version):
        set_current_game_version(version)
        char = self.reload(self.create(version, 60))
        structure = get_structure(version)
        self.ring = SimpleNamespace(id=840013, name='Tide loop', level=5, set=77, removed=False,
                                    type=structure.get_type_id_by_name('Ring'))
        items = patch.dict(structure.items_dict, {self.ring.id: self.ring})
        items.start()
        self.addCleanup(items.stop)
        return char

    def test_neither_page_locks_the_second_copy(self):
        for version in ('dofus3', 'dofus2', 'touch'):
            with self.subTest(version=version), override('en'):
                char = self.build(version)
                _, notes, _ = store_locks(char, {'ring1': self.ring.id, 'ring2': self.ring.id})
                self.assertEqual({'ring1': self.ring.id}, self.locks(char))
                self.assertEqual(gettext('The game does not let you wear this item twice.'),
                                 notes['ring2']['text'])
                answer = self.post(version, '/setitemlocked/%d/' % char.pk, [
                    ('slot', 'ring2'), ('equip', self.ring.name),
                    ('item_id', str(self.ring.id)), ('locked', 'true')])
                self.assertEqual(400, answer.status_code)
                self.assertEqual({'ring1': self.ring.id}, self.locks(char))

    def test_a_stored_second_copy_stays_but_is_left_out_of_the_search(self):
        char = self.build('dofus3')
        both = {'ring1': self.ring.id, 'ring2': self.ring.id}
        char.inclusions = pickle.dumps(both)
        char.save()
        request = RequestFactory().get('/')
        request.user = self.owner
        request.game_version = 'dofus3'
        self.assertEqual({'ring1': self.ring.id},
                         _model_input(request, char, {'vit': 1}).locked_equips)
        self.assertEqual(both, self.locks(char))
