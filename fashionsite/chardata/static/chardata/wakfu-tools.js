// Votes, comments, tags and workshop of the Wakfu pages: every form marked data-wt-* is sent
// in place and the server answers in JSON.
(function () {
    'use strict';

    function status(form, text) {
        var line = form.querySelector('[data-wt-status]');
        if (line) {
            line.textContent = text;
        } else if (text) {
            window.alert(text);
        }
    }

    function send(form, extra, done) {
        var body = new FormData(form);
        Object.keys(extra).forEach(function (key) { body.set(key, extra[key]); });
        var buttons = form.querySelectorAll('button');
        buttons.forEach(function (one) { one.disabled = true; });
        fetch(form.action, {
            method: 'POST', body: body, credentials: 'same-origin',
            headers: {'X-Requested-With': 'XMLHttpRequest'}
        }).then(function (response) {
            return response.json();
        }).then(function (answer) {
            if (!answer.success) {
                throw new Error(answer.error || '');
            }
            done(answer);
        }).catch(function (error) {
            var broken = error instanceof SyntaxError || error instanceof TypeError;
            status(form, broken || !error.message ? gettextOr('Error') : error.message);
        }).then(function () {
            buttons.forEach(function (one) { one.disabled = false; });
        });
    }

    function gettextOr(text) {
        return typeof window.gettext === 'function' ? window.gettext(text) : text;
    }

    function vote(form) {
        var button = form.querySelector('button');
        var voted = button.classList.contains('button-voted');
        var kind = form.getAttribute('data-wt-vote');
        send(form, {vote_type: kind, action: voted ? 'remove' : 'add'}, function (answer) {
            button.classList.toggle('button-voted', !voted);
            button.setAttribute('aria-pressed', String(!voted));
            form.querySelector('[data-wt-count]').textContent =
                (window.groupedFigure || String)(answer[kind + '_count']);
        });
    }

    function draftKey() {
        return 'wakfu_comment_draft:' + window.location.pathname;
    }

    // Another form of the page reloads it: the comment being written comes back
    function reloadKeeping(form) {
        var box = document.querySelector('.comment-textarea');
        if (box && !form.contains(box) && box.value.trim()) {
            try { window.sessionStorage.setItem(draftKey(), box.value); } catch (e) { /* no storage */ }
        }
        window.location.reload();
    }

    function bringBackDraft() {
        try {
            var box = document.querySelector('.comment-textarea');
            var draft = window.sessionStorage.getItem(draftKey());
            window.sessionStorage.removeItem(draftKey());
            if (box && draft && !box.value) {
                box.value = draft;
            }
        } catch (e) { /* no storage */ }
    }
    bringBackDraft();

    function post(form) {
        var question = form.getAttribute('data-wt-confirm');
        if (question && !window.confirm(question)) {
            return;
        }
        status(form, '');
        send(form, {}, function (answer) {
            var text = form.getAttribute('data-wt-text');
            var hidden = form.getAttribute('data-wt-hide');
            if (text) {
                status(form, text.replace('{added}', answer.added)
                    + (answer.message ? ' ' + answer.message : ''));
            } else if (hidden && !answer.auto_hidden) {
                form.closest(hidden).hidden = true;
            } else {
                reloadKeeping(form);
            }
        });
    }

    document.addEventListener('submit', function (event) {
        var form = event.target;
        if (form.hasAttribute('data-wt-vote')) {
            event.preventDefault();
            vote(form);
        } else if (form.hasAttribute('data-wt-post')) {
            event.preventDefault();
            post(form);
        }
    });

    function openAll() {
        var button = document.getElementById('wakfu-open-all');
        var cards = document.querySelectorAll('.wakfu-gear-more');
        if (!button || !cards.length) {
            return;
        }
        var texts = [button.textContent, button.getAttribute('data-other')];
        function anyClosed() {
            return Array.prototype.some.call(cards, function (one) { return !one.open; });
        }
        function refresh() {
            button.textContent = texts[anyClosed() ? 0 : 1];
        }
        button.addEventListener('click', function () {
            var opening = anyClosed();
            cards.forEach(function (one) { one.open = opening; });
            refresh();
        });
        cards.forEach(function (one) { one.addEventListener('toggle', refresh); });
        button.hidden = false;
    }
    openAll();

    function fillIngredients(box, answer) {
        var list = box.querySelector('ul');
        var known = answer.recipes_available && answer.ingredients.length;
        box.querySelector('[data-wt-status]').textContent =
            known ? answer.ingredients_meta : box.getAttribute('data-wt-none');
        (known ? answer.ingredients : []).forEach(function (one) {
            var row = document.createElement('li');
            var name = document.createElement(one.local_item_url ? 'a' : 'span');
            name.textContent = one.name;
            if (one.local_item_url) {
                name.href = one.local_item_url;
            }
            row.appendChild(document.createTextNode((window.groupedFigure || String)(one.quantity) + ' x '));
            row.appendChild(name);
            list.appendChild(row);
        });
    }

    document.querySelectorAll('[data-wt-ingredients]').forEach(function (box) {
        box.addEventListener('toggle', function () {
            if (!box.open || box.getAttribute('data-wt-asked')) {
                return;
            }
            box.setAttribute('data-wt-asked', '1');
            fetch(box.getAttribute('data-wt-ingredients'), {credentials: 'same-origin'})
                .then(function (response) { return response.json(); })
                .then(function (answer) { fillIngredients(box, answer); })
                .catch(function () {
                    box.removeAttribute('data-wt-asked');
                    box.querySelector('[data-wt-status]').textContent =
                        box.getAttribute('data-wt-none');
                });
        });
    });

    function fillCode(part, answer) {
        var list = part.querySelector('ul');
        part.querySelector('input').value = answer.code;
        part.querySelector('.wakfu-code-row').hidden = !answer.code;
        var lost = part.querySelector('[data-wt-lost]');
        if (lost) {
            lost.hidden = !answer.code;
        }
        answer.notes.forEach(function (one) {
            var row = document.createElement('li');
            row.textContent = one;
            list.appendChild(row);
        });
        part.hidden = false;
    }

    function copy(button) {
        var input = button.parentNode.querySelector('input');
        var text = button.copyLabel || button.textContent;
        button.copyLabel = text;
        button.textContent = text;
        function done() {
            button.textContent = button.getAttribute('data-wt-copy');
            window.setTimeout(function () { button.textContent = text; }, 2000);
        }
        function fallback() {
            input.focus();
            input.select();
            try {
                if (document.execCommand('copy')) done();
            } catch (e) {}
        }
        if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(input.value).then(done, fallback);
        } else {
            fallback();
        }
    }

    document.querySelectorAll('[data-wt-codes]').forEach(function (box) {
        var line = box.querySelector('[data-wt-status]');
        box.addEventListener('toggle', function () {
            if (!box.open || box.getAttribute('data-wt-asked')) {
                return;
            }
            box.setAttribute('data-wt-asked', '1');
            fetch(box.getAttribute('data-wt-codes'), {credentials: 'same-origin'})
                .then(function (response) { return response.json(); })
                .then(function (answer) {
                    box.querySelectorAll('[data-wt-code]').forEach(function (part) {
                        fillCode(part, answer[part.getAttribute('data-wt-code')]);
                    });
                    line.hidden = true;
                })
                .catch(function () {
                    box.removeAttribute('data-wt-asked');
                    line.textContent = gettextOr('Error');
                });
        });
        box.querySelectorAll('[data-wt-copy]').forEach(function (button) {
            button.addEventListener('click', function () { copy(button); });
        });
    });
})();
