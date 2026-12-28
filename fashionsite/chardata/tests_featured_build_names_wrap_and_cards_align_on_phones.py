import re

from django.test import TestCase

from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _read
from chardata.tests_the_modern_page_sheets_are_built_from_modern_css import rules


class FeaturedBuildNamesWrapAndCardsAlignTests(TestCase):

    def test_only_the_phone_rule_wraps_long_featured_names(self):
        page = _read('templates', 'chardata', 'home.html')
        featured_css = next(css for css in re.findall(r'<style>(.*?)</style>', page, re.S)
                            if '.featured-build-name' in css)
        declarations = [rule for rule in rules(featured_css) if '.featured-build-name {' in rule]
        self.assertEqual([
            '.featured-build-name { font-weight: bold; white-space: nowrap; overflow: hidden; '
            'text-overflow: ellipsis; }',
            '@media (width < 700px) { .featured-build-name { white-space: normal; '
            'overflow-wrap: anywhere; } }',
        ], declarations)

    def test_the_two_card_phone_row_aligns_the_contents_at_the_top(self):
        modern = _read('static', 'chardata', 'modern-home.css')
        phone_rules = [rule for rule in rules(modern) if rule.startswith('@media (500px <= width < 700px)')]
        self.assertTrue(any('grid-template-columns:repeat(2,minmax(0,1fr))' in rule for rule in phone_rules))
        self.assertTrue(any('.featured-build-card{ align-items:start; }' in rule for rule in phone_rules))
