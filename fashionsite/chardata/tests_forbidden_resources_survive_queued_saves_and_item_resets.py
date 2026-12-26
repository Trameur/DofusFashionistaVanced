from pathlib import Path

from django.test import SimpleTestCase

from chardata.tests_the_build_details_page_edits_the_forbidden_items import CONTROLLER
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class ResourceEditsTests(SimpleTestCase):
    def test_a_second_save_reverses_the_first_addition_before_its_answer(self):
        engine = (Path(__file__).parent / 'static/chardata/stateengine.js').read_text(encoding='utf-8')
        result = run_script(self, CONTROLLER + engine[:engine.index('function registerChangeableStateEngine')] + """
stored.resources = [];
section.restore(stored, false);
var requests = [], oak = {key: '2:resource', name: 'Oak'};
var $ = () => ({val() {}, prop() {}});
$.post = function(request) {
    requests.push(request);
    return {fail() { return this; }, always(fn) { request.next = fn; }};
};
function save() {
    saveStateEngine('/save', function() {
        section.sending();
        return log.markers;
    }, saved => section.restore(saved, true));
}
function answer(request) {
    if (request.data.resourceAdd.length) stored.resources.push(oak);
    if (request.data.resourceRemove.length) stored.resources = [];
    request.success(stored);
    request.next();
}
section.forbidResource(oak);
save();
section.unforbidResource(oak.key);
save();
answer(requests[0]);
answer(requests[1]);
return [requests[0].data.resourceAdd, requests[1].data.resourceRemove, log.resources, log.badge];
""")
        self.assertEqual([['2:resource'], ['2:resource'], [], 0], result)

    def test_a_reinstated_ban_is_sent_even_if_a_third_save_queues(self):
        result = run_script(self, CONTROLLER + """
section.unforbidResource('1:resource');
section.sending();
section.forbidResource(stored.resources[0]);
section.sending();
section.sending();
var add = log.markers.resourceAdd;
stored.resources.push({key: '3:resource', name: 'Pine'});
section.restore(stored, true);
return [add, log.resources, log.badge];
""")
        self.assertEqual([['1:resource'], ['1:resource', '3:resource'], 0], result)

    def test_resetting_equipment_preserves_unsaved_resource_edits_and_another_pages_ban(self):
        result = run_script(self, CONTROLLER + """
section.unforbidResource('1:resource');
section.forbidResource({key: '2:resource', name: 'Oak'});
section.forbid({id: 22, name: 'Amulet', type: 'Amulet'});
var reset = section.resetting();
section.forbid({id: 44, name: 'Boots', type: 'Boots'});
stored.items = [];
stored.resources.push({key: '3:resource', name: 'Pine'});
section.restore(stored, false, reset);
section.sending();
var after = [log.items, log.resources, log.markers.resourceAdd, log.markers.resourceRemove];
section.restore(stored, false);
return [after, log.resources, log.badge];
""")
        self.assertEqual([[[44], ['3:resource', '2:resource'], ['2:resource'], ['1:resource']],
                          ['1:resource', '3:resource'], 0], result)
