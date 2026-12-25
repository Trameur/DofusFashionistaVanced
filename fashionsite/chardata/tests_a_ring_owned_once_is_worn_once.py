# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Only items from my inventory wears a ring twice only when the folder holds two copies of it, or both slots are locked on it."""

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase

from chardata.coaching_view import create_build
from chardata.dracorune_fixtures import BetaModelTestCase, SmallModel, build_input
from chardata.fashion_action import _model_input
from chardata.lock_forbid import set_inclusions_dict_and_check_exclusions
from chardata.models import InventoryFolder, InventoryItem
from chardata.options import get_options, set_options
from chardata.proof import settings_key
from chardata.stats_weights import get_stats_weights
from chardata.transcendence_fixtures import plain_piece
from fashionistapulp.structure import get_structure, set_current_game_version


def _setless_rings(version):
    structure = get_structure(version)
    return [item for item in structure.get_available_items_list()
            if structure.get_type_name_by_id(item.type) == 'Ring' and item.set is None
            and item.level <= 200 and item.or_name == item.name]


class ARingOwnedOnceIsWornOnceTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('one-ring', 'one@ring.test', 'pw-42-solid')

    def made(self, version, copies, mode='only', locks=None):
        """(build, solver input) of a build choosing from a folder with that many copies of a ring."""
        set_current_game_version(version)
        request = RequestFactory().post('/')
        request.user = self.owner
        request.game_version = version
        request.session = {}
        char = create_build(request, 'Iop', 200, {'str'}, version)
        folder = InventoryFolder.objects.create(
            user=self.owner, name='folder %d' % char.pk, game_version=version)
        self.ring = _setless_rings(version)[0]
        for _copy in range(copies):
            InventoryItem.objects.create(folder=folder, item_id=self.ring.id)
        set_options(char, dict(get_options(char), inventory_mode=mode, inventory_folder=folder.id))
        if locks:
            set_inclusions_dict_and_check_exclusions(char, {slot: self.ring.id for slot in locks})
        char.save()
        return char, _model_input(request, char, get_stats_weights(char))

    def once(self, *args, **kwargs):
        return self.ring.id in self.made(*args, **kwargs)[1].single_copies

    def test_one_copy_is_worn_once_and_two_copies_twice(self):
        for version in ('dofus3', 'dofus2', 'touch'):
            with self.subTest(version=version):
                self.ring = _setless_rings(version)[0]
                self.assertTrue(self.once(version, 1))
                self.assertFalse(self.once(version, 2))

    def test_a_lock_on_both_slots_wins(self):
        self.ring = _setless_rings('dofus3')[0]
        self.assertTrue(self.once('dofus3', 0, locks=('ring1',)))
        self.assertFalse(self.once('dofus3', 1, locks=('ring1', 'ring2')))

    def test_the_other_modes_and_retro_ask_nothing_more(self):
        for version, mode in (('dofus3', 'mixed'), ('dofus3', 'all'), ('retro', 'only')):
            with self.subTest(version=version, mode=mode):
                self.assertEqual((), self.made(version, 1, mode)[1].single_copies)

    def test_a_second_copy_is_another_question(self):
        char, one = self.made('dofus3', 1)
        before = settings_key(char)
        InventoryItem.objects.create(
            folder=InventoryFolder.objects.get(user=self.owner), item_id=self.ring.id)
        request = RequestFactory().get('/')
        request.user, request.game_version, request.session = self.owner, 'dofus3', {}
        two = _model_input(request, char, get_stats_weights(char))
        self.assertNotEqual(one.cache_key(), two.cache_key())
        self.assertNotEqual(hash(one), hash(two))
        self.assertNotEqual(before, settings_key(char))


class TheModelReadsTheCopiesOfEachSetupTests(BetaModelTestCase):

    def test_a_reused_model_goes_back_to_two_copies(self):
        ring = plain_piece('Ring', {'vit': 100})
        model = SmallModel([ring])
        worn = []
        for single in ([ring.id], []):
            model_input = build_input({'vit': 1})
            model_input.single_copies = tuple(single)
            result = self.solve(model, model_input)
            worn.append(list(result.item_per_slot.values()).count(ring.id))
        self.assertEqual([1, 2], worn)
