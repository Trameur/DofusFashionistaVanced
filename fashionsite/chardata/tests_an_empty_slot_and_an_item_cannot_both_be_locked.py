from types import SimpleNamespace
from unittest.mock import patch

from chardata.inclusions_view import store_locks
from chardata.lock_forbid import get_empty_slots, set_empty_slot, set_item_included
from chardata.tests_the_build_details_page_edits_the_locked_items import _Locks
from fashionistapulp.structure import get_structure


class EmptySlotTests(_Locks):

    def setUp(self):
        super().setUp()
        self.char = self.reload(self.create('dofus3'))
        hat = SimpleNamespace(id=840001, name='Cloud hood', level=1, removed=False)
        items = patch.dict(get_structure().items_dict, {hat.id: hat})
        items.start()
        self.addCleanup(items.stop)
        self.hat = hat.id

    def test_keeping_a_slot_empty_drops_its_piece_only(self):
        set_item_included(self.char, self.hat, 'hat', True)
        self.assertEqual({'hat': self.hat}, self.locks(self.char))
        set_empty_slot(self.char, 'hat', True)
        self.assertEqual({}, self.locks(self.char))
        self.assertEqual(['hat'], get_empty_slots(self.reload(self.char)))

    def test_a_replacement_cancels_only_its_own_empty_lock_from_either_page(self):
        set_empty_slot(self.char, 'boots', True)
        for page in ('card', 'details'):
            with self.subTest(page=page):
                set_empty_slot(self.char, 'hat', True)
                if page == 'card':
                    set_item_included(self.char, self.hat, 'hat', True)
                else:
                    store_locks(self.char, {'hat': str(self.hat)})
                self.assertEqual({'hat': self.hat}, self.locks(self.char))
                self.assertEqual(['boots'], get_empty_slots(self.reload(self.char)))
