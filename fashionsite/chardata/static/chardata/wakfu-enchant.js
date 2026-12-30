(function () {
    'use strict';

    var root = document.querySelector('[data-wakfu-enchant]');
    if (!root) {
        return;
    }
    var data = JSON.parse(root.querySelector('.we-data').textContent);
    var csrf = root.querySelector('input[name=csrfmiddlewaretoken]').value;
    var texts = data.texts;
    var choices = tidy(data.choices);
    var savedText = JSON.stringify(choices);
    var reading = data.reading;
    var runesById = {};
    var sequence = 0;
    var timer = null;
    var said = '';
    data.runes.forEach(function (rune) {
        runesById[rune.id] = rune;
    });

    function all(selector, inside) {
        return Array.prototype.slice.call((inside || root).querySelectorAll(selector));
    }

    function one(selector, inside) {
        return (inside || root).querySelector(selector);
    }

    function element(tag, text, className) {
        var made = document.createElement(tag);
        if (text !== undefined) {
            made.textContent = text;
        }
        if (className) {
            made.className = className;
        }
        return made;
    }

    function fill(text, values) {
        return text.replace(/%\((\w+)\)s/g, function (whole, name) {
            return values[name];
        });
    }

    function inGameLanguage(node) {
        if (data.lang) {
            node.lang = data.lang;
        }
        return node;
    }

    function addOption(select, value, text, chosen, fromGame) {
        var option = element('option', text);
        option.value = value;
        if (fromGame) {
            inGameLanguage(option);
        }
        option.selected = chosen;
        select.appendChild(option);
    }

    function dirty() {
        return JSON.stringify(choices) !== savedText;
    }

    function sorted(map) {
        var out = {};
        Object.keys(map).sort().forEach(function (key) {
            out[key] = map[key];
        });
        return out;
    }

    function tidy(held) {
        return {runes: sorted(held.runes), sublimations: sorted(held.sublimations),
            specials: sorted(held.specials), aptitudes: held.aptitudes};
    }

    function socketsOf(position) {
        var card = one('.we-item[data-position="' + position + '"]');
        var held = (choices.runes[position] || []).map(function (socket) {
            return socket.slice();
        });
        while (held.length < all('.we-socket', card).length) {
            held.push([null, null, null]);
        }
        return held;
    }

    function drawSocket(card, position, index, socket) {
        var row = one('.we-socket[data-index="' + index + '"]', card);
        var colour = one('.we-colour', row);
        var runeSelect = one('.we-rune', row);
        var tierSelect = one('.we-tier', row);
        row.setAttribute('data-colour', socket[0] || 0);
        colour.textContent = '';
        texts.colours.forEach(function (name, code) {
            addOption(colour, code || '', name, (socket[0] || 0) === code);
        });
        runeSelect.textContent = '';
        addOption(runeSelect, '', texts.empty, socket[1] === null);
        data.runes.forEach(function (rune) {
            if (!socket[0] || socket[0] === data.white || socket[0] === rune.colour ||
                    rune.id === socket[1]) {
                addOption(runeSelect, rune.id,
                    (rune.doubles.indexOf(position) >= 0 ? 'x2 ' : '') + rune.name,
                    rune.id === socket[1], true);
            }
        });
        tierSelect.textContent = '';
        var rune = runesById[socket[1]];
        tierSelect.disabled = !rune;
        if (!rune) {
            return;
        }
        var values = rune.doubles.indexOf(position) >= 0 ? rune.doubled : rune.values;
        for (var tier = 1; tier <= Math.max(rune.allowed[position], socket[2]); tier++) {
            addOption(tierSelect, tier,
                fill(texts.level, {level: tier, value: values[tier - 1]}), tier === socket[2]);
        }
    }

    function drawSublimation(card, position) {
        var select = one('.we-sublimation', card);
        if (!select) {
            return;
        }
        var chosen = choices.sublimations[position];
        var fitting = reading.fitting[position] || [];
        var groups = [[texts.fits, true], [texts.other, false]];
        select.textContent = '';
        addOption(select, '', texts.none, chosen === undefined);
        groups.forEach(function (group) {
            var holder = document.createElement('optgroup');
            holder.label = group[0];
            data.sublimations.forEach(function (row) {
                if ((fitting.indexOf(row[2]) >= 0) === group[1]) {
                    addOption(holder, row[0], row[1] + ' (' + row[2].split('-').map(function (code) {
                        return texts.colours[code].toLowerCase();
                    }).join(', ') + ')', row[0] === chosen, true);
                }
            });
            if (holder.children.length) {
                select.appendChild(holder);
            }
        });
    }

    function drawSpecial(card, position) {
        var select = one('.we-special', card);
        if (!select) {
            return;
        }
        var chosen = choices.specials[position];
        select.textContent = '';
        addOption(select, '', texts.none, chosen === undefined);
        data.specials.forEach(function (row) {
            if (row[2] === select.getAttribute('data-kind')) {
                addOption(select, row[0], row[1], row[0] === chosen, true);
            }
        });
    }

    function drawCard(card) {
        var position = card.getAttribute('data-position');
        socketsOf(position).forEach(function (socket, index) {
            if (index < all('.we-socket', card).length) {
                drawSocket(card, position, index, socket);
            }
        });
        drawSublimation(card, position);
        drawSpecial(card, position);
    }

    function drawAptitudes() {
        all('.we-category').forEach(function (box) {
            var spent = 0;
            all('.we-ability', box).forEach(function (row) {
                var points = choices.aptitudes[row.getAttribute('data-ability')] || 0;
                var input = one('.we-points', row);
                spent += points;
                if (input.type === 'checkbox') {
                    input.checked = points > 0;
                } else {
                    input.value = points;
                }
            });
            one('.we-spent-now', box).textContent = spent;
            box.classList.toggle('we-over', spent > Number(box.getAttribute('data-budget')));
        });
    }

    var written = new Intl.NumberFormat(document.documentElement.lang || 'en',
        {useGrouping: 'always', maximumFractionDigits: 2});

    function figure(value) {
        var shown = written.format(value);
        return document.documentElement.lang === 'es' ? shown.replace(/\./g, '\u00a0') : shown;
    }

    function drawReading() {
        var body = one('.we-rows');
        var summary = one('.we-changes');
        body.textContent = '';
        summary.textContent = '';
        reading.rows.forEach(function (row) {
            var change = Math.round((row.now - row.before) * 100) / 100;
            var line = element('tr');
            var name = element('th', row.label);
            name.scope = 'row';
            if (row.game) {
                inGameLanguage(name);
            }
            line.appendChild(name);
            line.appendChild(element('td', figure(row.before)));
            line.appendChild(element('td', figure(row.now)));
            var shown = change ? (change > 0 ? '+' : '') + figure(change) : '';
            line.appendChild(element('td', shown,
                change > 0 ? 'we-up' : change < 0 ? 'we-down' : ''));
            body.appendChild(line);
            if (change) {
                summary.appendChild(element('span', row.label + ' ' +
                    shown + ' ', change > 0 ? 'we-up' : 'we-down'));
            }
        });
        var list = one('.we-problems');
        list.textContent = '';
        all('.we-broken').forEach(function (held) {
            held.classList.remove('we-broken');
        });
        reading.problems.forEach(function (problem) {
            list.appendChild(element('li', problem.text));
            var card = problem.position &&
                one('.we-item[data-position="' + problem.position + '"]');
            if (!card) {
                return;
            }
            var place = problem.index === null ? card :
                one('.we-socket[data-index="' + problem.index + '"]', card);
            (place || card).classList.add('we-broken');
        });
        all('.we-item').forEach(function (card) {
            all('.we-note', card).forEach(function (holder) {
                var note = reading.notes[holder.getAttribute('data-note') + '-' +
                    card.getAttribute('data-position')];
                holder.textContent = '';
                if (!note) {
                    return;
                }
                note.lines.forEach(function (text) {
                    holder.appendChild(inGameLanguage(element('div', text)));
                });
                if (note.note) {
                    holder.appendChild(element('div', note.note, 'we-warning'));
                }
            });
        });
    }

    function drawState(text) {
        var changed = dirty();
        one('.we-save').disabled = !changed;
        one('.we-reset').disabled = !changed && !data.edited;
        one('.we-status').textContent = text || (changed ? texts.unsaved : texts.same);
    }

    function draw() {
        all('.we-item').forEach(drawCard);
        drawAptitudes();
        drawReading();
    }

    var writes = Promise.resolve();

    function post(url, body) {
        var sent = JSON.stringify(body);
        var response = writes.then(function () {
            var payload = JSON.parse(sent);
            payload.result = data.result;
            return send(url, payload);
        });
        if (url !== data.urls.preview) {
            writes = response.then(function (answer) {
                if (answer.status === 200) {
                    data.result = answer.result;
                }
            }, function () {});
        }
        return response;
    }

    function send(url, body) {
        return fetch(url, {
            method: 'POST',
            credentials: 'same-origin',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': window.freshToken && window.freshToken() || csrf,
                'X-Requested-With': 'XMLHttpRequest'
            },
            body: JSON.stringify(body)
        }).then(function (response) {
            return response.json().catch(function () {
                return {};
            }).then(function (answer) {
                answer.status = response.status;
                return answer;
            });
        });
    }

    function body() {
        return {result: data.result, runes: choices.runes, sublimations: choices.sublimations,
            specials: choices.specials, aptitudes: choices.aptitudes};
    }

    function errorText(answer) {
        return answer.status === 409 ? texts.stale :
            answer.reading ? texts.refused : texts.failed;
    }

    function show(answer) {
        reading = answer.reading;
        all('.we-item').forEach(function (card) {
            drawSublimation(card, card.getAttribute('data-position'));
        });
        drawReading();
    }

    function preview() {
        var mine = ++sequence;
        post(data.urls.preview, body()).then(function (answer) {
            if (mine !== sequence) {
                return;
            }
            if (answer.reading) {
                show(answer);
                drawState(said);
            } else {
                drawState(errorText(answer));
            }
        }, function () {
            if (mine === sequence) {
                drawState(texts.failed);
            }
        });
    }

    function changed(text) {
        choices = tidy(choices);
        said = text;
        drawState(text);
        sequence++;
        clearTimeout(timer);
        timer = setTimeout(preview, 150);
    }

    function setSockets(card, held, text) {
        var position = card.getAttribute('data-position');
        choices.runes[position] = held;
        held.forEach(function (socket, index) {
            drawSocket(card, position, index, socket);
        });
        changed(text);
    }

    function socketChanged(select, card) {
        var position = card.getAttribute('data-position');
        var held = socketsOf(position);
        var socket = held[Number(select.closest('.we-socket').getAttribute('data-index'))];
        var value = select.value === '' ? null : Number(select.value);
        var rune;
        var text;
        if (select.classList.contains('we-colour')) {
            socket[0] = value;
            rune = runesById[socket[1]];
            if (rune && value !== data.white && value !== rune.colour) {
                socket[1] = socket[2] = null;
                text = fill(texts.runeOut, {rune: rune.name});
            }
        } else if (select.classList.contains('we-rune')) {
            rune = runesById[value];
            socket[1] = value;
            socket[2] = rune ? rune.allowed[position] : null;
            if (rune && !socket[0]) {
                socket[0] = rune.colour;
            }
        } else {
            socket[2] = value;
        }
        setSockets(card, held, text);
    }

    function move(button, card) {
        var row = button.closest('.we-socket');
        var from = Number(row.getAttribute('data-index'));
        var later = button.classList.contains('we-later');
        var to = from + (later ? 1 : -1);
        var held = socketsOf(card.getAttribute('data-position'));
        var target = one('.we-socket[data-index="' + to + '"]', card);
        if (!target) {
            return;
        }
        held.splice(to, 0, held.splice(from, 1)[0]);
        setSockets(card, held);
        var next = one(later ? '.we-later' : '.we-earlier', target);
        (next.disabled ? one(later ? '.we-earlier' : '.we-later', target) : next).focus();
    }

    function setPoints(row, wanted) {
        var box = row.closest('.we-category');
        var input = one('.we-points', row);
        var ident = row.getAttribute('data-ability');
        var others = all('.we-ability', box).reduce(function (sum, held) {
            return held === row ? sum :
                sum + (choices.aptitudes[held.getAttribute('data-ability')] || 0);
        }, 0);
        var room = Math.max(0, Number(box.getAttribute('data-budget')) - others);
        var asked = Math.max(0, Math.min(wanted || 0, Number(input.getAttribute('data-cap'))));
        var points = Math.min(asked, room);
        var before = choices.aptitudes[ident] || 0;
        if (points) {
            choices.aptitudes[ident] = points;
        } else {
            delete choices.aptitudes[ident];
        }
        drawAptitudes();
        if (points !== before) {
            changed(asked > room ? texts.full : '');
        } else if (asked > room) {
            drawState(texts.full);
        }
    }

    root.addEventListener('change', function (event) {
        var target = event.target;
        var card = target.closest('.we-item');
        if (target.classList.contains('we-points')) {
            setPoints(target.closest('.we-ability'), target.type === 'checkbox' ?
                (target.checked ? 1 : 0) : Math.floor(Number(target.value)));
        } else if (card && target.closest('.we-socket')) {
            socketChanged(target, card);
        } else if (card) {
            var held = target.classList.contains('we-special') ? choices.specials :
                choices.sublimations;
            if (target.value) {
                held[card.getAttribute('data-position')] = Number(target.value);
            } else {
                delete held[card.getAttribute('data-position')];
            }
            changed();
        }
    });

    root.addEventListener('click', function (event) {
        var button = event.target.closest('button');
        if (!button) {
            return;
        }
        if (button.classList.contains('we-more') || button.classList.contains('we-less')) {
            var row = button.closest('.we-ability');
            var step = event.shiftKey ? 10 : 1;
            setPoints(row, (choices.aptitudes[row.getAttribute('data-ability')] || 0) +
                (button.classList.contains('we-more') ? step : -step));
        } else if (button.classList.contains('we-earlier') ||
                button.classList.contains('we-later')) {
            move(button, button.closest('.we-item'));
        } else if (button.classList.contains('we-save')) {
            save();
        } else if (button.classList.contains('we-reset')) {
            reset();
        }
    });

    root.addEventListener('keydown', function (event) {
        var target = event.target;
        if (event.shiftKey && target.type === 'number' &&
                target.classList.contains('we-points') &&
                (event.key === 'ArrowUp' || event.key === 'ArrowDown')) {
            event.preventDefault();
            setPoints(target.closest('.we-ability'), Math.floor(Number(target.value)) +
                (event.key === 'ArrowUp' ? 10 : -10));
        }
    });

    function save() {
        var mine = ++sequence;
        var sent = JSON.stringify(choices);
        clearTimeout(timer);
        post(data.urls.save, body()).then(function (answer) {
            if (answer.status === 200) {
                savedText = sent;
                data.edited = true;
            }
            if (mine !== sequence) {
                return;
            }
            if (answer.reading) {
                show(answer);
            }
            drawState(answer.status === 200 ? texts.saved : errorText(answer));
        }, function () {
            drawState(texts.failed);
        });
    }

    function reset() {
        var mine = ++sequence;
        clearTimeout(timer);
        post(data.urls.reset, {result: data.result}).then(function (answer) {
            if (answer.status !== 200) {
                drawState(errorText(answer));
                return;
            }
            var held = tidy(answer.choices);
            savedText = JSON.stringify(held);
            data.edited = false;
            if (mine !== sequence) {
                return;
            }
            choices = held;
            reading = answer.reading;
            draw();
            drawState(texts.saved);
        }, function () {
            drawState(texts.failed);
        });
    }

    window.addEventListener('beforeunload', function (event) {
        if (dirty()) {
            event.preventDefault();
        }
    });

    draw();
    drawState();
}());
