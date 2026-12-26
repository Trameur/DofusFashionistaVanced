from django.contrib.auth.models import User

from chardata.models import Char, CharBaseStats
from chardata.tests_a_text_that_holds_two_builds_imports_the_first_and_says_so import FIRST, SECOND
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import _ImportPage


class TheConfirmedParagraphTests(_ImportPage):

    def test_the_first_paragraph_keeps_its_points_after_an_earlier_import_without_the_break(self):
        self.client.force_login(User.objects.create_user('paragraphs'))
        first = '\n'.join(FIRST[:3] + ['Points: Strength 300'])
        second = '\n'.join(SECOND[:3] + ['Points: Strength 50'])
        for gap, points in (('\n', 50), ('\n\n', 300)):
            preview, _token = self._preview_then_confirm(first + gap + second)
            self.assertEqual(points, preview.context['base_points'][0]['points'])
            char = Char.objects.order_by('-id').first()
            row = CharBaseStats.objects.get(char=char, stat='Strength')
            self.assertEqual(points, row.total_value - row.scrolled_value)
        self.assertEqual(2, Char.objects.count())
