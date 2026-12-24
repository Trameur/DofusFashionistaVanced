# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An unlock sent from a page left open names the piece it unlocks: the piece locked in that slot since stays locked."""
from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase

from chardata.coaching_view import create_build
from chardata.lock_forbid import get_inclusions_dict
from fashionistapulp.structure import get_structure, set_current_game_version


class UnlockingAPieceTests(TestCase):

    def test_only_the_named_piece_is_unlocked(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        request = RequestFactory().get('/')
        request.user = User.objects.create_user('unlocker', 'unlocker@example.test', 'pw')
        request.game_version = 'dofus3'
        char = create_build(request, 'Feca', 120, {'cha'}, 'dofus3')
        self.client.force_login(request.user)
        structure = get_structure('dofus3')
        old, new = [item for item in structure.types[120]['Hat'] if not item.removed
                    and not set(structure.get_rows_of_the_same_item(item.id)) - {item.id}][:2]

        def send(item, locked):
            self.assertEqual(200, self.client.post('/setitemlocked/%d/' % char.pk, {
                'slot': 'hat', 'item_id': item.id, 'equip': item.name, 'locked': locked}).status_code)
            char.refresh_from_db()
            return get_inclusions_dict(char).get('hat', '')

        self.assertEqual(new.id, send(new, 'true'))
        self.assertEqual(new.id, send(old, 'false'))
        self.assertEqual('', send(new, 'false'))
