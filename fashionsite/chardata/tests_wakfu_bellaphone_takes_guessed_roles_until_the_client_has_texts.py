import os
import sqlite3

from django.test import SimpleTestCase

from fashionistapulp import wakfu_presets, wakfu_turn, wakfu_value
from fashionistapulp.wakfu_stats import OUT_OF_COMBAT_CAPS

BELLAPHONE = 20
ELEMENTS = wakfu_value.ELEMENTS
LEVEL = 245


class TheBellaphoneTakesGuessedRolesUntilTheClientHasTextsTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from fashionistapulp.fashionista_config import get_items_db_path
        cls.path = get_items_db_path('wakfu')
        cls.conn = None
        if os.path.exists(cls.path):
            cls.conn = sqlite3.connect('file:%s?mode=ro' % cls.path, uri=True)

    @classmethod
    def tearDownClass(cls):
        if cls.conn is not None:
            cls.conn.close()
            cls.conn = None
        super().tearDownClass()

    def setUp(self):
        if self.conn is None:
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        if not self.conn.execute('SELECT 1 FROM breeds WHERE id = ?', (BELLAPHONE,)).fetchone():
            self.skipTest('the Wakfu client of this database has no Bellaphone')

    def test_the_client_names_the_class_and_gives_it_no_role_text(self):
        names = dict(self.conn.execute(
            'SELECT language, name FROM client_breed_names WHERE breed = ?', (BELLAPHONE,)))
        self.assertEqual('Bellaphone', names['en'])
        self.assertEqual('Bellaphone', names['fr'])
        self.assertNotIn(BELLAPHONE, wakfu_presets.class_roles(self.conn))

    def test_the_guessed_role_ids_stand_in_for_the_missing_texts(self):
        known = wakfu_presets.class_roles(self.conn)
        guessed = wakfu_presets.guessed_roles(self.conn, known)
        self.assertEqual({BELLAPHONE}, set(guessed))
        self.assertEqual(wakfu_presets.GUESSED_ROLE_IDS[BELLAPHONE],
                         tuple(one.id for one in guessed[BELLAPHONE]))
        self.assertEqual({None}, {one.key for one in guessed[BELLAPHONE]})
        for one in guessed[BELLAPHONE]:
            self.assertIn(one.id, wakfu_presets.ROLE_OF_ID)

    def test_a_client_text_for_the_class_replaces_the_guess(self):
        known = dict(wakfu_presets.class_roles(self.conn))
        known[BELLAPHONE] = (wakfu_presets.ClientRole(4, 'breed.role.desc.20.4'),)
        self.assertEqual({}, wakfu_presets.guessed_roles(self.conn, known))

    def test_the_official_roles_and_the_reach_follow_the_guess(self):
        self.assertEqual(('heal', 'damage', 'hindrance', 'placement'),
                         wakfu_presets.official_roles(BELLAPHONE, self.path))
        self.assertEqual('mixed', wakfu_presets.class_reach(BELLAPHONE, self.path))
        self.assertEqual('damage_mixed_single',
                         wakfu_presets.default_preset(BELLAPHONE, self.path))

    def test_the_class_is_offered_the_guessed_roles_its_spells_can_read(self):
        offered = wakfu_presets.offered(BELLAPHONE, LEVEL, self.path)
        self.assertEqual('damage_mixed_single', offered[0])
        for preset in ('heal', 'placement', 'hindrance'):
            readable = any(wakfu_presets.reads(BELLAPHONE, family, LEVEL, self.path)
                           for family in wakfu_presets.DEFINING[preset])
            with self.subTest(preset=preset):
                self.assertEqual(readable, preset in offered)
        self.assertNotIn('mule', offered)
        self.assertEqual(set(wakfu_presets.DAMAGE_PRESETS),
                         set(offered) & set(wakfu_presets.DAMAGE_PRESETS))

    def test_every_role_preset_the_class_is_offered_reads_a_component_above_one(self):
        ceiling = {name.lower(): cap for name, cap in OUT_OF_COMBAT_CAPS.items()}
        book = wakfu_turn.SpellBook(self.path)
        try:
            for preset in wakfu_presets.offered(BELLAPHONE, LEVEL, self.path):
                if preset in wakfu_presets.DAMAGE_PRESETS:
                    continue
                with self.subTest(preset=preset):
                    built = wakfu_presets.role(BELLAPHONE, preset, ELEMENTS, LEVEL,
                                               path=self.path)
                    turns = wakfu_presets.build_turns(book, BELLAPHONE, LEVEL, built,
                                                      self.path)
                    worth = wakfu_value.components(built, LEVEL, ceiling, turns)
                    for family in wakfu_value.FAMILY_COMPONENTS:
                        if family in built.shares:
                            self.assertGreater(worth[family], 1, family)
        finally:
            book.close()

    def test_the_class_has_damage_spells_from_the_client_alone(self):
        book = wakfu_turn.SpellBook(self.path)
        try:
            spells = book.spells(BELLAPHONE, LEVEL)
        finally:
            book.close()
        self.assertTrue(any(spell.rows for spell in spells))
