from django.test import TestCase


class ThemeCookieTests(TestCase):

    def test_reading_either_address_leaves_the_cookie_alone_and_post_sets_it(self):
        for path, cookie, field, choice in (
                ('/changetheme/', 'theme', 'theme', 'darktheme'),
                ('/changeautotheme/', 'current_auto', 'current', 'lighttheme')):
            with self.subTest(path=path):
                previous = 'lighttheme' if choice == 'darktheme' else 'darktheme'
                self.client.cookies[cookie] = previous
                for method in (self.client.get, self.client.head):
                    answer = method(path)
                    self.assertEqual(405, answer.status_code)
                    self.assertNotIn(cookie, answer.cookies)
                    self.assertEqual(previous, self.client.cookies[cookie].value)
                answer = self.client.post(path, {field: choice})
                self.assertEqual(200, answer.status_code)
                self.assertEqual(choice, answer.cookies[cookie].value)
