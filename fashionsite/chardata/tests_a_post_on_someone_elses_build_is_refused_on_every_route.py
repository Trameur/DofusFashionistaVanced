# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Every route whose address names a build refuses another account and a visitor, on a POST as on a GET, and writes nothing."""
from django.contrib.auth.models import User
from django.forms.models import model_to_dict
from django.test import TestCase
from django.urls import get_resolver, reverse

from chardata.models import Char, CharBaseStats

WORKSHOP = {'workshop_add_solution', 'workshop_solution_ingredients'}
SIGN_IN = WORKSHOP | {'add_tag'}


def build_routes():
    names = {}
    for name, entries in get_resolver().reverse_dict.lists():
        if not isinstance(name, str):
            continue
        for possibilities, _pattern, _defaults, _converters in entries:
            for _text, params in possibilities:
                if 'char_id' in params:
                    names[name] = {param: 1 for param in params if param != 'char_id'}
    return names


class APostOnSomeoneElsesBuildTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user('routeowner', 'routeowner@example.test', 'pw')
        self.other = User.objects.create_user('routeother', 'routeother@example.test', 'pw')
        self.char = Char.objects.create(
            name='Private', char_name='Private', char_class='Iop', char_build='build', level=200,
            minimum_stats=b'', minimum_crits=b'', stats_weight=b'', options=b'', inclusions=b'',
            exclusions=b'', owner=self.owner, game_version='dofus3', link_shared=False)
        CharBaseStats.objects.create(char=self.char, stat='Vitality', total_value=5, scrolled_value=5)

    def stored(self):
        return ({key: bytes(value) if isinstance(value, memoryview) else value
                 for key, value in model_to_dict(Char.objects.get(pk=self.char.pk)).items()},
                list(CharBaseStats.objects.filter(char=self.char).values_list(
                    'stat', 'total_value', 'scrolled_value')), Char.objects.count())

    def refusals(self, name, user):
        if user is None and name in SIGN_IN:
            return {302}
        return {404} if name in WORKSHOP else {403}

    def test_every_route_refuses_them_and_keeps_the_build(self):
        routes = build_routes()
        self.assertGreater(len(routes), 45)
        before = self.stored()
        for user in (self.other, None):
            self.client.logout()
            if user is not None:
                self.client.force_login(user)
            for name, others in sorted(routes.items()):
                path = reverse(name, kwargs=dict(others, char_id=self.char.pk))
                with self.subTest(route=name, user=user):
                    refusals = self.refusals(name, user)
                    read, posted = self.client.get(path), self.client.post(path)
                    self.assertIn(read.status_code, refusals | {404, 405})
                    answer = read if posted.status_code == 405 else posted
                    self.assertIn(answer.status_code, refusals)
                    if 302 in refusals:
                        self.assertIn('login', answer['Location'])
        self.assertEqual(before, self.stored())
