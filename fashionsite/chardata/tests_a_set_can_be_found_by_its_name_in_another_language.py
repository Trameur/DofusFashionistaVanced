from django.test import TestCase


class SetNamesTests(TestCase):
    def results(self, query, language='en'):
        prefix = '' if language == 'en' else '/' + language
        page = self.client.get(prefix + '/encyclopedia/sets/', {'q': query}, HTTP_ACCEPT_LANGUAGE=language)
        self.assertEqual(200, page.status_code)
        return {entry['name'] for entry in page.context['sets_page']}

    def test_the_french_set_and_member_names_find_the_english_gobball_set(self):
        for query in ('Panoplie du Bouftou', 'Gobball Set', 'Coiffe du Bouftou'):
            with self.subTest(query=query):
                self.assertIn('Gobball Set', self.results(query))

    def test_the_display_language_stays_french_for_an_english_search(self):
        self.assertIn('Panoplie du Bouftou', self.results('Gobball Set', 'fr'))
        self.assertNotIn('Gobball Set', self.results('MicaNonexistentSet'))
