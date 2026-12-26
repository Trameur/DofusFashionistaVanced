import json

from django.test import TestCase


class MalformedComparisonLinkTests(TestCase):

    def test_an_unclosed_bracket_gets_the_invalid_link_answer(self):
        answer = self.client.post('/choose_compare_sets_post/', {
            'links': json.dumps(['https://[', 'x'])}, HTTP_ACCEPT_LANGUAGE='en')
        self.assertContains(answer, 'Error: https://[ is not a valid share link')
