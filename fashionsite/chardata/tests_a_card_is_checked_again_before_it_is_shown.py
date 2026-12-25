# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A browser checks the share again, even when it knows the card's exact address."""
import json
import shutil
import subprocess
import unittest
from unittest import mock

from django.test import SimpleTestCase

from chardata import build_card, build_card_view
from chardata.tests_a_wakfu_card_is_drawn_only_for_a_shared_build import WakfuCardCase

WORKER = r"""
const script = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const handlers = {}, removed = [], kept = new Map(), asked = [];
const self = {location: {origin: 'https://site.test'}, clients: {claim() {}},
              addEventListener(name, callback) { handlers[name] = callback; }};
const caches = {
    keys: async () => ['fashionista-v3'],
    delete: async key => removed.push(key),
    match: async req => kept.get(req.url),
    open: async () => ({put: (req, resp) => kept.set(req.url, resp)})
};
let status = 200;
async function fetch(req) {
    asked.push(req.url);
    return {status, ok: status === 200, clone() { return this; }};
}
new Function('self', 'caches', 'fetch', script)(self, caches, fetch);
(async () => {
    let pending;
    handlers.activate({waitUntil(p) { pending = p; }});
    await pending;
    const replies = [];
    for (const prefix of ['', '/fr/touch', '/wakfu']) {
        const url = self.location.origin + prefix + '/s/Braise/AbCd/card-large-en.png?v=123';
        for (status of [200, 404]) {
            const request = {method: 'GET', url};
            let reply;
            handlers.fetch({request, respondWith(p) { reply = p; }});
            replies.push((await (reply || fetch(request))).status);
        }
    }
    console.log(JSON.stringify({removed, kept: [...kept.keys()], replies, calls: asked.length}));
})();
"""


class TheWorkerLeavesCardsToTheServerTests(SimpleTestCase):
    @unittest.skipUnless(shutil.which('node'), 'node runs the worker')
    def test_the_old_cache_goes_and_no_card_is_stored_in_the_new_one(self):
        script = self.client.get('/sw.js').content.decode()
        done = subprocess.run(['node', '-e', WORKER], input=json.dumps(script), capture_output=True,
                              encoding='utf-8', check=True, timeout=60)
        self.assertEqual({'removed': ['fashionista-v3'], 'kept': [],
                          'replies': [200, 404] * 3, 'calls': 6}, json.loads(done.stdout))


class ACardIsCheckedAgainBeforeItIsShownTests(WakfuCardCase):
    def test_the_drawing_is_reused_only_while_the_build_is_public(self):
        self.client.logout()
        path = build_card_view.card_urls(self.char, *build_card_view.card_facts_for(self.char))['large']
        with mock.patch.object(build_card, 'render_bounded', wraps=build_card.render_bounded) as draw:
            for _ in range(2):
                response = self.client.get(path)
                self.assertEqual(200, response.status_code)
                self.assertEqual('image/png', response['Content-Type'])
                self.assertIn('no-cache', response['Cache-Control'])
                response.close()
            self.char.link_shared = False
            self.char.save()
            self.assertEqual(404, self.client.get(path).status_code)
            draw.assert_called_once()
