import os
import re

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, TestCase

from chardata import wakfu_build_options, wakfu_deck
from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_spells_data as spells
from chardata.encoded_char_id import encode_char_id
from chardata.models import Char
from chardata.options import set_setup_choices
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_spells_view import POINTS_LIMIT
from fashionistapulp import wakfu_turn, wakfu_value

IOP = 8


class AWakfuBuildKeepsItsDeckAndShowsItsTurnTests(TestCase):
    def setUp(self):
        cache.clear()
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        if not wakfu_deck.slot_levels()[0]:
            self.skipTest('no active slot levels; run generate_wakfu_special_items.py')
        self.owner = User.objects.create_user('owner')
        self.char = self.build(level=245)
        self.client.force_login(self.owner)
        index = spells.index('en')
        own = [index.spells[ident] for ident in index.by_breed[IOP]]
        self.actives = [one.id for one in own if not one.passive]
        self.passives = [one.id for one in own if one.passive]

    def build(self, **fields):
        char = Char.objects.create(owner=self.owner, name='Build', char_name='Build',
                                   char_class='', game_version='wakfu', link_shared=True,
                                   **fields)
        wakfu_build_options.store(char, wakfu_build_options.WakfuChoices(
            class_id=IOP, preset='damage_melee_single', elements=('fire',)))
        return char

    def path(self, char=None):
        return '/wakfu/spells/%d/' % (char or self.char).id

    def linked(self):
        return '/wakfu/spells_linked/Build/%s/' % encode_char_id(self.char.id)

    def html(self, path):
        with wakfu_flag(True):
            response = self.client.get(path)
        self.assertEqual(200, response.status_code, path)
        return response.content.decode('utf-8')

    def post(self, actives, passives, path=None):
        with wakfu_flag(True):
            return self.client.post(path or self.path(),
                                    {'active': actives, 'passive': passives})

    def test_a_saved_deck_reads_back_and_leaves_the_other_choices(self):
        before = wakfu_build_options.read(self.char)
        chosen = self.actives[3], self.actives[0]
        self.assertEqual(302, self.post(chosen, self.passives[:1]).status_code)
        char = Char.objects.get(id=self.char.id)
        self.assertEqual(wakfu_deck.Deck(chosen, tuple(self.passives[:1])),
                         wakfu_deck.read(char))
        self.assertEqual(before, wakfu_build_options.read(char))
        checked = {int(re.search(r'value="(\d+)"', one).group(1))
                   for one in re.findall(r'<input[^>]*>', self.html(self.path()))
                   if re.search(r'name="(active|passive)"', one) and 'checked' in one}
        self.assertEqual(set(chosen) | set(self.passives[:1]), checked)
        self.assertEqual(302, self.post((), ()).status_code)
        self.assertEqual(wakfu_deck.Deck(),
                         wakfu_deck.read(Char.objects.get(id=self.char.id)))

    def test_a_deck_with_too_many_spells_is_refused_and_not_saved(self):
        response = self.post(self.actives[:13], ())
        self.assertEqual(200, response.status_code)
        self.assertIn('There are more active spells than open slots at this level.',
                      response.content.decode('utf-8'))
        self.assertEqual(wakfu_deck.Deck(), wakfu_deck.read(Char.objects.get(id=self.char.id)))

    def test_a_posted_id_no_spell_has_is_refused(self):
        for actives, passives in (((1,), ()), ((), (1,)), (('9' * 300,), ()),
                                  (range(-400, 400), ())):
            response = self.post(actives, passives)
            self.assertEqual(200, response.status_code)
            self.assertIn('This class cannot take one of these spells.',
                          response.content.decode('utf-8'))
        self.assertEqual(wakfu_deck.Deck(), wakfu_deck.read(Char.objects.get(id=self.char.id)))

    def test_a_low_level_build_shows_its_closed_slots(self):
        html = self.html(self.path(self.build(level=40)))
        self.assertEqual(18 - sum(wakfu_deck.slots_open(40)), html.count('wakfu-slot-closed'))

    def test_only_the_owner_writes_the_deck(self):
        with wakfu_flag(True):
            self.assertEqual(403, self.post(self.actives[:1], (), self.linked()).status_code)
            self.client.force_login(User.objects.create_user('stranger'))
            self.assertEqual(403, self.client.get(self.path()).status_code)
            self.assertEqual(403, self.post(self.actives[:1], ()).status_code)
        self.assertEqual(wakfu_deck.Deck(), wakfu_deck.read(Char.objects.get(id=self.char.id)))

    def test_the_shared_page_shows_the_deck_without_its_form(self):
        self.post(self.actives[:2], ())
        self.client.logout()
        html = self.html(self.linked())
        slots = html[html.index('wakfu-deck-slots'):]
        self.assertEqual(2, slots[:slots.index('</ol>')].count('<img'))
        self.assertNotIn('name="active"', html)
        Char.objects.filter(id=self.char.id).update(link_shared=False)
        cache.clear()
        with wakfu_flag(True):
            self.assertEqual(403, self.client.get(self.linked()).status_code)

    def test_a_damaged_deck_reads_as_the_part_that_holds_spell_ids(self):
        first = self.actives[0]
        for held, expected in (
                ([1, 2], ()), ('text', ()), (None, ()), ({'actives': 7}, ()),
                ({'actives': [first, None, '12', True, [3]]}, (first,)),
                ({'actives': [first, 999999999]}, (first, 999999999))):
            char = Char.objects.get(id=self.char.id)
            set_setup_choices(char, {wakfu_deck.KEY: held})
            self.assertEqual(wakfu_deck.Deck(expected, ()), wakfu_deck.read(char), held)
            self.html(self.path())
            self.html(self.linked())

    def test_a_deck_of_another_class_leaves_the_slots(self):
        self.post(self.actives[:2], self.passives[:1])
        wakfu_build_options.change(self.char, class_id=IOP + 1)
        self.char.save()
        html = self.html(self.path())
        slots = html[html.index('wakfu-deck-slots'):]
        self.assertEqual(0, slots[:slots.index('</ol>')].count('<img'))

    def test_a_post_with_no_token_is_refused(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        with wakfu_flag(True):
            self.assertEqual(403, client.post(
                self.path(), {'active': self.actives[:1]}).status_code)
        self.assertEqual(wakfu_deck.Deck(), wakfu_deck.read(Char.objects.get(id=self.char.id)))

    def test_a_typed_sheet_past_the_bounds_is_brought_inside(self):
        html = self.html(self.path() + '?goal=damage&element=fire&reach=melee&s_ap=99999999'
                         '&s_mp=-5&s_wp=99999999')
        self.assertIn('with %d AP, 0 MP' % POINTS_LIMIT, html)

    def test_a_dofus_build_has_no_wakfu_spell_page(self):
        Char.objects.filter(id=self.char.id).update(game_version='dofus3')
        with wakfu_flag(True):
            self.assertEqual(404, self.client.get(self.path()).status_code)
            self.assertEqual(404, self.client.get(self.linked()).status_code)

    def test_the_turn_shown_is_the_one_wakfu_turn_computes(self):
        html = self.html(self.path() + '?goal=damage&element=fire&reach=melee&side=front'
                         '&spells=all&s_ap=12&s_mp=4&s_wp=6&s_ferocity=3&s_dmg_in_percent=500')
        figures = spells.figures(IOP, 245)
        turn = wakfu_turn.best_turn(
            figures.damage, wakfu_value.DamageDealer(('fire',), 'melee'),
            {'ap': 12, 'mp': 4, 'wp': 6, 'dmg_in_percent': 500},
            class_mechanics=figures.mechanics, limits=spells.cast_limits(spells.index('en')),
            slots=wakfu_deck.slots_open(245)[0])
        self.assertGreater(turn.damage, 0)
        self.assertIn('<b>{:,}</b> Damage dealt'.format(round(turn.damage)), html)

    def test_the_turn_of_a_deck_casts_its_spells_only(self):
        damage = [one.id for one in spells.figures(IOP, 245).damage
                  if one.rows and one.rows[0].element == 'fire' and one.ap <= 4]
        self.post(damage[:1], ())
        html = self.html(self.path())
        casts = html[html.index('wakfu-turn-casts'):]
        self.assertEqual(1, casts[:casts.index('</ol>')].count('per cast'))
        self.assertIn(spells.index('en').spells[damage[0]].name,
                      casts[:casts.index('</ol>')])

    def test_no_element_is_chosen_for_the_player(self):
        html = self.html(self.path() + '?goal=damage&reach=melee')
        self.assertNotIn('wakfu-turn-value', html)
        self.assertIn('Choose your elements and the distance to the target', html)

    def test_a_build_with_no_class_links_the_class_list(self):
        char = Char.objects.create(owner=self.owner, name='B', char_name='B', char_class='',
                                   level=10, game_version='wakfu', link_shared=True)
        html = self.html(self.path(char))
        self.assertIn('This build has no Wakfu class yet', html)

    def test_the_build_page_answers_for_every_class_and_goal_in_five_languages(self):
        goals = ('damage', 'heal', 'self_armor', 'ally_armor')
        with wakfu_flag(True):
            for position, (class_id, _name) in enumerate(spells.index('en').classes):
                wakfu_build_options.change(self.char, class_id=class_id)
                language = ('', '/fr', '/es', '/pt', '/de')[position % 5]
                for goal in goals:
                    path = '%s%s?goal=%s&element=fire&element=air&reach=distance&berserk=1' % (
                        language, self.path(), goal)
                    self.assertEqual(200, self.client.get(path).status_code, (class_id, path))
