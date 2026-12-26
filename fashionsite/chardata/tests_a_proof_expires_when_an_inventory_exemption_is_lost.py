from django.core.cache import cache
from django.test import TestCase

from chardata import proof, resource_ban
from chardata.inventory_solver import get_effective_stat_overrides
from chardata.models import InventoryFolder, InventoryItem
from chardata.options import set_setup_choices
from chardata.presets import WEIGHTS_ONLY_OPTION
from chardata.tests_a_search_stopped_on_time_can_go_on import PROVEN, _FlowMixin, _outcome
from chardata.tests_an_owned_piece_survives_a_resource_ban_in_the_inventory_modes import (
    CRIMSON_PEBBLE, LOCKER,
)
from fashionistapulp.structure import get_structure


class InventoryExemptionProofTests(_FlowMixin, TestCase):

    def test_removing_a_default_roll_piece_retires_the_proof_on_every_surface(self):
        cache.clear()
        self.addCleanup(cache.clear)
        char = self.build()
        folder = InventoryFolder.objects.create(user=self.owner, name='Spare gear')
        owned = InventoryItem.objects.create(folder=folder, item_id=LOCKER)
        set_setup_choices(char, {
            'inventory_mode': 'mixed', 'inventory_folder': folder.id,
            resource_ban.OPTION_KEY: [CRIMSON_PEBBLE], WEIGHTS_ONLY_OPTION: True,
        })
        structure = get_structure(char.game_version)
        self.assertNotIn(LOCKER, resource_ban.items_the_ban_forbids(char, structure))
        self.assertEqual({}, get_effective_stat_overrides(char))
        self.solve(char, _outcome(self.hat, 1000.0, proven=True))
        char.link_shared = True
        char.save()

        def gallery():
            return self.client.get('/sharedbuilds/', HTTP_ACCEPT_LANGUAGE='en')

        def solution_page():
            return self.client.get('/solution/%d/' % char.pk, HTTP_ACCEPT_LANGUAGE='en')

        page = solution_page()
        self.assertEqual(proof.HOLDS, page.context['solver_scope'])
        self.assertContains(page, PROVEN)
        self.assertIn(PROVEN, page.context['share_text'])
        self.assertContains(gallery(), 'class="build-proof-badge"')

        response = self.client.post('/inventory/remove/', {'id': owned.id})
        self.assertEqual(200, response.status_code)
        self.assertEqual({}, get_effective_stat_overrides(char))
        self.assertIn(LOCKER, resource_ban.items_the_ban_forbids(char, structure))
        page = solution_page()
        self.assertEqual(proof.CHANGED, page.context['solver_scope'])
        self.assertNotContains(page, PROVEN)
        self.assertNotIn(PROVEN, page.context['share_text'])
        refreshed_gallery = gallery()
        self.assertContains(refreshed_gallery, 'class="build-card"')
        self.assertNotContains(refreshed_gallery, 'class="build-proof-badge"')
