import pickle
from types import SimpleNamespace
from unittest.mock import patch

from django.test import RequestFactory
from django.utils.translation import gettext, override

from chardata.fashion_action import _model_input
from chardata.inclusions_view import store_locks
from chardata.tests_the_build_details_page_edits_the_locked_items import _Locks
from fashionistapulp.structure import get_structure


class RingLockTests(_Locks):

    def build(self, version):
        char = self.reload(self.create(version, 60))
        self.ring = SimpleNamespace(id=840003, name='Mist loop', level=5, set=None, removed=False,
                                    type=get_structure().get_type_id_by_name('Ring'))
        items = patch.dict(get_structure().items_dict, {self.ring.id: self.ring})
        items.start()
        self.addCleanup(items.stop)
        return char

    def test_the_first_lock_wins_even_when_it_is_on_the_second_hand(self):
        char = self.build('retro')
        store_locks(char, {'ring2': self.ring.id})
        with override('en'):
            _, notes, _ = store_locks(char, {'ring1': str(self.ring.id)})
            self.assertEqual({'ring2': self.ring.id}, self.locks(char))
            self.assertEqual({'text': gettext('The game does not let you wear this item twice.'),
                              'locked': False}, notes['ring1'])

    def test_refusing_a_duplicate_keeps_the_other_ring_already_locked_there(self):
        char = self.build('retro')
        other = SimpleNamespace(id=840004, name='Rain loop', level=5, set=None, removed=False, type=self.ring.type)
        with patch.dict(get_structure().items_dict, {other.id: other}):
            original = {'ring1': self.ring.id, 'ring2': other.id}
            store_locks(char, original)
            store_locks(char, {'ring2': self.ring.id})
            self.assertEqual(original, self.locks(char))

    def test_the_card_also_refuses_the_second_lock(self):
        char = self.build('retro')
        store_locks(char, {'ring1': self.ring.id})
        answer = self.post('retro', '/setitemlocked/%d/' % char.pk, [
            ('slot', 'ring2'), ('equip', self.ring.name), ('item_id', str(self.ring.id)), ('locked', 'true')])
        self.assertEqual(400, answer.status_code)
        self.assertEqual({'ring1': self.ring.id}, self.locks(char))

    def test_a_saved_duplicate_is_ignored_only_for_the_search(self):
        char = self.build('retro')
        both = {'ring1': self.ring.id, 'ring2': self.ring.id}
        char.inclusions = pickle.dumps(both)
        char.save()
        request = RequestFactory().get('/')
        request.user = self.owner
        request.game_version = 'retro'
        self.assertEqual({'ring1': self.ring.id}, _model_input(request, char, {'vit': 1}).locked_equips)
        self.assertEqual(both, self.locks(char))

    def test_a_game_that_allows_two_setless_rings_keeps_both(self):
        char = self.build('touch')
        both = {'ring1': self.ring.id, 'ring2': self.ring.id}
        store_locks(char, both)
        self.assertEqual(both, self.locks(char))
