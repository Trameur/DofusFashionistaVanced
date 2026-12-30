# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Runs the script of a rendered smithmagic page with node on a small page, for tests."""

import json
import re
import subprocess

from chardata.inventory_script_for_tests import PAGE as INVENTORY_PAGE
from chardata.node_for_tests import NODE

RING = {'id': 7, 'name': 'Mist Ring', 'level': 100, 'type_name': 'Ring', 'is_weapon': False,
        'is_hunting': False, 'image_url': '/mist.webp', 'stats': [
            {'key': 'vit', 'name': 'Vitality', 'icon': '', 'value': 250, 'min': 201},
            {'key': 'str', 'name': 'Strength', 'icon': '', 'value': 40, 'min': 31}]}

PAGE = INVENTORY_PAGE[:INVENTORY_PAGE.index('var given = GIVEN')] + r"""
Object.defineProperties(El.prototype, {
    dataset: {get: function () {
        var attributes = this.attributes;
        function name(key) { return 'data-' + key.replace(/[A-Z]/g, function (letter) { return '-' + letter.toLowerCase(); }); }
        return new Proxy({}, {
            get: function (target, key) { return attributes[name(String(key))]; },
            set: function (target, key, value) { attributes[name(key)] = String(value); return true; }
        });
    }},
    options: {get: function () { return this.all().filter(function (node) { return node.tag === 'option'; }); }},
    value: {
        get: function () { return this.typed || (this.tag === 'select' && this.options.length ? this.options[0].value : ''); },
        set: function (value) { this.typed = String(value); }
    },
    selected: {set: function (on) {
        var node = this;
        while (node && node.tag !== 'select') node = node.parent;
        if (on && node) node.value = this.value; else this.wanted = on;
    }},
    text: {get: function () {
        return this.textContent + this.all().map(function (node) { return node.textContent; }).join(' ');
    }}
});
var append = El.prototype.appendChild;
El.prototype.appendChild = function (child) {
    append.call(this, child);
    if (this.tag === 'select') child.all().concat(child).forEach(function (node) {
        if (node.wanted) node.selected = true;
    });
    return child;
};
El.prototype.press = function (key) { if (this.onkeydown) this.onkeydown({key: key, preventDefault: function () {}}); };
var given = GIVEN, asked = [], posted = [], answers = [], late = [], windowEvents = {}, store = given.store;
var document = new El('document');
document.documentElement = {lang: given.lang};
document.body = document.appendChild(new El('body'));
document.activeElement = document.body;
document.createElement = function (tag) { return new El(tag); };
document.createTextNode = function (text) { var node = new El('text'); node.textContent = text; return node; };
given.nodes.forEach(function (node) {
    var made = document.body.appendChild(new El(node[0]));
    made.id = node[1];
    made.textContent = given.data[node[1]] || '';
});
document.getElementById = function (id) { return document.querySelector('#' + id); };
function $(id) { return document.getElementById(id); }
var window = {location: {href: '/'}, addEventListener: function (name, run) { windowEvents[name] = run; }};
var localStorage = {
    getItem: function (key) { return key in store ? store[key] : null; },
    setItem: function (key, value) { store[key] = value; },
    removeItem: function (key) { delete store[key]; }
};
function setTimeout(run) { late.push(run); return late.length; }
function clearTimeout() {}
function fetch(url, options) {
    asked.push(url);
    if (options && options.body) posted.push(options.body);
    var answer = answers.length ? answers.shift() : {status: 200, data: {items: []}};
    return Promise.resolve({ok: answer.status < 400, status: answer.status,
        json: function () { return Promise.resolve(answer.data); }});
}
async function settled() {
    late.splice(0).forEach(function (run) { run(); });
    for (var turn = 0; turn < 30; turn++) await null;
}
function saved() { return JSON.parse(Object.values(store)[0] || 'null'); }
function line(key) { return saved().rows.filter(function (row) { return row.key === key; })[0] || null; }
function pick(key, tier) { $('fm-sim-rune-select').value = key + '|' + tier; $('fm-sim-rune-select').fire('change'); }
function throwRune(key, tier, outcome) { pick(key, tier); $('fm-sim-record-' + outcome).click(); }
function type(field, value, event) { field.value = value; field.fire(event || 'input'); }
new Function('document', 'window', 'fetch', 'setTimeout', 'clearTimeout', 'localStorage', given.script)(
    document, window, fetch, setTimeout, clearTimeout, localStorage);
(async function () {BODY})().then(function (result) {
    console.log(JSON.stringify(result));
}, function (error) { console.error(error); process.exit(1); });
"""


def run_on_smithmagic(html, body, item=RING, rolls=None, store=None, lang='en', timeout=60):
    """The JSON result of body, the async test code run once the page has opened the item."""
    scripts = re.findall(r'<script([^>]*)>(.*?)</script>', html, re.S)
    data = {re.search(r'id="?([\w-]+)', attributes).group(1): text
            for attributes, text in scripts if 'application/json' in attributes and 'id=' in attributes}
    config = json.loads(data['fm-config'])
    config['preload'] = {'item': item, 'stats': rolls} if item else None
    data['fm-config'] = json.dumps(config)
    page = re.sub(r'<script.*?</script>', '', html[html.index('fm-page'):], flags=re.S)
    given = json.dumps({
        'script': next(text for _attributes, text in scripts if 'fm-config' in text),
        'nodes': re.findall(r'<(\w+)[^>]*?\sid="?([\w-]+)', page) + [['div', name] for name in data],
        'data': data, 'store': store or {}, 'lang': lang})
    done = subprocess.run([NODE, '-'], input=PAGE.replace('BODY', body).replace('GIVEN', given),
                          capture_output=True, text=True, encoding='utf-8', timeout=timeout)
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)
