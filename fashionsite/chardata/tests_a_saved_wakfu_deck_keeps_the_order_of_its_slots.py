import json
from pathlib import Path
import re
import shutil
import subprocess
from unittest import skipUnless

from django.template import Context, Template
from django.test import SimpleTestCase

ROOT = Path(__file__).parent
SCRIPT = ROOT / 'static' / 'chardata' / 'wakfu-deck.js'
PAGE = ROOT / 'templates' / 'chardata' / 'wakfu' / 'spells_build.html'

EDITOR = """
const listeners = {};
const form = {addEventListener(name, fn) { listeners[name] = fn; }};
const slots = saved.map(id => ({
    querySelector() { return {dataset: {spellId: id}}; },
    appendChild(image) { this.shown = image.title; }
}));
const boxes = ['11', '22', '33', '44'].map(value => ({
    value, checked: saved.includes(value),
    parentNode: {
        classList: {contains() { return false; }},
        querySelector() { return {cloneNode: () => ({}), textContent: value}; }
    },
    addEventListener(name, fn) { this[name] = fn; }
}));
const kind = {
    dataset: {deckKind: 'active'}, closest() { return form; },
    querySelectorAll(selector) { return selector.startsWith('input') ? boxes : slots; }
};
const document = {querySelectorAll() { return [kind]; }};
function read() {
    const data = new URLSearchParams();
    boxes.filter(box => box.checked && !box.disabled).forEach(box => data.append('active', box.value));
    if (listeners.formdata) listeners.formdata({formData: data});
    return [slots.map(slot => slot.shown), data.getAll('active')];
}
"""

CHANGES = """
const initial = read();
boxes[0].checked = false;
boxes[0].change();
boxes[1].checked = true;
boxes[1].change();
console.log(JSON.stringify([initial, read()]));
"""


class DeckOrderTests(SimpleTestCase):
    def slots(self):
        page = PAGE.read_text(encoding='utf-8')
        start = page.index('<ol class="wakfu-deck-slots">')
        template = Template('{% load i18n l10n %}' + page[start:page.index('</ol>', start)])
        slots = [{'open': True, 'spell': {'id': ident}} for ident in (44, 11)]
        html = template.render(Context({'kind': {'slots': slots}}))
        return re.findall(r'data-spell-id="(\d+)"', html)

    def test_the_editor_receives_the_ids_in_saved_order(self):
        self.assertEqual(['44', '11'], self.slots())

    @skipUnless(shutil.which('node'), 'node is not installed')
    def test_the_form_sends_the_preview_order_on_load_and_after_a_change(self):
        script = '\n'.join(['const saved = %s;' % json.dumps(self.slots()), EDITOR,
                            SCRIPT.read_text(encoding='utf-8'), CHANGES])
        done = subprocess.run(['node', '-e', script], capture_output=True, text=True, timeout=10)
        self.assertEqual(0, done.returncode, done.stderr)
        initial, changed = json.loads(done.stdout)
        self.assertEqual([['44', '11'], ['44', '11']], initial)
        self.assertEqual([['44', '22'], ['44', '22']], changed)
