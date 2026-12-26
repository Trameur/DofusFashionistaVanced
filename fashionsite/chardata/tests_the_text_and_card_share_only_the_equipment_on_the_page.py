import json
import pickle
import re
from html.parser import HTMLParser

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from chardata.models import Char
from chardata.solution_history import record_solution_generation
from chardata.solution_view import generate_link
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script
from chardata.url_language import SITE_URL
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import get_current_game_version, get_structure, set_current_game_version


class Controls(HTMLParser):
    def __init__(self, response):
        super().__init__()
        self.ids = set()
        self.feed(response.content.decode())

    def handle_starttag(self, tag, attrs):
        self.ids.add(dict(attrs).get('id'))


class SharingTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(set_current_game_version, get_current_game_version())
        set_current_game_version('dofus3')
        owner = User.objects.create_user('NacreBrune')
        self.client.force_login(owner)
        structure = get_structure()
        hats = [item for item in structure.types[200]['Hat'] if not item.removed and item.ankama_id]
        old, current = hats[0], hats[-1]
        self.old = structure.get_item_name_in_language(old, 'en')
        self.current = structure.get_item_name_in_language(current, 'en')

        def wearing(hat):
            return pickle.dumps(ModelResultMinimal({'hat': hat.id}, {
                'options': {}, 'origin': 'generated', 'char_level': 200,
                'base_stats_by_attr': {}, 'locked_equips': {}}, {}))

        self.char = Char.objects.create(
            name='Nacre', char_name='Nacre', char_class='Iop', level=200, owner=owner,
            game_version='dofus3', link_shared=True, minimal_solution=wearing(old))
        generation = record_solution_generation(self.char, self.char.minimal_solution)
        self.snapshot = '/solutiongeneration/%d/%d/' % (self.char.pk, generation.pk)
        self.live = '/solution/%d/' % self.char.pk
        self.char.minimal_solution = wearing(current)
        self.char.save()
        self.link = generate_link(None, self.char)

    def test_a_snapshot_keeps_its_own_text_without_the_live_card_or_url(self):
        for shared in (True, False):
            Char.objects.filter(pk=self.char.pk).update(link_shared=shared)
            page = self.client.get(self.snapshot, HTTP_ACCEPT_LANGUAGE='en')
            self.assertEqual(200, page.status_code)
            ids = Controls(page).ids
            self.assertIn('copy_text_btn', ids)
            self.assertNotIn('build_card_toggle', ids)
            self.assertNotIn('build_card_panel', ids)
            self.assertIn(self.old, page.context['share_text'])
            self.assertNotIn(SITE_URL, page.context['share_text'])
            self.assertFalse(page.context['canonical_path'])
            self.assertFalse(page.context['build_jsonld'])

    def test_the_current_shared_equipment_still_has_a_card_and_a_link(self):
        page = self.client.get(self.live, HTTP_ACCEPT_LANGUAGE='en')
        self.assertIn('build_card_toggle', Controls(page).ids)
        self.assertIn(self.current, page.context['share_text'])
        self.assertTrue(page.context['share_text'].endswith(self.link))

    def test_only_successful_visibility_changes_replace_the_last_line(self):
        Char.objects.filter(pk=self.char.pk).update(link_shared=False)
        page = self.client.get(self.live, HTTP_ACCEPT_LANGUAGE='en')
        private = page.context['share_text']
        self.assertTrue(private.endswith(SITE_URL))
        public = private[:-len(SITE_URL)] + self.link
        functions = re.search(r'function\s+initLinkSharing\b.*?(?=function\s+keepPrivate\b)',
                              page.content.decode(), re.S).group()
        result = run_script(self, functions + """
var text = {value: %s}, publicUrl = %s, apiBase = '', sharing, link, publishesLater = false;
var document = {getElementById: id => id === 'build_share_text' ? text : null};
var $ = () => ({html() {}, show() {}, hide() {}, val() {}, select() {}, prop() {}, focus() {}});
function sayLinkSharingState() {}
function sayNotSaved() {}
var success, failure, finish;
$.post = function(path, data, done) {
    success = done;
    return {fail(fn) { failure = fn; return this; }, always(fn) { finish = fn; }};
};
sharing = false;
updateLinkSharing(true);
var waiting = text.value;
success(publicUrl); finish();
var shared = text.value;
updateLinkSharing(false);
failure(); finish();
var refused = text.value;
updateLinkSharing(false);
success('hid'); finish();
return [waiting, shared, refused, text.value];
""" % (json.dumps(private), json.dumps(self.link)))
        self.assertEqual([private, public, public, private], result)
