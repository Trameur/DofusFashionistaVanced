# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The roll quality of the smithmagic page falls with a malus worse than its best roll and rises when it is cancelled."""
from django.test import TestCase

from chardata.smithmagic_script_for_tests import run_on_smithmagic

CURSED = {'id': 7, 'name': 'Mist Ring', 'level': 100, 'type_name': 'Ring', 'is_weapon': False,
          'is_hunting': False, 'image_url': '/mist.webp', 'stats': [
              {'key': 'vit', 'name': 'Vitality', 'icon': '', 'value': 250, 'min': 201},
              {'key': 'agi', 'name': 'Agility', 'icon': '', 'value': -30, 'min': -40}]}
READ = """
    function read(id) { return parseFloat($(id).text.match(/([0-9.]+)%/)[1]); }
    function roll(value) { type($('fm-rows').children[1].querySelectorAll('input')[0], value); return read('fm-quality'); }
"""


class RollQualityTests(TestCase):

    def run_page(self, body):
        return run_on_smithmagic(self.client.get('/forgemagie/').content.decode('utf-8'), READ + body, item=CURSED)

    def test_the_plan_reads_the_roll_of_the_malus(self):
        best, worst, cancelled, absurd = self.run_page('return [read("fm-quality"), roll(-40), roll(0), roll(-9999)];')
        self.assertEqual(100, best)
        self.assertLess(worst, 100)
        self.assertGreater(cancelled, 100)
        self.assertEqual(0, absurd)

    def test_the_session_starts_from_the_same_quality(self):
        planned, started = self.run_page("""
            var planned = roll(-40);
            $('fm-sim-start').click();
            return [planned, read('fm-sim-quality')];""")
        self.assertEqual(planned, started)
        self.assertLess(started, 100)
