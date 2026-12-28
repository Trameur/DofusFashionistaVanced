(function () {
    'use strict';
    var form = document.getElementById('wakfu-form');
    if (!form) { return; }

    function refreshSubmittedSetup() {
        var baseline = form.querySelector('input[name="baseline"]');
        if (!baseline) { return; }
        var submitted = false;
        form.addEventListener('submit', function () { submitted = true; });
        window.addEventListener('pageshow', function (event) {
            if (submitted && event.persisted) {
                window.location.replace(baseline.dataset.setup);
            }
        });
    }
    refreshSubmittedSetup();

    function sendOnce() {
        var sent = null;
        function release() {
            clearTimeout(sent);
            sent = null;
        }
        form.addEventListener('submit', function (event) {
            if (sent !== null) { event.preventDefault(); return; }
            sent = setTimeout(release, 15000);
        });
        window.addEventListener('pageshow', release);
    }
    sendOnce();

    function checked(name) {
        var one = form.querySelector('input[name="' + name + '"]:checked');
        return one ? one.value : '';
    }

    function showRole() {
        var role = checked('role');
        form.querySelectorAll('[data-role]').forEach(function (group) {
            group.classList.toggle('wk-idle', group.dataset.role !== role);
        });
    }

    function countAptitudes() {
        var level = parseInt(document.getElementById('wk-level').value, 10) || 0;
        form.querySelectorAll('.wk-aptitudes').forEach(function (group) {
            var budget = JSON.parse(group.dataset.unlocks).filter(function (unlock) {
                return unlock <= level;
            }).length;
            var spent = 0;
            group.querySelectorAll('input').forEach(function (input) {
                spent += parseInt(input.value, 10) || 0;
            });
            group.querySelector('[data-spent]').textContent = spent;
            group.querySelector('[data-budget]').textContent = budget;
            group.classList.toggle('wk-over', spent > budget);
        });
    }

    var starting = document.getElementById('wk-starting-minimums');
    var byLevel = starting ? JSON.parse(starting.dataset.byLevel) : {};
    var storedLevel = starting ? parseInt(starting.dataset.storedLevel, 10) : NaN;
    var stored = starting && starting.dataset.stored ? JSON.parse(starting.dataset.stored) : {};
    var proposed = startingMinimums();
    var followed = (starting && starting.dataset.followed || 'ap mp').split(' ');

    function levelNow() {
        return parseInt(document.getElementById('wk-level').value, 10) || 0;
    }

    function startingMinimums() {
        if (levelNow() === storedLevel) { return stored; }
        var level = checked('role') === 'mule' ? 0 : levelNow();
        var low = Math.max.apply(null, Object.keys(byLevel).map(Number).filter(function (one) {
            return one <= level;
        }).concat(0));
        return byLevel[low] || {};
    }

    function proposeMinimums() {
        var before = proposed;
        proposed = startingMinimums();
        if (!starting) { return; }
        if (storedLevel) {
            form.querySelector('input[name="minimums_level"]').value = levelNow();
        }
        followed.forEach(function (key) {
            var input = form.querySelector('input[name="min_' + key + '"]');
            if (input.value === String(before[key] || '')) { input.value = proposed[key] || ''; }
        });
    }

    form.addEventListener('change', function (event) {
        showRole();
        if (event.target.name === 'role' && levelNow() !== storedLevel) { proposeMinimums(); }
    });
    form.addEventListener('input', function (event) {
        if (event.target.id === 'wk-level') {
            countAptitudes();
            proposeMinimums();
        }
        if (/^min_/.test(event.target.name)) {
            followed = followed.filter(function (key) { return 'min_' + key !== event.target.name; });
        }
        if (/^apt_/.test(event.target.name)) {
            form.querySelector('input[name="aptitudes"][value="hand"]').checked = true;
            countAptitudes();
        }
    });
    showRole();
    countAptitudes();

    var warning = document.getElementById('wk-no-spell');
    var reachable = {};

    function labelOf(name, value) {
        return form.querySelector('input[name="' + name + '"][value="' + value + '"]')
            .closest('label').textContent.trim();
    }

    function warn(lines) {
        warning.textContent = '';
        warning.classList.toggle('wk-no-spell', lines.length > 0);
        lines.forEach(function (line) {
            var one = document.createElement('p');
            one.textContent = line;
            warning.appendChild(one);
        });
    }

    function checkSpells() {
        var ident = checked('class');
        var role = checked('role');
        var range = role === 'damage' ? checked('reach') : 'own';
        var level = parseInt(document.getElementById('wk-level').value, 10) || 0;
        var picked = Array.from(form.querySelectorAll('input[name="element"]:checked'))
            .map(function (input) { return input.value; });
        if (!ident || !level || !range || !picked.length || role === 'mule') { warn([]); return; }
        if (!reachable[ident]) {
            reachable[ident] = fetch(warning.dataset.url + '?class=' + encodeURIComponent(ident))
                .then(function (answer) {
                    if (!answer.ok) { throw new Error(answer.status); }
                    return answer.json();
                });
            reachable[ident].catch(function () { delete reachable[ident]; });
        }
        reachable[ident].then(function (known) {
            if (ident !== checked('class')) { return; }
            function works(where, element) {
                return (where === 'mixed' ? ['melee', 'distance'] : [where]).some(function (one) {
                    return known.levels[one][element] <= level;
                });
            }
            var where = range === 'own' ? known.range : range;
            if (picked.some(works.bind(null, where))) { warn([]); return; }
            var lines = [range === 'own' ? warning.dataset.own : warning.dataset.range];
            var elements = ['fire', 'water', 'earth', 'air'].filter(works.bind(null, where));
            var ranges = range === 'own' ? [] : ['melee', 'distance'].filter(function (one) {
                return picked.some(works.bind(null, one));
            });
            if (elements.length) {
                lines.push(warning.dataset.elements + ' ' + elements.map(
                    labelOf.bind(null, 'element')).join(', '));
            }
            if (ranges.length) {
                lines.push(warning.dataset.ranges + ' ' + ranges.map(
                    labelOf.bind(null, 'reach')).join(', '));
            }
            warn(lines);
        }).catch(function () { warn([]); });
    }

    form.addEventListener('change', checkSpells);
    checkSpells();

    var noRole = document.getElementById('wk-no-role');
    var roles = Array.from(form.querySelectorAll('input[name="role"]'));
    var refusedRoles = {};

    function markRoles(refused) {
        roles.forEach(function (input) {
            var off = refused.indexOf(input.value) !== -1;
            input.disabled = off && !input.checked;
            input.closest('label').classList.toggle('wk-off', input.disabled);
        });
        var chosen = refused.indexOf(checked('role')) !== -1;
        noRole.classList.toggle('wk-no-spell', chosen);
        noRole.textContent = !chosen ? '' : noRole.dataset.refused + ' ' +
            noRole.dataset.working + ' ' + roles.filter(function (input) {
                return refused.indexOf(input.value) === -1;
            }).map(function (input) { return labelOf('role', input.value); }).join(', ');
    }

    function checkRoles() {
        var asked = checked('class') && levelNow() ? '?class=' + encodeURIComponent(
            checked('class')) + '&level=' + levelNow() : '';
        noRole.dataset.asked = asked;
        if (!asked) { markRoles([]); return; }
        if (!refusedRoles[asked]) {
            refusedRoles[asked] = fetch(warning.dataset.url + asked).then(function (answer) {
                if (!answer.ok) { throw new Error(answer.status); }
                return answer.json();
            });
            refusedRoles[asked].catch(function () { delete refusedRoles[asked]; });
        }
        refusedRoles[asked].then(function (known) {
            if (noRole.dataset.asked === asked) { markRoles(known.refused_roles); }
        }).catch(function () {
            if (noRole.dataset.asked === asked) { markRoles([]); }
        });
    }

    form.addEventListener('change', checkRoles);
    checkRoles();

    var box = document.getElementById('wk-items');
    var search = document.getElementById('wk-item-search');
    var found = document.getElementById('wk-found');
    var timer = null;
    var asked = 0;

    function described(item) {
        var text = document.createElement('span');
        text.appendChild(document.createTextNode(item.name + ' '));
        var small = document.createElement('small');
        small.textContent = box.dataset.level + ' ' + item.level + ', ' + item.rarity;
        text.appendChild(small);
        return text;
    }

    function keep(item, list) {
        box.querySelectorAll('.wk-kept input[value="' + item.id + '"]').forEach(function (old) {
            old.closest('label').remove();
        });
        var label = document.createElement('label');
        label.className = 'wk-check';
        var input = document.createElement('input');
        input.type = 'checkbox';
        input.name = list;
        input.value = item.id;
        input.checked = true;
        label.appendChild(input);
        label.appendChild(described(item));
        box.querySelector('[data-kept="' + list + '"]').appendChild(label);
        close();
        search.value = '';
        search.focus();
    }

    function button(text, item, list) {
        var one = document.createElement('button');
        one.type = 'button';
        one.className = 'setup-action';
        one.textContent = text;
        one.setAttribute('aria-label', text + ' ' + item.name);
        one.addEventListener('click', function () { keep(item, list); });
        return one;
    }

    function close() {
        clearTimeout(timer);
        asked += 1;
        found.hidden = true;
        found.textContent = '';
    }

    function show(items) {
        found.textContent = '';
        if (!items.length) { found.textContent = box.dataset.none; }
        items.forEach(function (item) {
            var row = document.createElement('div');
            row.className = 'wk-found-row';
            row.appendChild(described(item));
            row.appendChild(button(box.dataset.lock, item, 'locked'));
            row.appendChild(button(box.dataset.forbid, item, 'forbidden'));
            found.appendChild(row);
        });
        found.hidden = false;
    }

    search.addEventListener('input', function () {
        var text = search.value.trim();
        if (text.length < 2) { close(); return; }
        clearTimeout(timer);
        var turn = ++asked;
        timer = setTimeout(function () {
            var level = document.getElementById('wk-level').value;
            fetch(box.dataset.url + '?q=' + encodeURIComponent(text) +
                  '&level=' + encodeURIComponent(level))
                .then(function (answer) { return answer.json(); })
                .then(function (answer) { if (turn === asked) { show(answer.items); } })
                .catch(function () { if (turn === asked) { close(); } });
        }, 250);
    });
    search.addEventListener('keydown', function (event) {
        if (event.key === 'Enter') { event.preventDefault(); }
    });
    box.addEventListener('keydown', function (event) {
        if (event.key === 'Escape' && (!found.hidden || event.target === search)) {
            close();
            search.focus();
        }
    });
    document.addEventListener('click', function (event) {
        if (!box.contains(event.target)) { close(); }
    });
}());
