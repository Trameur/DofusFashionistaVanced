# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The workshop header counts the cards and units on the page after an edit, in the reader's plural form."""
import json

from django.test import SimpleTestCase
from django.utils import translation

from chardata import tests_the_workshop_keeps_edits_while_filtering_crafting_and_adding_cards as edits
from chardata.workshop_view import _meta_forms


class WorkshopHeaderTests(SimpleTestCase):

    exercise = edits.WorkshopEditTests.exercise

    def _headers(self, language):
        with translation.override(language):
            forms = _meta_forms()
        return self.exercise("""
var heading = {};
document.getElementById = id => id === 'ws-meta-count' ? heading
    : id === 'ws-meta-forms-data' ? {textContent: %s} : null;
var inputs = {}, cards = ['5', '6'].map(function (id) {
    var card = element(), input = inputs[id] = element();
    input.value = id === '5' ? '1' : '3';
    card.dataset = {itemId: id};
    card.querySelector = selector => selector === '.ws-qty-input' ? input : null;
    card.contains = () => false;
    return card;
});
document.querySelectorAll = selector => selector === '.ws-card' ? cards : [];
cardRows[5] = [{ankama_id: 4, subtype: 'r', quantity: 25}];
buildCards();
var seen = [];
function type(id, value) {
    inputs[id].value = value;
    inputs[id].input();
    seen.push(heading.textContent);
}
type('5', '40');
type('6', '7');
removedIds['6'] = true;
refreshSummary();
seen.push(heading.textContent);
clearTimeout(saveTimer);
return seen;
""" % json.dumps(json.dumps(forms)))

    def test_a_typed_quantity_and_a_removed_card_change_the_header(self):
        self.assertEqual(['2 items · 43 total', '2 items · 47 total', '1 item · 40 total'], self._headers('en'))
        self.assertEqual(['2 objets · 43 au total', '2 objets · 47 au total', '1 objet · 40 au total'],
                         self._headers('fr'))
