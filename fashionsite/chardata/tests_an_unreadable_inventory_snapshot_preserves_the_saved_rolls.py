from chardata.tests_an_inventory_answers_only_to_its_account_and_its_version import _Inventory


class UnreadableInventorySnapshotTests(_Inventory):

    def test_only_a_valid_object_can_replace_the_rolls(self):
        for fields in ({'stats': '{'}, {'stats': '[]'}, {'stats': 'null'}, {'stats': ''}, {}):
            with self.subTest(fields=fields):
                answer = self.post(self.owner, '/inventory/update/', id=self.piece.id, **fields)
                self.assertEqual(400, answer.status_code)
                self.assertFalse(answer.json()['ok'])
                self.assertEqual({'vit': 7}, self.rolls())

        answer = self.post(self.owner, '/inventory/update/', id=self.piece.id, stats='{}')
        self.assertEqual(200, answer.status_code)
        self.assertTrue(answer.json()['ok'])
        self.assertEqual({}, self.rolls())
