"""Two requests on the same builds lock them in the order of their ids."""
import json

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase

from chardata.account_deletion_fixtures import a_build
from chardata.models import Char
from chardata.tests_a_deleted_build_can_be_brought_back import undo_form


class OrderOfTheWritesTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user('keeper')
        self.client.force_login(self.owner)
        self.ids = [a_build(self.owner, name).pk for name in ('First', 'Second', 'Third')]

    def written(self, address, form):
        order = []

        def execute(run, sql, params, many, context):
            if sql.startswith('UPDATE "chardata_char"'):
                order.append(params[-1])
            return run(sql, params, many, context)

        with connection.execute_wrapper(execute):
            self.answer = self.client.post(address, form)
        return order

    def test_any_order_asked_is_written_in_the_order_of_the_ids(self):
        first, second, third = self.ids
        asked = [third, str(first), second, str(third)]
        self.assertEqual(self.ids, self.written('/deleteprojects/', {'projects': json.dumps(asked)}))
        self.assertEqual(b'ok', self.answer.content)
        self.assertEqual(self.ids, self.written('/restoreprojects/', undo_form(self.client)))
        self.assertEqual(3, Char.objects.filter(owner=self.owner, deleted=False).count())

    def test_an_id_too_long_to_read_deletes_nothing(self):
        asked = json.dumps([self.ids[0], '9' * 5000])
        self.assertEqual([], self.written('/deleteprojects/', {'projects': asked}))
        self.assertEqual(404, self.answer.status_code)
