# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Runs the script of a rendered inventory page with node on a small page, for tests."""

import json
import re
import subprocess

from chardata.node_for_tests import NODE

PAGE = r"""
function matches(node, part) {
    return part.match(/[.#]?[\w-]+|\[[^\]]+\]/g).every(function (bit) {
        if (bit[0] === '.') return node.className.split(' ').includes(bit.slice(1));
        if (bit[0] === '#') return node.id === bit.slice(1);
        if (bit[0] === '[') {
            var pair = bit.slice(1, -1).split('=');
            return String(pair[0] === 'value' ? node.value : node.attributes[pair[0]]) === pair[1].replace(/"/g, '');
        }
        return node.tag === bit;
    });
}
function El(tag, className) {
    this.tag = tag; this.className = className || ''; this.children = []; this.style = {}; this.events = {};
    this.attributes = {}; this.typed = ''; this.textContent = ''; this.id = '';
}
El.prototype = {
    get value() { return this.typed || (this.tag === 'select' && this.children.length ? this.children[0].value : ''); },
    set value(value) { this.typed = String(value); },
    get nextElementSibling() { return this.parent.children[this.parent.children.indexOf(this) + 1] || null; },
    get previousElementSibling() { return this.parent.children[this.parent.children.indexOf(this) - 1] || null; },
    get options() { return this.children; },
    set innerHTML(value) { this.children = []; this.typed = ''; },
    get firstElementChild() { return this.children[0] || null; },
    get classList() { return {add: function () {}, remove: function () {}, toggle: function () {}}; },
    appendChild: function (child) { child.parent = this; this.children.push(child); return child; },
    insertBefore: function (child, anchor) {
        child.parent = this; this.children.splice(this.children.indexOf(anchor), 0, child);
    },
    remove: function () {
        if (this.contains(document.activeElement)) document.activeElement = document.body;
        this.parent.children.splice(this.parent.children.indexOf(this), 1);
    },
    contains: function (node) { while (node && node !== this) node = node.parent; return !!node; },
    setAttribute: function (name, value) { this.attributes[name] = value; },
    getAttribute: function (name) { return name in this.attributes ? this.attributes[name] : null; },
    addEventListener: function (name, run) { (this.events[name] = this.events[name] || []).push(run); },
    fire: function (name) {
        var node = this;
        if (!node.disabled) (node.events[name] || []).forEach(function (run) { run.call(node, {target: node}); });
    },
    click: function () { this.fire('click'); if (this.onclick && !this.disabled) this.onclick(); },
    focus: function () { document.activeElement = this; },
    all: function () { return this.children.reduce(function (found, child) {
        return found.concat(child, child.all()); }, []); },
    querySelectorAll: function (selector) {
        var parts = selector.split(' '), last = parts.pop();
        return this.all().filter(function (node) {
            if (!matches(node, last)) return false;
            return parts.slice().reverse().every(function (part) {
                do { node = node.parent; } while (node && !matches(node, part));
                return !!node;
            });
        });
    },
    querySelector: function (selector) { return this.querySelectorAll(selector)[0] || null; }
};
var given = GIVEN, sent = [], reloads = 0, answers = [], late = [];
var document = new El('document');
document.body = document.appendChild(new El('body'));
document.activeElement = document.body;
document.createElement = function (tag) { return new El(tag); };
document.getElementById = function (id) {
    var found = document.querySelector('#' + id);
    if (!found) {
        found = document.body.appendChild(new El(/-(select|stat|lang)$/.test(id) ? 'select' : 'div'));
        found.id = id;
        found.textContent = given.data[id] || '';
    }
    return found;
};
function put(parent, tag, className) { return parent.appendChild(new El(tag, className)); }
put(put(document.body, 'form'), 'input').attributes.name = 'csrfmiddlewaretoken';
document.body.children[0].id = 'inv-csrf';
put(put(document.body, 'a', 'inv-folder-selected'), 'span', 'inv-folder-count').textContent = given.cards.length;
given.shown.forEach(function (id) {
    var shown = put(document.body, 'span');
    shown.id = id;
    shown.textContent = given.cards.length;
    shown.hidden = id === 'inv-empty';
});
var grid = put(document.body, 'div', 'inv-grid');
given.cards.forEach(function (id) {
    var card = put(grid, 'div', 'inv-card');
    card.id = 'inv-item-' + id;
    var body = put(card, 'div', 'inv-card-body');
    put(body, 'div', 'inv-card-name').textContent = 'Piece ' + id;
    put(body, 'div', 'inv-card-stats');
    var actions = put(body, 'div', 'inv-card-actions');
    put(actions, 'button', 'inv-edit').attributes['data-inv-id'] = String(id);
    put(actions, 'button', 'inv-remove').attributes['data-inv-id'] = String(id);
});
function piece(id) {
    var card = document.getElementById('inv-item-' + id);
    return {card: card, edit: card.querySelector('.inv-edit'), remove: card.querySelector('.inv-remove'),
        fields: function () { return card.querySelectorAll('.inv-editor-row input'); },
        save: function () { return card.querySelector('.inv-editor').querySelector('.button-generic'); },
        cancel: function () { return card.querySelector('.inv-editor').querySelector('.button-thin'); }};
}
var window = {location: {href: '/', reload: function () { reloads += 1; }}, addEventListener: function () {}};
function setTimeout(run) { late.push(run); }
function clearTimeout() {}
function fetch(url, options) {
    if (options.body) sent.push([url, Object.fromEntries(options.body)]); else sent.push([url]);
    var answer = answers.length ? answers.shift() : {ok: true};
    return Promise.resolve({ok: true, status: 200, text: function () { return Promise.resolve(JSON.stringify(answer)); },
        json: function () { return Promise.resolve(answer); }});
}
async function settled() {
    for (var turn = 0; turn < 30; turn++) await null;
    late.splice(0).forEach(function (run) { run(); });
}
document.getElementById('inv-ocr-lang').value = given.lang;
new Function('document', 'window', 'fetch', 'setTimeout', 'clearTimeout', given.script)(
    document, window, fetch, setTimeout, clearTimeout);
(async function () {BODY})().then(function (result) {
    console.log(JSON.stringify(result));
}, function (error) { console.error(error); process.exit(1); });
"""


def run_on_page(html, body, cards=(), lang='en'):
    """The JSON result of body, the async test code run after the page's own script."""
    scripts = re.findall(r'<script([^>]*)>(.*?)</script>', html, re.S)
    data = {re.search(r'id="?([\w-]+)', attributes).group(1): text
            for attributes, text in scripts if 'application/json' in attributes and 'id=' in attributes}
    given = json.dumps({
        'script': next(text for _attributes, text in scripts if 'var updateUrl' in text),
        'data': data, 'cards': list(cards), 'lang': lang,
        'shown': [name for name in ('inv-items-count', 'inv-empty') if 'id="%s"' % name in html]})
    done = subprocess.run([NODE, '-'], input=PAGE.replace('BODY', body).replace('GIVEN', given),
                          capture_output=True, text=True, encoding='utf-8', timeout=60)
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)
