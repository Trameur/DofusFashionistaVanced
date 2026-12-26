# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import json
import re
from urllib.parse import urlsplit

from django.test import Client, TestCase

from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import A_READER
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script
from chardata import tests_the_text_and_card_share_only_the_equipment_on_the_page as sharing
from chardata.url_language import SITE_URL


class ConfirmedSharingTests(TestCase):
    setUp = sharing.SharingTests.setUp

    def test_a_delayed_publish_finishes_before_the_next_hide(self):
        self.char.link_shared = False
        self.char.save(update_fields=['link_shared'])
        page = self.client.get(self.live, HTTP_ACCEPT_LANGUAGE='en')
        code = re.search(r'function\s+sayLinkSharingState\b.*?(?=var\s+changePiece\b)',
                         page.content.decode(), re.S).group()
        steps = run_script(self, code + """
            var text = {value: 'Gear\\n' + %s}, publicUrl = %s;
            var document = {getElementById: () => text}, apiBase = '', sharing = false, link = null;
            var publishesLater = false, MSG_SHARED = 'public', MSG_PRIVATE = 'private', MSG_PENDING = 'later';
            var paths = [], replies = [], disabled, status;
            function sayNotSaved() { throw Error('unexpected error'); }
            var $ = selector => ({
                prop(name, value) { disabled = value; }, text(value) { status = value; },
                css() {}, html() {}, val() {}, show() {}, hide() {}, select() {}, focus() {}
            });
            $.post = function(path, fields, done) {
                paths.push(path);
                return {fail() { return this; }, always(end) { replies.push(data => { done(data); end(); }); }};
            };
            function state() { return [paths.slice(), disabled, status, text.value]; }
            initLinkSharing();
            toggleLinkSharing();
            toggleLinkSharing();
            var steps = [state()];
            replies.shift()(publicUrl);
            steps.push(state());
            replies.shift()('hid');
            return steps.concat([state()]);
        """ % (json.dumps(SITE_URL), json.dumps(self.link)))
        publish = '/getsharinglink/%d/' % self.char.pk
        hide = '/hidesharinglink/%d/' % self.char.pk
        self.assertEqual([[[publish], True, 'private', 'Gear\n' + SITE_URL],
                          [[publish, hide], True, 'public', 'Gear\n' + self.link],
                          [[publish, hide], False, 'private', 'Gear\n' + SITE_URL]], steps)
        visitor = Client()
        for path, visible in zip(steps[-1][0], (True, False), strict=True):
            self.assertEqual(200, self.client.post(path).status_code)
            self.char.refresh_from_db()
            self.assertEqual(visible, self.char.link_shared)
            response = visitor.get(urlsplit(self.link).path, HTTP_USER_AGENT=A_READER)
            self.assertIn(response.status_code, (200,) if visible else (403, 404))
