# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The service worker stores only good answers, and asks again for a picture it once stored as an error."""

import json
import shutil
import subprocess
import unittest

from django.test import RequestFactory, SimpleTestCase

from fashionsite.urls import service_worker_view

HARNESS = r"""
const script = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const stored = {}, handlers = {};
let asked = 0, status = 200;
const answer = (code, body) => ({ok: code < 300, status: code, body, clone() { return this; }});
const open = {put(req, resp) { stored[req.url] = resp; }, add() {}};
const caches = {open: () => Promise.resolve(open), match: req => Promise.resolve(stored[req.url])};
const self = {location: {origin: 'https://site.test'}, skipWaiting() {}, clients: {claim() {}},
              addEventListener(name, handler) { handlers[name] = handler; }};
const fetch = () => { asked += 1; return Promise.resolve(answer(status, 'network')); };
new Function('self', 'caches', 'fetch', script)(self, caches, fetch);
async function get(path, code) {
    let given;
    status = code;
    handlers.fetch({request: {method: 'GET', url: 'https://site.test' + path}, respondWith(p) { given = p; }});
    const resp = await given;
    await new Promise(done => setTimeout(done, 0));
    return [resp.status, asked, path in Object.fromEntries(
        Object.keys(stored).map(url => [new URL(url).pathname, 1]))];
}
(async () => {
    const out = {};
    out.image_missing = await get('/a.png', 404);
    out.image_back = await get('/a.png', 200);
    out.image_again = await get('/a.png', 500);
    stored['https://site.test/old.png'] = answer(404, 'stored');
    out.old_error = await get('/old.png', 200);
    await get('/s.css', 200);
    await get('/s.css', 502);
    out.style_kept = stored['https://site.test/s.css'].status;
    console.log(JSON.stringify(out));
})();
"""


@unittest.skipUnless(shutil.which('node'), 'node runs the worker')
class TheServiceWorkerNeverKeepsAnErrorAnswerTests(SimpleTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        script = service_worker_view(RequestFactory().get('/sw.js')).content.decode('utf-8')
        done = subprocess.run(['node', '-e', HARNESS], input=json.dumps(script), capture_output=True,
                              encoding='utf-8', check=True, timeout=60)
        cls.seen = json.loads(done.stdout)

    def test_a_missing_picture_is_not_stored(self):
        self.assertEqual([404, 1, False], self.seen['image_missing'])

    def test_a_picture_that_came_back_is_shown_then_read_from_the_store(self):
        self.assertEqual([200, 2, True], self.seen['image_back'])
        self.assertEqual([200, 2, True], self.seen['image_again'])

    def test_an_error_stored_by_an_older_worker_is_asked_again(self):
        self.assertEqual([200, 3, True], self.seen['old_error'])

    def test_an_error_never_replaces_the_stored_style_sheet(self):
        self.assertEqual(200, self.seen['style_kept'])

    def test_no_shared_cache_serves_an_old_worker(self):
        answer = self.client.get('/sw.js')
        self.assertEqual('no-cache', answer.headers.get('Cache-Control'))
