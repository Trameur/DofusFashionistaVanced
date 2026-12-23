# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Each data pipeline picks the default element of every class again, after the spells it depends on are written."""
import os

from django.test import SimpleTestCase

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LAST_SPELL_STEP = {'update_data.py': '"spells', 'update_data_beta.py': '"spells',
                   'update_data_touch.py': '"spells/defense"', 'update_data_retro.py': '"spells/defense"'}


class EveryPipelinePicksTheDefaultElementsTests(SimpleTestCase):

    def test_the_step_comes_after_the_spells_and_before_the_last_check(self):
        for name, spells in LAST_SPELL_STEP.items():
            with self.subTest(pipeline=name):
                with open(os.path.join(ROOT, name), encoding='utf-8') as handle:
                    text = handle.read()
                body = text[text.index('def main('):]
                step = body.index('step("elements/defaults"')
                self.assertLess(body.rindex(spells, 0, step), step)
                self.assertNotIn(spells, body[step:])
                self.assertLess(step, body.index('step("verify/rebuild"'))
