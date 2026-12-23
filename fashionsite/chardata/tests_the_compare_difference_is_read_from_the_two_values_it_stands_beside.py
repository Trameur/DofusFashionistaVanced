# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The difference cell of a compared spell or weapon subtracts the two normal hits shown on its left, then the two critical ones under the same label."""
import re

from django.test import TestCase

from chardata import tests_the_compare_page_draws_a_share_of_hp_from_each_builds_hp as page_script
from chardata.targets import TARGET_VERSIONS


def _values(markup, label='Crit.'):
    """(first line, critical line or None) of a cell, the numbers as shown."""
    text = re.sub('<(?!br)[^>]*>', '', markup)
    first, _break, second = text.partition('<br>')
    return first.strip(), second.replace(label, '').strip() if second else None


class TheDifferenceCellTests(TestCase):

    setUp = page_script.TheComparePageNumbersTheShareTests.setUp
    _use = page_script.TheComparePageNumbersTheShareTests._use
    _build = page_script.TheComparePageNumbersTheShareTests._build
    _compare = page_script.TheComparePageNumbersTheShareTests._compare

    def _diff(self, first, second, language='en'):
        """The cell of two summaries given as (normal, critical)."""
        build = [self._build(name, 'Iop') for name in ('One', 'Two')]
        asked = ', '.join(
            '{normalAvg: %s, criticalAvg: %s}' % tuple('null' if value is None else value for value in pair)
            for pair in (first, second))
        return self._compare('Iop', build[0], build[1], language=language,
                             probe='formatCompareSpellDiff(%s)' % asked)[0]['probe']

    def test_normal_hits_and_critical_hits_each_have_their_own_line(self):
        markup = self._diff((687, 1173), (800, 1183))
        self.assertEqual(('113', '10'), _values(markup))
        self.assertIn("<span class='small-text'>Crit. ", markup)
        self.assertEqual(('-386', '-426'), _values(self._diff((594, 772), (208, 346))))

    def test_each_line_has_the_colour_of_its_own_sign(self):
        self.assertEqual(['green-text', 'red-text'],
                         re.findall('(?:red|green)-text', self._diff((100, 300), (150, 250))))
        self.assertEqual(['red-text'], re.findall('(?:red|green)-text', self._diff((100, 300), (100, 250))))

    def test_a_line_one_set_lacks_is_not_subtracted(self):
        self.assertEqual(('50', None), _values(self._diff((100, None), (150, 250))))
        self.assertEqual(('-', '-50'), _values(self._diff((None, 300), (150, 250))))

    def test_the_label_is_the_one_of_the_values_in_french(self):
        from django.utils.translation import gettext, override
        with override('fr'):
            label = gettext('Crit.')
        self.assertIn("<span class='small-text'>%s " % label, self._diff((1, 2), (3, 4), language='fr'))

    def test_every_difference_on_the_page_is_the_second_value_less_the_first_in_every_version(self):
        for version in TARGET_VERSIONS:
            with self.subTest(version=version):
                first = self._build('A' + version, 'Iop', version=version)
                second = self._build('B' + version, 'Iop', version=version, level=120)
                spells = self._compare('Iop', first, second, version=version)[0]['spells']
                compared = 0
                for name, drawn in spells.items():
                    left, right = (_values(drawn['builds'][str(build.pk)]['summary'])
                                   for build in (first, second))
                    for shown, one, two in zip(_values(drawn['diff']), left, right):
                        if shown not in (None, '-'):
                            self.assertEqual(int(two) - int(one), int(shown), name)
                            compared += 1
                self.assertGreater(compared, 4)
