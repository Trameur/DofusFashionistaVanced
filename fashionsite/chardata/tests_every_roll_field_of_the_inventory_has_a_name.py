# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A screen reader says which stat each roll field and each remove button of the inventory belongs to."""
from unittest import skipIf

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.inventory_script_for_tests import run_on_page
from chardata.models import InventoryFolder, InventoryItem
from chardata.node_for_tests import NODE

LOCKER = 12623


@skipIf(NODE is None, 'node is not installed')
class NamedRollFieldsTests(TestCase):

    def setUp(self):
        user = User.objects.create_user('namedfields', 'namedfields@example.test', 'pw')
        folder = InventoryFolder.objects.create(user=user, name='Bank')
        self.row = InventoryItem.objects.create(folder=folder, item_id=LOCKER).id
        self.client.force_login(user)
        self.page = self.client.get('/inventory/?folder=%d' % folder.id).content.decode('utf-8')

    def test_the_editor_fields_carry_the_name_shown_beside_them(self):
        fields, more = run_on_page(self.page, """
            var one = piece(%d);
            one.edit.click();
            return [one.fields().map(function (field) {
                return [field.getAttribute('aria-label'), field.nextElementSibling.textContent];
            }), one.card.querySelector('.inv-editor-actions select').getAttribute('aria-label')];
        """ % self.row, [self.row])
        self.assertTrue(fields)
        for label, shown in fields:
            self.assertEqual(shown, label)
        self.assertTrue(more)

    def test_the_read_lines_carry_their_stat_on_the_field_and_on_the_button(self):
        self.assertEqual([['Vitality', 'Remove Vitality']], run_on_page(self.page, """
            document.getElementById('inv-text-input').value = '201 Vitality';
            document.getElementById('inv-text-read').click();
            await settled();
            return document.querySelectorAll('#inv-ocr-stats .inv-editor-row').map(function (line) {
                return [line.querySelector('input').getAttribute('aria-label'),
                    line.querySelector('button').getAttribute('aria-label')];
            });
        """))
