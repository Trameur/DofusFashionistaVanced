from django.test import TestCase


class PetMinimumsTests(TestCase):
    def bwak(self, **filters):
        page = self.client.get('/retro/encyclopedia/', dict(q='Air Bwak', type='Pet', **filters),
                               HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, page.status_code)
        return [entry for entry in page.context['items_page'] if entry['ankama_id'] == 2076
                and entry['ankama_type'] == 'equipment']

    def test_eighty_agility_finds_one_card_and_shows_that_bonus(self):
        card, = self.bwak(stat_key='agi', stat_min=80)
        self.assertEqual('Air Bwak', card['name'])
        self.assertEqual(80, card['stats_map']['agi'])
        self.assertTrue(any('80' in line['text'] and 'Agility' in line['text'] for line in card['stat_lines']))
        self.assertEqual([], self.bwak(stat_key='agi', stat_min=81))

    def test_vitality_and_agility_cannot_come_from_different_meals(self):
        card, = self.bwak(stat_key='vit', stat_min=80)
        self.assertEqual(80, card['stats_map']['vit'])
        self.assertEqual([], self.bwak(stat_key=['agi', 'vit'], stat_min=[80, 80]))

    def test_searching_for_a_bonus_does_not_change_the_cached_base_pet(self):
        before, = self.bwak()
        self.assertEqual({}, before['stats_map'])
        self.bwak(stat_key='agi', stat_min=80)
        after, = self.bwak()
        self.assertEqual(before['id'], after['id'])
        self.assertEqual([], after['stat_lines'])
