var SETUP_PREVIEW = {
    debounceMs: 250,
    highlightMs: 5000,
    namesShown: 3,
    memoLimit: 64,
    minLevel: 1,
    maxLevel: 200
};

function setupPreviewQuery(fields) {
    var level = String(fields.level === undefined || fields.level === null ? '' : fields.level);
    if (!fields.className || !/^[0-9]{1,3}$/.test(level)
            || Number(level) < SETUP_PREVIEW.minLevel || Number(level) > SETUP_PREVIEW.maxLevel) {
        return null;
    }
    var pairs = [['class', fields.className], ['level', level]];
    var boxes = (fields.boxes || []).slice().sort();
    for (var i = 0; i < boxes.length; i++) {
        pairs.push(['check_' + boxes[i], 'on']);
    }
    if (fields.priority) {
        pairs.push(['priority', fields.priority]);
    }
    if (fields.playMode) {
        pairs.push(['play_mode', fields.playMode]);
    }
    if (fields.temporix === true || fields.temporix === false) {
        pairs.push(['temporix', fields.temporix ? 'on' : 'off']);
    }
    var parts = [];
    for (var j = 0; j < pairs.length; j++) {
        parts.push(encodeURIComponent(pairs[j][0]) + '=' + encodeURIComponent(pairs[j][1]));
    }
    return parts.join('&');
}

function setupDetailCriteria() {
    var boxes = [];
    $('#main_form input[type="checkbox"][name^="check_"]:checked').each(function() {
        boxes.push(this.name.substring('check_'.length));
    });
    var $temporix = $('#setup-more input[name="temporix"]');
    return {
        className: $('#select-char-class').val(),
        level: $.trim($('#input-char-level').val()),
        boxes: boxes,
        priority: $('#main_form input[name="priority"]:checked').val(),
        playMode: $('#play-mode').val(),
        temporix: $temporix.length ? $temporix.prop('checked') : null
    };
}

function setupDetailGroups(criteria) {
    var boxes = criteria.boxes || [];
    function modeBox(key) { return key === 'pvp' || key === 'duel'; }
    return {
        class: criteria.className,
        aspects: JSON.stringify(boxes.filter(function(key) { return !modeBox(key); })),
        priority: criteria.priority,
        play_mode: JSON.stringify([criteria.playMode, boxes.filter(modeBox)]),
        level: Number(criteria.level),
        temporix: criteria.temporix
    };
}

function setupDetailValues() {
    var values = setupDetailGroups(setupDetailCriteria());
    values.project = $('#input-proj-name').val();
    values.charname = $('#input-char-name').val();
    values.guard_pct = $('#guard-percent').val();
    values.weights_only = $('#weights-only').prop('checked');
    values.aim = $('#aim-target').val();
    values.turn = $('#turn-reach-setup :input').serialize();
    return values;
}

function setupChangedFields(before, now, pending) {
    return Object.keys(now).filter(function(key) {
        return before[key] !== now[key] || (pending && pending.indexOf(key) >= 0);
    });
}

function setupDetailTracker(read) {
    var baseline = read();
    var sent = null;
    var pending = [];

    function markers(groups, proposed) {
        return '&setup_details=v1' + groups.map(function(key) {
            return '&setup_details=' + (key === 'project' && proposed ? 'proposed' : key);
        }).join('');
    }

    return {
        query: function(criteria) {
            var query = setupPreviewQuery(criteria);
            var groups = setupChangedFields(baseline, setupDetailGroups(criteria), pending);
            return query === null ? null : query + markers(groups);
        },
        sending: function(proposed) {
            sent = read();
            pending = setupChangedFields(baseline, sent, pending);
            return markers(pending, sent.project === proposed);
        },
        restore: function(show) {
            var kept = sent ? setupChangedFields(sent, read()) : [];
            show(kept);
            baseline = read();
            kept.forEach(function(key) { baseline[key] = sent[key]; });
            sent = null;
            pending = [];
            return kept;
        }
    };
}

function setupPreviewChanges(before, after) {
    var changes = {};
    for (var key in after) {
        if (!Object.prototype.hasOwnProperty.call(after, key) || !before
                || !Object.prototype.hasOwnProperty.call(before, key)) {
            continue;
        }
        var was = before[key];
        var now = after[key];
        var weight = now.weight !== undefined && now.weight !== was.weight;
        var minimum = now.min !== undefined && now.min !== was.min;
        if (weight || minimum) {
            changes[key] = {weight: weight, min: minimum, weightWas: was.weight, minWas: was.min};
        }
    }
    return changes;
}

function setupPreviewSummary(names, total) {
    if (total === 0) {
        return gettext('Your last choice left the weights and minimums unchanged.');
    }
    var shown = names.slice(0, SETUP_PREVIEW.namesShown).join(', ');
    var more = total - SETUP_PREVIEW.namesShown;
    if (more > 0) {
        shown += ' ' + interpolate(ngettext('and %s more', 'and %s more', more), [more]);
    }
    return interpolate(ngettext(
        'Your last choice changed %(count)s characteristic: %(names)s.',
        'Your last choice changed %(count)s characteristics: %(names)s.', total),
        {count: total, names: shown}, true);
}

function setupMovedMinimums(texts) {
    return texts.length ? interpolate(
        gettext('The minimums the site had written now follow your last choice: %(values)s.'),
        {values: texts.join(', ')}, true) : '';
}

function setupPreviewBadge(count) {
    return interpolate(ngettext('%s changed', '%s changed', count), [count]);
}

function setupPreviewTitle(change) {
    var lines = [];
    if (change.weight) {
        lines.push(interpolate(gettext('Weight was %s'), [change.weightWas]));
    }
    if (change.min) {
        lines.push(change.minWas === '' ? gettext('There was no minimum')
                                         : interpolate(gettext('Minimum was %s'), [change.minWas]));
    }
    return lines.join('\n');
}

function setupPreviewGuard(priority, percent, kinds) {
    var kind = kinds && Object.prototype.hasOwnProperty.call(kinds, priority) ? kinds[priority] : null;
    var lost = percent === undefined || percent === null || percent === '' ? NaN : Number(percent);
    if (!kind || !isFinite(lost) || lost < 0 || lost > 100) {
        return null;
    }
    var values = {share: (100 - lost) + '%'};
    if (kind === 'effective_hp') {
        return interpolate(gettext('Safeguard: effective HP, AP, MP, Range and the other stats the priority does not aim for keep at least %(share)s of their value in the balanced build. The exact values are computed at launch.'), values, true);
    }
    if (kind === 'turn') {
        return interpolate(gettext('Safeguard: damage stats, AP, MP, Range and the other stats the priority does not aim for keep at least %(share)s of their value in the balanced build. The exact values are computed at launch.'), values, true);
    }
    return null;
}

function setupSameValue(a, b) {
    var left = String(a === undefined || a === null ? '' : a).replace(/^\s+|\s+$/g, '');
    var right = String(b === undefined || b === null ? '' : b).replace(/^\s+|\s+$/g, '');
    if (left === right) {
        return true;
    }
    if (left === '' || right === '') {
        return false;
    }
    return isFinite(Number(left)) && isFinite(Number(right)) && Number(left) === Number(right);
}

function setupBlank(value) {
    return String(value === undefined || value === null ? '' : value).replace(/^\s+|\s+$/g, '') === '';
}

function setupWhole(value) {
    return setupBlank(value) || !isFinite(Number(value)) ? null : Math.round(Number(value));
}

function setupSameState(first, second) {
    if (!first || !second) {
        return false;
    }
    return JSON.stringify([first.weights, first.minimums, first.caps])
        === JSON.stringify([second.weights, second.minimums, second.caps]);
}

function setupEdits(baseline, current) {
    var edits = {};
    for (var key in current) {
        if (!Object.prototype.hasOwnProperty.call(current, key) || !baseline
                || !Object.prototype.hasOwnProperty.call(baseline, key)) {
            continue;
        }
        var was = baseline[key];
        var now = current[key];
        var wholeWeight = setupWhole(now.weight);
        var wholeMin = setupWhole(now.min);
        var cleared = now.min !== undefined && setupBlank(now.min) && !setupBlank(was.min);
        var weight = wholeWeight !== null && !setupSameValue(was.weight, wholeWeight);
        var minimum = cleared || (wholeMin !== null && !setupSameValue(was.min, wholeMin));
        if (weight || minimum) {
            edits[key] = {weight: weight, min: minimum, aggregate: !!now.aggregate,
                          now: {weight: weight ? wholeWeight : now.weight,
                                min: minimum && !cleared ? wholeMin : now.min,
                                aggregate: now.aggregate}};
        }
    }
    return edits;
}

function setupMinimumEdits(edits) {
    var kept = {};
    for (var key in edits) {
        if (Object.prototype.hasOwnProperty.call(edits, key) && edits[key].min) {
            kept[key] = {weight: false, min: true, aggregate: edits[key].aggregate, now: edits[key].now};
        }
    }
    return kept;
}

function setupTouchedFields(edits) {
    var fields = [];
    var keys = Object.keys(edits).sort();
    for (var i = 0; i < keys.length; i++) {
        var edit = edits[keys[i]];
        if (edit.aggregate) {
            continue;
        }
        if (edit.weight) {
            fields.push(['weight_' + keys[i], String(edit.now.weight)]);
        }
        if (edit.min) {
            fields.push(['min_' + keys[i], String(edit.now.min)]);
        }
    }
    return fields;
}

function setupPreviewEdits(count) {
    return interpolate(ngettext('You edited %s value.', 'You edited %s values.', count), [count]);
}

function setupEditGate(env) {
    var held = null;

    function arrive(state) {
        if (!env.hasBaseline() || env.edited() === 0) {
            held = null;
            env.ask(false);
            env.apply(state, false);
        } else if (env.same(state)) {
            held = null;
            env.ask(false);
        } else {
            held = state;
            env.ask(true);
        }
    }

    function settle(keep) {
        var state = held;
        held = null;
        env.ask(false);
        if (state) {
            env.apply(state, keep);
        }
    }

    function drop() {
        held = null;
        env.ask(false);
    }

    function cleaned() {
        if (held !== null && env.edited() === 0) {
            settle(false);
        }
    }

    return {
        arrive: arrive,
        keep: function() { settle(true); },
        recompute: function() { settle(false); },
        drop: drop,
        cleaned: cleaned,
        holding: function() { return held !== null; }
    };
}

function setupBlockRows($block) {
    var rows = {};
    $block.find('.wm-row').not('.wm-max-row').each(function() {
        var $row = $(this);
        var $weight = $row.find('.wm-weight-input');
        var $min = $row.find('.wm-min-input');
        rows[$row.attr('data-key')] = {
            weight: $weight.length ? $weight.val() : undefined,
            min: $min.length ? $min.val() : undefined,
            aggregate: $row.hasClass('wm-aggregate')
        };
    });
    return rows;
}

function setupBlockMaximums($block) {
    return $block.find('.wm-max-row').map(function() {
        return {key: $(this).find('.wm-max-stat').val(), mode: $(this).find('.wm-max-mode').val(),
                value: $(this).find('.wm-max-input').val()};
    }).get();
}

function setupStateRows(state, current) {
    var rows = {};
    for (var key in current) {
        if (!Object.prototype.hasOwnProperty.call(current, key)) {
            continue;
        }
        var weight = state.weights[key];
        var min = state.minimums[key];
        rows[key] = {weight: weight === undefined || weight === null ? 0 : weight,
                     min: min === undefined || min === null ? '' : min,
                     aggregate: current[key].aggregate};
    }
    return rows;
}

function setupMaximumsMap(list) {
    var kept = {};
    for (var i = 0; i < (list || []).length; i++) {
        var value = setupWhole(list[i].value);
        if (list[i].key && value !== null) {
            kept[list[i].key] = {value: value, mode: list[i].mode};
        }
    }
    return kept;
}

function setupAllFields(current) {
    var fields = [];
    var keys = Object.keys(current).sort();
    for (var i = 0; i < keys.length; i++) {
        var row = current[keys[i]];
        if (row.aggregate) {
            continue;
        }
        var weight = setupWhole(row.weight);
        if (row.weight !== undefined && weight !== null) {
            fields.push(['weight_' + keys[i], String(weight)]);
        }
        if (row.min !== undefined) {
            var min = setupWhole(row.min);
            fields.push(['min_' + keys[i], min === null ? '' : String(min)]);
        }
    }
    return fields;
}

function setupWeightFields(fields) {
    return fields.filter(function(field) { return field[0].indexOf('weight_') === 0; });
}

function setupChangedMaximums(before, after) {
    var was = setupMaximumsMap(before);
    var now = setupMaximumsMap(after);
    return Object.keys(Object.assign({}, was, now)).filter(function(key) {
        return !was[key] || !now[key] || was[key].value !== now[key].value || was[key].mode !== now[key].mode;
    });
}

function setupRestoreMaximums(saved, sent, shown) {
    var changed = setupChangedMaximums(sent, shown);
    return saved.filter(function(row) { return changed.indexOf(row.key) < 0; })
        .concat(shown.filter(function(row) { return changed.indexOf(row.key) >= 0; }));
}

function setupBlockPost(env) {
    var fields = [];
    var weights = false;
    var minimums = false;
    var pending = (env.pending || []).concat(env.manualMinimums || []);
    var all = env.recompute && !env.followed;
    var changedMaximums = env.changedMaximums || setupChangedMaximums(env.maximumsBefore, env.maximumsNow);
    var maximums = all || pending.indexOf('max_posted') >= 0 || changedMaximums.length;
    var edited = all ? setupAllFields(env.current)
        : setupTouchedFields(setupEdits(env.baseline, env.current));
    if (pending.length && !all) {
        var names = edited.map(function(field) { return field[0]; });
        edited = edited.concat(setupAllFields(env.current).filter(function(field) {
            return pending.indexOf(field[0]) >= 0 && names.indexOf(field[0]) < 0;
        }));
    }
    if (env.minimums && !env.recompute) {
        edited = setupWeightFields(edited).concat(setupAllFields(env.current).filter(function(field) {
            return field[0].indexOf('min_') === 0;
        }));
    } else if (env.followed) {
        // The server moves only minimums that still follow the preset on the locked build.
        edited = edited.filter(function(field) {
            return field[0].indexOf('min_') !== 0 || env.followed.indexOf(field[0].slice(4)) < 0;
        });
    }
    if (!all && (env.reset || env.recompute)) {
        var weightsNow = env.reset && !env.preset ? setupAllFields(env.current)
            : setupTouchedFields(setupEdits(env.preset || env.baseline, env.current));
        var weightsToPost = setupWeightFields(weightsNow);
        if (env.recompute && env.weightSnapshot && !env.reset && pending.length) {
            var weightNames = weightsToPost.map(function(field) { return field[0]; });
            weightsToPost = weightsToPost.concat(setupWeightFields(edited).filter(function(field) {
                return pending.indexOf(field[0]) >= 0 && weightNames.indexOf(field[0]) < 0;
            }));
        }
        edited = edited.filter(function(field) { return field[0].indexOf('weight_') !== 0; })
            .concat(weightsToPost);
    }
    for (var i = 0; i < edited.length; i++) {
        fields.push(edited[i]);
        if (edited[i][0].indexOf('weight_') === 0) {
            weights = true;
        } else {
            minimums = true;
        }
    }
    if (maximums) {
        minimums = true;
        fields.push(['max_posted', '1']);
        if (env.changedMaximums) {
            env.changedMaximums.forEach(function(key) { fields.push(['max_changed', key]); });
        }
        for (var j = 0; j < env.maximumsNow.length; j++) {
            fields.push(['max_stat', env.maximumsNow[j].key]);
            fields.push(['max_mode', env.maximumsNow[j].mode]);
            var whole = setupWhole(env.maximumsNow[j].value);
            fields.push(['max_value', whole === null ? env.maximumsNow[j].value : String(whole)]);
        }
    }
    if (env.recompute && !env.reset && env.weightSnapshot) {
        fields.push(['reapply_if_weights', env.weightSnapshot]);
    }
    if (env.reset) {
        weights = true;
        fields.push(['weights_reset', '1']);
    }
    var groups = [];
    if (weights) {
        groups.push('weights');
    }
    if (minimums) {
        groups.push('minimums');
    }
    return {reapply: !!env.recompute, groups: groups, fields: fields};
}

function setupBlockCounts(current, maximums, defaults) {
    var counts = {minimums: 0, maximums: Object.keys(setupMaximumsMap(maximums)).length, weights: 0};
    for (var key in current) {
        if (!Object.prototype.hasOwnProperty.call(current, key) || current[key].aggregate) {
            continue;
        }
        if (current[key].min !== undefined && !setupBlank(current[key].min)) {
            counts.minimums += 1;
        }
        if (current[key].weight !== undefined && Object.prototype.hasOwnProperty.call(defaults, key)
                && !setupSameValue(defaults[key], current[key].weight)) {
            counts.weights += 1;
        }
    }
    return counts;
}

function setupFollowingMinimums(current, preset, followed) {
    var minimums = {};
    for (var key in current) {
        if (!Object.prototype.hasOwnProperty.call(current, key) || current[key].min === undefined) {
            continue;
        }
        var value = followed.indexOf(key) === -1 ? current[key].min : preset[key];
        minimums[key] = value === undefined || value === null ? '' : value;
    }
    return minimums;
}

function setupEditGateStep(answered, query, same, untouched) {
    if (query === answered || same) {
        return {ask: false, answered: query};
    }
    return {ask: !untouched, answered: answered};
}

function setupWriteLive(node, text) {
    if (node.text() === text) {
        return false;
    }
    node.text(text);
    return true;
}

function setupRestoredValues(edit, cap) {
    var values = {};
    if (!edit || edit.aggregate) {
        return values;
    }
    if (edit.weight) {
        values.weight = edit.now.weight;
    }
    if (edit.min) {
        var value = edit.now.min;
        if (cap !== undefined && value !== '' && Number(value) > Number(cap)) {
            value = cap;
        }
        values.min = value;
    }
    return values;
}

function setupOutOfView(rect, panelRect, viewportHeight) {
    var top = Math.max(0, panelRect.top);
    var bottom = Math.min(viewportHeight, panelRect.bottom);
    return rect.bottom <= top || rect.top >= bottom;
}

function setupScrollOptions(reduceMotion) {
    return {block: 'nearest', behavior: reduceMotion ? 'auto' : 'smooth'};
}

function setupPanelActions(gate, env) {
    function settled(action) {
        return function() {
            action();
            env.focusSummary();
        };
    }

    return {
        failed: function() {
            gate.drop();
            env.showNotice();
        },
        clear: function() {
            env.forgetPending();
            gate.recompute();
            if (env.hasBaseline()) {
                env.restorePreset();
            }
        },
        keep: settled(gate.keep),
        recompute: settled(gate.recompute),
        reset: settled(function() {
            if (gate.holding()) {
                gate.recompute();
            }
            env.restorePreset();
        }),
        submit: function(event) {
            env.clearTouched();
            if (event.isDefaultPrevented()) {
                return;
            }
            if (gate.holding() && env.edited() > 0) {
                event.preventDefault();
                env.showQuestion();
                return;
            }
            env.attach(setupTouchedFields(env.edits()));
        }
    };
}

function setupPreviewLoop(env) {
    var memo = {};
    var memoOrder = [];
    var sequence = 0;
    var controller = null;
    var shownQuery = null;
    var requestedQuery = null;

    function remember(query, state) {
        if (!Object.prototype.hasOwnProperty.call(memo, query)) {
            memoOrder.push(query);
            if (memoOrder.length > SETUP_PREVIEW.memoLimit) {
                delete memo[memoOrder.shift()];
            }
        }
        memo[query] = state;
    }

    function cancel() {
        sequence += 1;
        requestedQuery = null;
        if (controller) {
            controller.abort();
            controller = null;
        }
    }

    function show(state, query) {
        requestedQuery = null;
        shownQuery = query;
        env.show(state, query);
    }

    function request(query) {
        cancel();
        var mine = sequence;
        requestedQuery = query;
        controller = env.newController();
        env.load(query, controller ? controller.signal : undefined).then(function(state) {
            if (mine === sequence) {
                controller = null;
                remember(query, state);
                show(state, query);
            }
        }).catch(function(error) {
            if (mine !== sequence || (error && error.name === 'AbortError')) {
                return;
            }
            controller = null;
            requestedQuery = null;
            shownQuery = null;
            env.failed(error);
        });
    }

    function refresh() {
        var query = env.query();
        if (query === null) {
            return;
        }
        if (query === shownQuery) {
            cancel();
            env.settled();
        } else if (query === requestedQuery) {
            return;
        } else if (Object.prototype.hasOwnProperty.call(memo, query)) {
            cancel();
            show(memo[query], query);
        } else {
            request(query);
        }
    }

    return {refresh: refresh};
}

var SETUP_RECIPES = {
    focusLimit: 2,
    savedLimit: 5,
    nameLimit: 40,
    fragmentLimit: 2000,
    format: '1',
    storagePrefix: 'fashionista.setups.'
};

function setupRecipeFromData(data) {
    var focus = [];
    var words = String(data.focus || '').split(/\s+/);
    for (var i = 0; i < words.length; i++) {
        if (words[i] !== '') {
            focus.push(words[i]);
        }
    }
    var guard = setupBlank(data.guard) ? null : Number(data.guard);
    return {
        key: String(data.key || ''),
        focus: focus,
        priority: String(data.priority || ''),
        mode: String(data.mode || ''),
        guard: guard !== null && isFinite(guard) ? guard : null,
        mule: data.mule === 'true'
    };
}

function setupRecipeTarget(recipe, page) {
    var focus = [];
    for (var i = 0; i < recipe.focus.length; i++) {
        var aspect = recipe.focus[i];
        if (page.focus.indexOf(aspect) !== -1 && focus.indexOf(aspect) === -1
                && focus.length < SETUP_RECIPES.focusLimit) {
            focus.push(aspect);
        }
    }
    var guarded = recipe.guard !== null && page.guards.indexOf(recipe.guard) !== -1;
    return {
        focus: focus,
        priority: page.priorities.indexOf(recipe.priority) !== -1 ? recipe.priority : page.priorities[0],
        mode: page.modes.indexOf(recipe.mode) !== -1 ? recipe.mode : page.modes[0],
        guard: guarded ? recipe.guard : page.guardDefault
    };
}

function setupRecipeMatches(target, current) {
    return !current.weightsOnly && JSON.stringify([target.focus.slice().sort(), target.priority, target.mode, String(target.guard)])
        === JSON.stringify([current.focus.slice().sort(), current.priority, current.mode, String(current.guard)]);
}

function setupRecipeNote(recipe, hasElement) {
    if (!recipe) {
        return '';
    }
    if (recipe.mule) {
        return 'mule';
    }
    return hasElement ? '' : 'element';
}

function setupRecipeNoteText(kind) {
    if (kind === 'mule') {
        return gettext('Mules need no element: leave the Elements column unchecked, or pick one if the character also fights.');
    }
    if (kind === 'element') {
        return gettext('Presets never choose an element: pick yours in the Elements column.');
    }
    return '';
}

function setupShareLevel(value) {
    if (!/^[0-9]{1,3}$/.test(value)) {
        return null;
    }
    var level = Number(value);
    return level >= SETUP_PREVIEW.minLevel && level <= SETUP_PREVIEW.maxLevel ? String(level) : null;
}

function setupShareItem(value) {
    return typeof value === 'string' && /^[0-9]{1,9}$/.test(value) ? value : null;
}

function setupShareFits(fragment) {
    return String(fragment).length <= SETUP_RECIPES.fragmentLimit;
}

function setupShareEncode(state) {
    var pairs = [['setup', SETUP_RECIPES.format], ['game', state.game]];
    if (state.className) {
        pairs.push(['class', state.className]);
    }
    var level = setupShareLevel(String(state.level === undefined || state.level === null ? '' : state.level));
    if (level !== null) {
        pairs.push(['level', level]);
    }
    pairs.push(['boxes', (state.boxes || []).slice().sort().join('.')]);
    if (state.priority) {
        pairs.push(['priority', state.priority]);
    }
    if (state.mode) {
        pairs.push(['mode', state.mode]);
    }
    if (state.guard !== undefined && state.guard !== null && state.guard !== '') {
        pairs.push(['guard', String(state.guard)]);
    }
    if (state.weightsOnly === true || state.weightsOnly === false) {
        pairs.push(['weights_only', state.weightsOnly ? 'on' : 'off']);
    }
    if (state.temporix === true || state.temporix === false) {
        pairs.push(['temporix', state.temporix ? 'on' : 'off']);
    }
    if (setupShareItem(state.item) !== null) {
        pairs.push(['item', state.item]);
    }
    var touched = state.touched || [];
    for (var i = 0; i < touched.length; i++) {
        pairs.push([touched[i][0], touched[i][1]]);
    }
    var parts = [];
    for (var j = 0; j < pairs.length; j++) {
        parts.push(encodeURIComponent(pairs[j][0]) + '=' + encodeURIComponent(pairs[j][1]));
    }
    return parts.join('&');
}

function setupShareBoxes(text, allowed) {
    if (text === '') {
        return [];
    }
    var boxes = text.split('.');
    var seen = {};
    var focus = 0;
    for (var i = 0; i < boxes.length; i++) {
        if (allowed.boxes.indexOf(boxes[i]) === -1 || seen[boxes[i]]) {
            return null;
        }
        seen[boxes[i]] = true;
        if (allowed.focus.indexOf(boxes[i]) !== -1) {
            focus += 1;
        }
    }
    if (focus > SETUP_RECIPES.focusLimit || (seen.crit && seen.noncrit)) {
        return null;
    }
    return boxes;
}

function setupShareParse(fragment, allowed) {
    var text = String(fragment === undefined || fragment === null ? '' : fragment);
    if (text.charAt(0) === '#') {
        text = text.substring(1);
    }
    if (text === '' || text.length > SETUP_RECIPES.fragmentLimit) {
        return null;
    }
    var fields = Object.create(null);
    var pieces = text.split('&');
    for (var i = 0; i < pieces.length; i++) {
        var at = pieces[i].indexOf('=');
        var field;
        var value;
        if (at < 1) {
            return null;
        }
        try {
            field = decodeURIComponent(pieces[i].substring(0, at));
            value = decodeURIComponent(pieces[i].substring(at + 1));
        } catch (error) {
            return null;
        }
        if (Object.prototype.hasOwnProperty.call(fields, field)) {
            return null;
        }
        fields[field] = value;
    }
    if (fields.setup !== SETUP_RECIPES.format || fields.game !== allowed.game) {
        return null;
    }
    var state = {className: null, level: null, boxes: null, priority: null, mode: null,
                 guard: null, weightsOnly: null, temporix: null, item: null, touched: []};
    var names = Object.keys(fields).sort();
    for (var j = 0; j < names.length; j++) {
        var name = names[j];
        var given = fields[name];
        if (name === 'setup' || name === 'game') {
            continue;
        } else if (name === 'class') {
            if (allowed.classes.indexOf(given) === -1) {
                return null;
            }
            state.className = given;
        } else if (name === 'level') {
            state.level = setupShareLevel(given);
            if (state.level === null) {
                return null;
            }
        } else if (name === 'boxes') {
            state.boxes = setupShareBoxes(given, allowed);
            if (state.boxes === null) {
                return null;
            }
        } else if (name === 'priority') {
            if (allowed.priorities.indexOf(given) === -1) {
                return null;
            }
            state.priority = given;
        } else if (name === 'mode') {
            if (allowed.modes.indexOf(given) === -1) {
                return null;
            }
            state.mode = given;
        } else if (name === 'guard') {
            if (!/^[0-9]{1,3}$/.test(given) || allowed.guards.indexOf(Number(given)) === -1) {
                return null;
            }
            state.guard = Number(given);
        } else if (name === 'weights_only') {
            if (given !== 'on' && given !== 'off') {
                return null;
            }
            state.weightsOnly = given === 'on';
        } else if (name === 'temporix') {
            if (given !== 'on' && given !== 'off') {
                return null;
            }
            state.temporix = given === 'on';
        } else if (name === 'item') {
            state.item = setupShareItem(given);
            if (state.item === null) {
                return null;
            }
        } else if (/^weight_[A-Za-z0-9_]{1,40}$/.test(name)) {
            if (!/^-?[0-9]{1,6}$/.test(given)) {
                return null;
            }
            state.touched.push([name, given]);
        } else if (/^min_[A-Za-z0-9_]{1,40}$/.test(name)) {
            if (given !== '' && !/^-?[0-9]{1,6}$/.test(given)) {
                return null;
            }
            state.touched.push([name, given]);
        } else {
            return null;
        }
    }
    return state;
}

function setupSharedEdits(touched) {
    var edits = Object.create(null);
    for (var i = 0; i < touched.length; i++) {
        var weight = touched[i][0].indexOf('weight_') === 0;
        var key = touched[i][0].substring(weight ? 'weight_'.length : 'min_'.length);
        var edit = edits[key] || {weight: false, min: false, aggregate: false, now: {}};
        if (weight) {
            edit.weight = true;
            edit.now.weight = Number(touched[i][1]);
        } else {
            edit.min = true;
            edit.now.min = touched[i][1] === '' ? '' : Number(touched[i][1]);
        }
        edits[key] = edit;
    }
    return edits;
}

function setupPanelEdits(pending, edits) {
    if (!pending) {
        return edits;
    }
    return setupSharedEdits(setupTouchedFields(pending).concat(setupTouchedFields(edits)));
}

function setupSavedRead(storage, game) {
    var kept = [];
    try {
        var list = JSON.parse(storage.getItem(SETUP_RECIPES.storagePrefix + game));
        if (!Array.isArray(list)) {
            return kept;
        }
        for (var i = 0; i < list.length && kept.length < SETUP_RECIPES.savedLimit; i++) {
            var item = list[i];
            var valid = !!item && typeof item.name === 'string' && typeof item.fragment === 'string'
                && item.name !== '' && item.name.length <= SETUP_RECIPES.nameLimit
                && item.fragment.length <= SETUP_RECIPES.fragmentLimit;
            var twice = false;
            for (var j = 0; valid && j < kept.length; j++) {
                twice = twice || kept[j].name === item.name;
            }
            if (valid && !twice) {
                kept.push({name: item.name, fragment: item.fragment});
            }
        }
    } catch (error) {
        return [];
    }
    return kept;
}

function setupSavedWrite(storage, game, list) {
    try {
        storage.setItem(SETUP_RECIPES.storagePrefix + game, JSON.stringify(list));
        return true;
    } catch (error) {
        return false;
    }
}

function setupSavedName(text) {
    return String(text === undefined || text === null ? '' : text).replace(/\s+/g, ' ')
        .replace(/^ /, '').substring(0, SETUP_RECIPES.nameLimit).replace(/ $/, '');
}

function setupSavedPut(list, text, fragment) {
    var name = setupSavedName(text);
    if (name === '') {
        return {result: 'blank', list: list};
    }
    if (!setupShareFits(fragment)) {
        return {result: 'long', list: list};
    }
    var next = list.slice();
    for (var i = 0; i < next.length; i++) {
        if (next[i].name === name) {
            next[i] = {name: name, fragment: fragment};
            return {result: 'saved', list: next};
        }
    }
    if (next.length >= SETUP_RECIPES.savedLimit) {
        return {result: 'full', list: list};
    }
    next.push({name: name, fragment: fragment});
    return {result: 'saved', list: next};
}

function setupSavedFind(list, name) {
    for (var i = 0; i < list.length; i++) {
        if (list[i].name === name) {
            return list[i];
        }
    }
    return null;
}

function setupSavedDrop(list, name) {
    var next = [];
    for (var i = 0; i < list.length; i++) {
        if (list[i].name !== name) {
            next.push(list[i]);
        }
    }
    return next;
}

function setupOpenStorage(host) {
    try {
        var storage = host.localStorage;
        storage.setItem('fashionista.probe', '1');
        storage.removeItem('fashionista.probe');
        return storage;
    } catch (error) {
        return null;
    }
}

function setupFillControls(fill, env) {
    if (fill.boxes) {
        for (var i = 0; i < fill.scope.length; i++) {
            if (fill.boxes.indexOf(fill.scope[i]) === -1) {
                env.tick(fill.scope[i], false);
            }
        }
        for (var j = 0; j < fill.boxes.length; j++) {
            if (fill.scope.indexOf(fill.boxes[j]) !== -1) {
                env.tick(fill.boxes[j], true);
            }
        }
    }
    if (fill.priority !== null && fill.priority !== undefined) {
        env.priority(fill.priority);
    }
    if (fill.mode !== null && fill.mode !== undefined) {
        env.mode(fill.mode);
    }
    if (fill.guard !== null && fill.guard !== undefined) {
        env.guard(fill.guard);
    }
    if (fill.weightsOnly === true || fill.weightsOnly === false) {
        env.weightsOnly(fill.weightsOnly);
    }
}

function setupRestore(state, now, page, env) {
    env.clearPanel();
    if (state.level !== null && state.level !== undefined) {
        env.setLevel(state.level);
    }
    if (state.className !== null && state.className !== undefined) {
        env.setClass(state.className);
    }
    if (state.temporix === true || state.temporix === false) {
        env.setTemporix(state.temporix);
    }
    if (setupShareItem(state.item) !== null) {
        env.setItem(state.item);
    }
    setupFillControls({scope: page.boxes, boxes: state.boxes, priority: state.priority,
                       mode: state.mode, guard: state.guard, weightsOnly: state.weightsOnly}, env);
    env.restorePanel(setupSharedEdits(state.touched || []), now);
    env.finished();
}

function setupMoreOwn(object, key) {
    return Object.prototype.hasOwnProperty.call(object, key);
}

function setupMoreDefaults(table, level) {
    var values = {};
    var key;
    for (key in table.base) {
        if (setupMoreOwn(table.base, key)) {
            values[key] = table.base[key];
        }
    }
    for (var i = 0; i < table.ladder.length && table.ladder[i][0] <= level; i++) {
        var row = table.ladder[i][1];
        for (key in row) {
            if (setupMoreOwn(row, key)) {
                values[key] = row[key];
            }
        }
    }
    for (key in table.levels) {
        if (setupMoreOwn(table.levels, key) && table.levels[key] > level) {
            values[key] = null;
        }
    }
    return values;
}

function setupMoreSame(wanted, found) {
    var blank = wanted === null || wanted === undefined;
    if (blank !== (found === null || found === undefined)) {
        return false;
    }
    return blank || setupSameValue(wanted, found);
}

function setupMoreChanged(groups, defaults, current) {
    var changed = [];
    for (var i = 0; i < groups.length; i++) {
        var fields = groups[i][1];
        for (var j = 0; j < fields.length; j++) {
            if (!setupMoreSame(defaults[fields[j]], current[fields[j]])) {
                changed.push(groups[i][0]);
                break;
            }
        }
    }
    return changed;
}

function setupMoreDofusKeys(table) {
    return Object.keys(table.levels).filter(function(key) {
        return (table.passives || []).indexOf(key) < 0;
    });
}

function setupMoreDofusChanges(keys, before, after, pending) {
    var changes = {add: [], remove: []};
    for (var i = 0; i < keys.length; i++) {
        var was = before[keys[i]] !== null && before[keys[i]] !== undefined;
        var now = after[keys[i]] !== null && after[keys[i]] !== undefined;
        if (was !== now || (pending && pending.has(keys[i]))) {
            (now ? changes.remove : changes.add).push(keys[i]);
        }
    }
    return changes;
}

function setupMoreDiffers(names, before, after) {
    for (var i = 0; i < names.length; i++) {
        if (!setupMoreSame(before[names[i]], after[names[i]])) {
            return true;
        }
    }
    return false;
}

function setupMoreProfileTouched(table) {
    var touched = {};
    var fields = (table.profile || {}).fields || {};
    for (var key in fields) {
        if (setupMoreOwn(fields, key)) {
            touched[key] = true;
        }
    }
    return touched;
}

function setupMoreFollow(table, before, after, current, kept, touched) {
    var was = setupMoreDefaults(table, before);
    var next = setupMoreDefaults(table, after);
    var values = {};
    var stored = {};
    var set = touched || {};
    var key;
    for (key in kept || {}) {
        if (setupMoreOwn(kept, key)) {
            stored[key] = kept[key];
        }
    }
    for (var i = 0; i < table.groups.length; i++) {
        for (var j = 0; j < table.groups[i][1].length; j++) {
            key = table.groups[i][1][j];
            var needed = setupMoreOwn(table.levels, key) ? table.levels[key] : 0;
            if (needed > after) {
                if (needed <= before) {
                    stored[key] = current[key];
                }
                values[key] = null;
            } else if (needed > before) {
                values[key] = setupMoreOwn(stored, key) ? stored[key] : next[key];
                delete stored[key];
            } else if (!setupMoreOwn(set, key) && setupMoreSame(was[key], current[key])) {
                values[key] = next[key];
            }
        }
    }
    return {values: values, kept: stored};
}

var BASE_STATS = ['vit', 'wis', 'str', 'int', 'cha', 'agi'];

function baseStatsWhole(value) {
    var text = String(value === undefined || value === null ? '' : value).replace(/^\s+|\s+$/g, '');
    return /^[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)$/.test(text) ? Math.round(Number(text)) : 0;
}

function baseStatsPointCap(value) {
    var text = String(value === undefined || value === null ? '' : value).replace(/^\s+|\s+$/g, '');
    if (!/^[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)$/.test(text)) {
        return '';
    }
    return String(Math.max(0, Math.min(Math.round(Number(text)), 3000)));
}

function baseStatsLevel(value) {
    var text = String(value === undefined || value === null ? '' : value).replace(/^\s+|\s+$/g, '');
    var level = /^[+-]?[0-9]+$/.test(text) ? Number(text) : 200;
    return Math.max(1, Math.min(level, 230));
}

function baseStatsCap(ladder, level) {
    var cap = ladder.length ? ladder[0][1] : 0;
    for (var i = 0; i < ladder.length; i++) {
        if (ladder[i][0] <= level) {
            cap = ladder[i][1];
        }
    }
    return cap;
}

function baseStatsClamped(values, cap, total) {
    var next = {};
    for (var key in values) {
        if (Object.prototype.hasOwnProperty.call(values, key)) {
            next[key] = values[key];
        }
    }
    for (var i = 0; i < BASE_STATS.length; i++) {
        var stat = BASE_STATS[i];
        var scrolled = Math.max(0, Math.min(baseStatsWhole(values['scrolled_' + stat]), cap));
        next['scrolled_' + stat] = scrolled;
        next['points_' + stat] = Math.max(0, Math.min(baseStatsWhole(values['points_' + stat]), total - scrolled));
    }
    return next;
}

function baseStatsScrolled(values, kind, cap, hundred) {
    var to = kind === 'fully' ? cap : (kind === 'hundred' ? hundred : 0);
    var next = {};
    for (var key in values) {
        if (Object.prototype.hasOwnProperty.call(values, key)) {
            next[key] = values[key];
        }
    }
    for (var i = 0; i < BASE_STATS.length; i++) {
        next['scrolled_' + BASE_STATS[i]] = to;
    }
    return next;
}

function baseStatsTop(caps, i) {
    return caps[i] === null || caps[i] === undefined ? Infinity : caps[i];
}

function baseStatsUsed(caps, start, points) {
    var total = start + points;
    var used = 0;
    var bottom = 0;
    for (var i = 0; i < 6; i++) {
        var top = baseStatsTop(caps, i);
        var spent = Math.min(top, total) - Math.max(bottom, start);
        if (spent > 0) {
            used += spent * (i === 0 ? 0.5 : i);
        }
        bottom = top;
    }
    return used;
}

function baseStatsLeft(values, caps, level, push, perLevel) {
    var left = perLevel * (level - 1);
    for (var i = 0; i < BASE_STATS.length; i++) {
        var stat = BASE_STATS[i];
        left -= baseStatsUsed(caps[stat], push ? values['scrolled_' + stat] : 0, values['points_' + stat]);
    }
    return left;
}

function baseStatsRefused(over, editing, settled, now) {
    return over > 0 && (!editing || baseStatsRows(settled, now).length > 0
        || !!settled.choose_stats !== !!now.choose_stats
        || settled.level !== now.level || settled.char_class !== now.char_class);
}

function baseStatsPutPoints(caps, scrolled, points, left, push) {
    if (left <= 0) {
        return null;
    }
    var start = push ? scrolled : 0;
    var total = start + points;
    var tier = 5;
    for (var i = 0; i < 6; i++) {
        if (baseStatsTop(caps, i) > total) {
            tier = i;
            break;
        }
    }
    var budget = Math.floor(left / (tier === 0 ? 0.5 : tier));
    if (budget === 0) {
        return null;
    }
    return Math.min(total + budget, baseStatsTop(caps, tier)) - start;
}

function baseStatsRows(baseline, current) {
    var rows = [];
    for (var i = 0; i < BASE_STATS.length; i++) {
        var stat = BASE_STATS[i];
        if (baseline['scrolled_' + stat] !== current['scrolled_' + stat]
                || baseline['points_' + stat] !== current['points_' + stat]) {
            rows.push(stat);
        }
    }
    return rows;
}

function baseStatsCreationValues(scroll) {
    var values = {};
    for (var i = 0; i < BASE_STATS.length; i++) {
        values['scrolled_' + BASE_STATS[i]] = scroll;
        values['points_' + BASE_STATS[i]] = 0;
    }
    return values;
}

function baseStatsGroups(baseline, current) {
    var groups = [];
    if (baseStatsRows(baseline, current).length) {
        groups.push('table');
    }
    if (!!baseline.choose_stats !== !!current.choose_stats) {
        groups.push('distribution');
    }
    for (var i = 0; i < BASE_STATS.length; i++) {
        var name = 'point_cap_' + BASE_STATS[i];
        if ((baseline[name] || '') !== (current[name] || '')) {
            groups.push('point_caps');
            break;
        }
    }
    return groups;
}

$(document).ready(function() {
    var colA = document.getElementById('fm-col-a');
    var colB = document.getElementById('fm-col-b');
    var form = document.getElementById('main_form');
    if (!document.documentElement.classList.contains('fm-modern') || !colA || !colB || !form) {
        return;
    }
    var $form = $(form);

    function byId(id) {
        return document.getElementById(id);
    }

    function make(tag, className) {
        var node = document.createElement(tag);
        node.className = className;
        return node;
    }

    function rowOf(id) {
        var node = byId(id);
        return node ? node.closest('.advanced-options-row') : null;
    }

    function place(parent, node, order) {
        if (!node) {
            return;
        }
        parent.appendChild(node);
        node.style.order = order;
    }

    function tipWrap(cell) {
        $(cell).children('label').each(function() {
            var wrap = make('span', 'fm-pw');
            var next = this.nextElementSibling;
            this.parentNode.insertBefore(wrap, this);
            wrap.appendChild(this);
            if (next && next.classList.contains('build-boxes-tip')) {
                var panel = next.nextElementSibling;
                wrap.appendChild(next);
                wrap.appendChild(panel);
            }
        });
    }

    var register = form.querySelector('table.register');
    var recipes = byId('setup-recipes');
    var more = byId('setup-more');
    var cardElement = byId('fm-card-element');
    var cardStyle = byId('fm-card-style');
    var cells = [0, 1, 2, 3].map(function(i) { return byId('table-checkboxes-column-' + i); });

    cells.forEach(tipWrap);

    cardElement.querySelector('.fm-h2').appendChild(byId('element_title'));
    cardElement.insertBefore(cells[0], byId('fm-none'));
    cells[0].appendChild(byId('fm-none'));
    cardElement.appendChild(byId('no-element-warning'));

    var focusHead = make('h3', 'fm-sub');
    $(focusHead).append($(form.querySelector('th.build-boxes-title-focus')).contents());
    var focusPills = make('div', 'fm-pills');
    focusPills.appendChild(cells[2]);
    focusPills.appendChild(cells[3]);
    var modeHead = make('h3', 'fm-sub');
    modeHead.textContent = cardStyle.getAttribute('data-mode-title');
    var modePills = make('div', 'fm-pills');
    modePills.appendChild(byId('fm-mode-general'));
    modePills.appendChild(cells[1]);
    cardStyle.appendChild(focusHead);
    cardStyle.appendChild(focusPills);
    cardStyle.appendChild(modeHead);
    cardStyle.appendChild(modePills);
    cardStyle.appendChild(rowOf('priority-name'));
    var weightsOnlyRow = rowOf('weights-only');
    if (weightsOnlyRow) {
        cardStyle.appendChild(weightsOnlyRow);
    }
    cardStyle.appendChild(rowOf('guard-percent'));
    var reachRow = rowOf('turn-reach-name');
    if (reachRow) {
        var reachBox = reachRow.parentNode;
        cardStyle.appendChild(reachRow);
        reachBox.parentNode.removeChild(reachBox);
    }
    var aimRow = byId('aim-row');
    if (aimRow) {
        cardStyle.appendChild(aimRow);
    }
    var effortRow = rowOf('setup-power');
    if (effortRow) {
        cardStyle.appendChild(effortRow);
    }

    var details = byId('advanced-options');
    if (details) {
        details.classList.add('fm-gone');
    }

    var recipesTitle = byId('setup-recipes-title');
    if (recipesTitle) {
        var no = make('span', 'fm-no');
        no.setAttribute('aria-hidden', 'true');
        recipesTitle.insertBefore(no, recipesTitle.firstChild);
    }

    place(colA, register, 1);
    place(colA, recipes, 2);
    place(colB, cardElement, 3);
    place(colB, cardStyle, 4);
    place(colB, more, 6);
    place(colB, byId('characteristics'), 6);
    place(colB, byId('temporix-choice'), 7);
    place(colB, byId('publish-choice'), 8);

    var number = 0;
    [register, recipes, cardElement, cardStyle, more, byId('characteristics')].forEach(function(card) {
        var marker = card && card.querySelector('.fm-no');
        if (marker) {
            number++;
            marker.textContent = number;
        }
    });

    var doors = byId('submit-mode');
    if (doors) {
        var secondary = doors.querySelector('.setup-doors-secondary');
        var primary = doors.querySelector('.setup-primary');
        if (secondary && primary) {
            doors.insertBefore(secondary, primary);
        }
    }

    var none = $('#fm-none');
    var noneChosen = false;
    var general = $('#fm-mode-general');
    var elementBoxes = ['str', 'int', 'cha', 'agi', 'omni'].map(function(key) { return byId('check_' + key); });

    function elementChecked() {
        return elementBoxes.filter(function(box) { return box && box.checked; });
    }

    function syncChoices() {
        if (elementChecked().length) {
            noneChosen = false;
        }
        none.attr('aria-pressed', !elementChecked().length && noneChosen ? 'true' : 'false');
        general.attr('aria-pressed', $('input.mode-box:checked').length ? 'false' : 'true');
    }

    none.on('click', function() {
        noneChosen = true;
        $(elementChecked()).prop('checked', false).trigger('change');
        if (typeof noElementWarned !== 'undefined') {
            noElementWarned = true;
            $('#no-element-warning').hide();
        }
        syncChoices();
    });
    general.on('click', function() {
        $('input.mode-box:checked').prop('checked', false).trigger('change');
        syncChoices();
    });

    var what = byId('fm-bar-what');

    function describe() {
        if (!what) {
            return;
        }
        var chosen = elementChecked();
        var names = chosen.map(function(box) { return $.trim($(box).parent().text()); });
        if (byId('check_omni') && byId('check_omni').checked) {
            names = [$.trim($(byId('check_omni')).parent().text())];
        }
        var head = [$.trim($('#select-char-class option:selected').text()), $.trim($('#input-char-level').val())]
            .filter(Boolean).join(' ');
        if (names.length) {
            head += (head ? ', ' : '') + names.join(', ');
        }
        var strong = make('b', '');
        strong.textContent = head;
        what.textContent = '';
        what.appendChild(strong);
    }

    var classBox = byId('fm-classes');
    var classSelect = byId('select-char-class');
    var classButtons = classBox ? $(classBox).find('.fm-cls') : $();

    classButtons.each(function() {
        var button = this;
        if (!button.getAttribute('data-figure')) {
            return;
        }
        var image = new Image();
        image.alt = '';
        image.decoding = 'async';
        image.onload = function() {
            var figure = button.querySelector('.fm-cls-fig');
            figure.appendChild(image);
            figure.classList.add('fm-has-img');
        };
        image.src = button.getAttribute('data-figure');
    });
    if (classButtons.length) {
        classSelect.tabIndex = -1;
    }
    var nameRow = byId('input-char-name') && byId('input-char-name').closest('tr');
    var projectRow = byId('input-proj-name') && byId('input-proj-name').closest('tr');
    if (nameRow && projectRow) {
        nameRow.parentNode.insertBefore(projectRow, nameRow.nextSibling);
    }
    classButtons.on('click', function() {
        classSelect.value = this.getAttribute('data-class');
        $(classSelect).trigger('change');
    });

    function syncClasses() {
        classButtons.each(function() {
            this.setAttribute('aria-pressed', this.getAttribute('data-class') === classSelect.value ? 'true' : 'false');
        });
    }

    var liveWhat = byId('fm-live-what');

    function describeLive() {
        if (!liveWhat) {
            return;
        }
        var parts = [[$.trim($('#select-char-class option:selected').text()), $.trim($('#input-char-level').val())]
            .filter(Boolean).join(' ')];
        elementChecked().forEach(function(box) { parts.push($.trim($(box).parent().text())); });
        var preset = $.trim($('.setup-chip[aria-pressed="true"]').first().text());
        if (preset) {
            parts.push(preset);
        }
        $('#table-checkboxes-column-2 input:checked, #table-checkboxes-column-3 input:checked').each(function() {
            if (this.id !== 'check_balanced') {
                parts.push($.trim($(this).parent().text()));
            }
        });
        var seen = {};
        liveWhat.textContent = parts.filter(function(part) {
            var key = part.toLowerCase();
            if (!part || seen[key]) {
                return false;
            }
            seen[key] = true;
            return true;
        }).join(', ');
    }

    var guardSelect = byId('guard-percent');
    var guardTape = byId('fm-guard-tape');

    function syncGuard() {
        if (!guardSelect || !guardTape) {
            return;
        }
        var options = $(guardSelect).find('option');
        var top = parseFloat(options.last().val()) || 0;
        var value = parseFloat(guardSelect.value) || 0;
        guardTape.style.setProperty('--w', (top ? Math.min(100, value / top * 100) : 0) + '%');
    }

    var panelBlock = byId('setup-preview-block');
    var how = byId('fm-how');
    if (panelBlock && how) {
        [byId('setup-preview-note'), byId('setup-preview-door'), panelBlock.querySelector('.wm-intro')].forEach(function(node) {
            if (node) {
                how.appendChild(node);
            }
        });
        var edits = byId('setup-preview-edits');
        var third = byId('section-defense');
        if (edits && third) {
            panelBlock.insertBefore(edits, third);
        }
        var guardNote = byId('setup-preview-guard');
        if (guardNote) {
            panelBlock.appendChild(guardNote);
        }
        var offense = byId('section-offense');
        if (offense) {
            offense.open = true;
        }
    }

    function refresh() {
        syncChoices();
        describe();
        syncClasses();
        describeLive();
        window.setTimeout(describeLive, 0);
        syncGuard();
    }

    $form.on('change input click', refresh);
    refresh();
    setTimeout(refresh, 0);
});

$(document).ready(function() {
    var $panel = $('#setup-preview');
    var $form = $('#main_form');
    if (!$panel.length || $panel.is('[data-edit]') || !$form.length || !window.fetch
            || typeof wmInit !== 'function') {
        return;
    }
    var url = $panel.attr('data-preview-url');
    var $details = $('#setup-preview-details');
    var $body = $('#setup-preview-body');
    var $block = $('#setup-preview-block');
    var $changes = $('#setup-preview-changes');
    var $notice = $('#setup-preview-notice');
    var $empty = $('#setup-preview-empty');
    var $panelBadge = $('#setup-preview-badge');
    var $guard = $('#setup-preview-guard');
    var $reset = $('#setup-preview-reset');
    var $edited = $('#setup-preview-edited');
    var $keep = $('#setup-preview-keep');
    var timer = null;
    var fadeTimer = null;
    var hasBaseline = false;
    var baseline = null;
    var baselineState = null;
    var badgeBeforeAsking = null;
    var pendingEdits = null;
    var api = wmInit('', {form: '#main_form', mode: 'preview'});
    var guardKinds = {};
    try {
        guardKinds = JSON.parse($('#setup-guard-kinds').text()) || {};
    } catch (error) {
        guardKinds = {};
    }

    $block.find('.wm-section > summary .wm-section-label').after(
        '<span class="setup-badge" hidden></span>');

    function currentFields() {
        var boxes = [];
        $form.find('input[type="checkbox"][name^="check_"]:checked').each(function() {
            boxes.push(this.name.substring('check_'.length));
        });
        var $temporix = $('#temporix-cb');
        return {
            className: $('#select-char-class').val(),
            level: $.trim($('#input-char-level').val()),
            boxes: boxes,
            priority: $form.find('input[name="priority"]:checked').val(),
            playMode: $('#play-mode').val(),
            temporix: $temporix.length ? $temporix.prop('checked') : null
        };
    }

    function readRows() {
        var rows = {};
        $block.find('.wm-row').each(function() {
            var $row = $(this);
            rows[$row.attr('data-key')] = {
                weight: $row.find('.wm-weight input').val(),
                min: $row.find('.wm-min input').val()
            };
        });
        return rows;
    }

    function readFields() {
        return setupBlockRows($block);
    }

    function fitTapes() {
        var $rows = $block.find('.wm-row').not('.wm-no-weight');
        var top = 0;
        $rows.each(function() {
            top = Math.max(top, Math.abs(parseFloat($(this).find('.wm-weight input').val()) || 0));
        });
        $rows.each(function() {
            var value = Math.abs(parseFloat($(this).find('.wm-weight input').val()) || 0);
            this.style.setProperty('--w', (top ? value / top * 100 : 0) + '%');
        });
    }

    function currentEdits() {
        return hasBaseline ? setupEdits(baseline, readFields()) : {};
    }

    function markEdits() {
        var edits = currentEdits();
        $block.find('.wm-row').each(function() {
            var edit = edits[$(this).attr('data-key')];
            $(this).find('.wm-weight-input').toggleClass('setup-edited', !!(edit && edit.weight));
            $(this).find('.wm-min-input').toggleClass('setup-edited', !!(edit && edit.min));
        });
        var count = setupTouchedFields(edits).length;
        setupWriteLive($edited, count ? setupPreviewEdits(count) : '');
        $reset.prop('hidden', !count);
        fitTapes();
    }

    function restoreEdits(edits) {
        $block.find('.wm-row').each(function() {
            var $min = $(this).find('.wm-min-input');
            var values = setupRestoredValues(edits[$(this).attr('data-key')], $min.attr('max'));
            if (values.weight !== undefined) {
                $(this).find('.wm-weight-input').val(values.weight);
            }
            if (values.min !== undefined) {
                $min.val(values.min);
            }
        });
        api.refresh();
    }

    function rowName($row) {
        var $name = $row.find('.wm-name').first().clone();
        $name.find('.small-explain, img').remove();
        return $.trim($name.text().replace(/\s+/g, ' '));
    }

    function fadeHighlights() {
        $block.find('.setup-changed').removeClass('setup-changed');
    }

    function showChanges(before) {
        window.clearTimeout(fadeTimer);
        fadeHighlights();
        $block.find('.wm-row').removeAttr('title').find('input').removeAttr('title');
        var changes = setupPreviewChanges(before, readRows());
        var edits = currentEdits();
        var weighed = [];
        var moved = [];
        var names = [];
        var perSection = {};
        $block.find('.wm-row').each(function() {
            var $row = $(this);
            var change = changes[$row.attr('data-key')];
            if (!change) {
                return;
            }
            $row.addClass('setup-changed');
            if ($row.hasClass('wm-aggregate') || $row.is('[data-sum]')) {
                return;
            }
            names.push(rowName($row));
            if (change.min && !(edits[$row.attr('data-key')] || {}).min) {
                moved.push(rowName($row) + ' ' + (setupBlank($row.find('.wm-min input').val())
                                                  ? 0 : $row.find('.wm-min input').val()));
            }
            if (change.weight) {
                weighed.push(rowName($row));
            }
            var section = $row.closest('.wm-section').attr('data-section');
            perSection[section] = (perSection[section] || 0) + 1;
            $row.attr('title', setupPreviewTitle(change));
            if (change.weight) {
                $row.find('.wm-weight input').attr('title', setupPreviewTitle({weight: true, weightWas: change.weightWas}));
            }
            if (change.min) {
                $row.find('.wm-min input').attr('title', setupPreviewTitle({min: true, minWas: change.minWas}));
            }
        });
        $block.find('.wm-section').each(function() {
            var count = perSection[$(this).attr('data-section')] || 0;
            var $badge = $(this).children('summary').find('.setup-badge');
            $badge.text(count ? setupPreviewBadge(count) : '').prop('hidden', !count);
        });
        var summary = weighed.length || !moved.length ? setupPreviewSummary(weighed, weighed.length) : '';
        setupWriteLive($changes, $.trim(summary + ' ' + setupMovedMinimums(moved)));
        $panelBadge.text(names.length ? setupPreviewBadge(names.length) : '')
            .prop('hidden', !names.length);
        fadeTimer = window.setTimeout(fadeHighlights, SETUP_PREVIEW.highlightMs);
    }

    function showGuard() {
        var text = hasBaseline ? setupPreviewGuard(
            $form.find('input[name="priority"]:checked').val(), $('#guard-percent').val(),
            guardKinds) : null;
        setupWriteLive($guard, text || '');
    }

    function syncTemporixNote() {
        var $temporix = $('#temporix-cb');
        $block.find('.wm-note').prop('hidden', !($temporix.length && $temporix.prop('checked')));
    }

    function applyPreset(state, keep) {
        var before = hasBaseline ? readRows() : null;
        var kept = keep ? currentEdits() : setupMinimumEdits(currentEdits());
        api.applyState(state);
        syncTemporixNote();
        baselineState = state;
        baseline = readFields();
        restoreEdits(setupPanelEdits(pendingEdits, kept));
        pendingEdits = null;
        if (before) {
            showChanges(before);
        } else {
            hasBaseline = true;
            $block.prop('hidden', false);
            $empty.prop('hidden', true);
            $body.attr('aria-busy', 'false');
        }
        markEdits();
        $notice.prop('hidden', true);
        showGuard();
    }

    function revealQuestionOnce() {
        if (!$details.prop('open')) {
            return;
        }
        if (setupOutOfView($keep.get(0).getBoundingClientRect(),
                           $panel.get(0).getBoundingClientRect(), window.innerHeight)) {
            var still = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
            $keep.get(0).scrollIntoView(setupScrollOptions(still));
        }
    }

    function ask(on) {
        var opening = on && $keep.prop('hidden');
        if (opening) {
            badgeBeforeAsking = {text: $panelBadge.text(), hidden: $panelBadge.prop('hidden')};
            $panelBadge.text($.trim($('#setup-preview-keep-question').text()))
                .prop('hidden', false).addClass('setup-asking');
        } else if (!on && !$keep.prop('hidden') && badgeBeforeAsking) {
            $panelBadge.text(badgeBeforeAsking.text).prop('hidden', badgeBeforeAsking.hidden)
                .removeClass('setup-asking');
            badgeBeforeAsking = null;
        }
        $keep.prop('hidden', !on);
        if (opening) {
            revealQuestionOnce();
        }
    }

    var gate = setupEditGate({
        hasBaseline: function() { return hasBaseline; },
        edited: function() { return setupWeightFields(setupTouchedFields(currentEdits())).length; },
        same: function(state) { return setupSameState(state, baselineState); },
        apply: applyPreset,
        ask: ask
    });

    function show(state) {
        gate.arrive(state);
        $notice.prop('hidden', true);
    }

    function applyPending() {
        if (pendingEdits && hasBaseline) {
            restoreEdits(setupPanelEdits(pendingEdits, currentEdits()));
            pendingEdits = null;
            markEdits();
        }
    }

    var actions = setupPanelActions(gate, {
        focusSummary: function() { $details.children('summary').first().trigger('focus'); },
        forgetPending: function() { pendingEdits = null; },
        hasBaseline: function() { return hasBaseline; },
        restorePreset: function() {
            api.applyState(baselineState);
            syncTemporixNote();
            markEdits();
        },
        showNotice: function() {
            $notice.prop('hidden', false);
            $body.attr('aria-busy', 'false');
        },
        clearTouched: function() { $form.find('input.setup-touched').remove(); },
        edits: function() { return setupPanelEdits(pendingEdits, currentEdits()); },
        edited: function() { return setupTouchedFields(currentEdits()).length; },
        attach: function(fields) {
            $.each(fields, function(i, field) {
                $('<input type="hidden" class="setup-touched">').attr({name: field[0], value: field[1]})
                    .appendTo($form);
            });
        },
        showQuestion: function() {
            $details.prop('open', true);
            $keep.get(0).scrollIntoView({block: 'nearest'});
            $('#setup-preview-keep-yes').trigger('focus');
        }
    });

    var loop = setupPreviewLoop({
        query: function() { return setupPreviewQuery(currentFields()); },
        newController: function() { return window.AbortController ? new AbortController() : null; },
        load: function(query, signal) {
            var options = {credentials: 'same-origin', headers: {'Accept': 'application/json'}};
            if (signal) {
                options.signal = signal;
            }
            return window.fetch(url + '?' + query, options).then(function(response) {
                if (!response.ok) {
                    throw new Error('status ' + response.status);
                }
                return response.json();
            });
        },
        show: show,
        settled: function() {
            $notice.prop('hidden', true);
            applyPending();
        },
        failed: actions.failed
    });

    function schedule() {
        window.clearTimeout(timer);
        timer = window.setTimeout(loop.refresh, SETUP_PREVIEW.debounceMs);
    }

    if (window.matchMedia && window.matchMedia('(max-width: 900px)').matches) {
        $details.prop('open', false);
    }
    $panel.prop('hidden', false);
    $form.on('change input', schedule);
    $form.on('change input', showGuard);
    $block.on('change input', '.wm-input', function() {
        markEdits();
    });
    $block.on('change', '.wm-input', function() {
        gate.cleaned();
    });
    $('#setup-preview-reset').on('click', actions.reset);
    $('#setup-preview-keep-yes').on('click', actions.keep);
    $('#setup-preview-keep-no').on('click', actions.recompute);
    $form.on('submit', actions.submit);
    window.SETUP_PANEL = {
        touched: function() { return setupTouchedFields(currentEdits()); },
        clear: actions.clear,
        restore: function(edits, now) {
            pendingEdits = Object.keys(edits).length ? edits : null;
            if (now) {
                window.clearTimeout(timer);
                loop.refresh();
            }
        }
    };
    $(window).on('load pageshow', function() {
        $form.find('input.setup-touched').remove();
        showGuard();
        schedule();
    });
    schedule();
});

$(document).ready(function() {
    var $panel = $('#setup-preview');
    var $form = $('#main_form');
    if (!$panel.is('[data-edit]') || !$form.length || typeof wmInit !== 'function') {
        return;
    }
    var url = $panel.attr('data-preview-url');
    var $details = $('#setup-preview-details');
    var $block = $('#setup-preview-block');
    var $badge = $('#setup-preview-badge');
    var $keep = $('#setup-preview-keep');
    var $changes = $('#setup-preview-changes');
    var defaults = JSON.parse(document.getElementById('wm-defaults').textContent) || {};
    var stored = JSON.parse(document.getElementById('wm-state').textContent);
    var weightSnapshot = stored.weight_snapshot;
    var api = wmInit('', {form: '#main_form', mode: 'edit', changed: edited});
    var baseline = setupBlockRows($block);
    var storedAsPreset = !!$panel.attr('data-as-preset');
    var followed = stored.followed || [];
    var storedFollowed = followed;
    var manualMinimums = {};
    var appliedRows = null;
    var moved = '';
    var presetRows = storedAsPreset ? baseline : null;
    var storedMaximums = stored.maximums || [];
    var recompute = false;
    var recomputeSnapshot = null;
    var answered = null;
    var previewed = null;
    var savedQuery = null;
    var held = null;
    var heldQuery = null;
    var previews = {};
    var defaultsByQuery = {};
    var sent = null;
    var sentFields = [];
    var timer = null;
    var failedQuery = null;
    var pendingSave = null;
    var $unsaved = $('<p class="setup-unsaved" role="alert" hidden></p>').appendTo('#save-mode');
    var saveButton = 'button-save';

    function setDefaults(weights) {
        defaults = weights;
        api.defaults(weights);
    }

    function previewPending() {
        var current = query();
        return !!window.fetch && current !== null && current !== failedQuery
            && (current !== answered || current !== previewed);
    }

    function releaseSave(asked) {
        var button = pendingSave;
        pendingSave = null;
        if (button && !asked) {
            window.setTimeout(function() { $('#' + button).trigger('click'); }, 0);
        }
    }

    function resetField() {
        return document.getElementById('weights_reset');
    }

    function temporixBox() {
        return $('#setup-more input[name="temporix"]');
    }

    function query() {
        var criteria = setupDetailCriteria();
        return window.detailTracker ? detailTracker.query(criteria) : setupPreviewQuery(criteria);
    }

    function showSummary() {
        if (held !== null) {
            return;
        }
        var text = wmBlockSummary(setupBlockCounts(setupBlockRows($block),
                                                   setupBlockMaximums($block), untouched() ? {} : defaults));
        $badge.text(text).prop('hidden', !text).removeClass('setup-asking');
    }

    function ask(on) {
        $keep.prop('hidden', !on);
        if (on) {
            $badge.text($.trim($('#setup-preview-keep-question').text()))
                .prop('hidden', false).addClass('setup-asking');
        } else {
            showSummary();
        }
    }

    function syncTemporixNote() {
        var $temporix = temporixBox();
        if ($temporix.length) {
            $block.find('#section-apmprange > .wm-note').prop('hidden', !$temporix.prop('checked'));
        }
    }

    function sameWeights(rows, current) {
        return setupWeightFields(setupTouchedFields(setupEdits(rows, current))).length === 0;
    }

    function sameAsShown(state) {
        var current = setupBlockRows($block);
        return sameWeights(setupStateRows(state, current), current);
    }

    function untouched() {
        var current = setupBlockRows($block);
        var preset = previews[answered] ? previews[answered].weights : defaultsByQuery[answered];
        return (presetRows !== null && sameWeights(presetRows, current))
            || (!!preset && sameWeights(setupStateRows({weights: preset, minimums: {}}, current), current));
    }

    function backToSaved(key) {
        return key === savedQuery && sameWeights(baseline, setupBlockRows($block));
    }

    function rowName($row) {
        return $.trim($row.find('.wm-name').first().clone().find('.small-explain, img').remove().end().text());
    }

    function placeChanges() {
        $changes.insertAfter($details.prop('open') ? $keep : $details);
    }

    function movedText(from) {
        var current = setupBlockRows($block);
        var texts = [];
        $block.find('.wm-row').not('.wm-max-row').each(function() {
            var key = $(this).attr('data-key');
            if (followed.indexOf(key) !== -1 && !setupSameValue(from[key].min, current[key].min)) {
                texts.push(rowName($(this)) + ' ' + (setupBlank(current[key].min) ? 0 : current[key].min));
            }
        });
        return setupMovedMinimums(texts);
    }

    function moveMinimums(state) {
        var current = setupBlockRows($block);
        var minimums = setupFollowingMinimums(current, state.minimums, followed);
        $block.find('.wm-row').not('.wm-max-row').each(function() {
            var key = $(this).attr('data-key');
            if (followed.indexOf(key) !== -1 && !setupSameValue(current[key].min, minimums[key])) {
                $(this).find('.wm-min-input').val(minimums[key]);
            }
        });
        api.refresh();
        moved = movedText(baseline);
    }

    function decide(key) {
        var state = previews[key];
        if (!state || key !== query()) {
            return;
        }
        api.caps(state.caps || {});
        if (state.weights) {
            setDefaults(state.weights);
        }
        moveMinimums(state);
        previewed = key;
        var step = setupEditGateStep(answered, key, key !== answered && (sameAsShown(state) || backToSaved(key)),
                                    untouched());
        if (!step.ask && step.answered !== key) {
            held = state;
            heldQuery = key;
            recomputeNow();
            releaseSave(false);
            return;
        }
        answered = step.answered;
        held = step.ask ? state : null;
        heldQuery = step.ask ? key : null;
        ask(step.ask);
        setupWriteLive($changes, moved);
        releaseSave(step.ask);
    }

    var loop = setupPreviewLoop({
        query: query,
        newController: function() { return window.AbortController ? new AbortController() : null; },
        load: function(key, signal) {
            var options = {credentials: 'same-origin', headers: {'Accept': 'application/json'}};
            if (signal) {
                options.signal = signal;
            }
            var late = new Promise(function(resolve, reject) {
                window.setTimeout(function() { reject(new Error('timeout')); }, 20000);
            });
            return Promise.race([window.fetch(url + '?' + key, options).then(function(response) {
                if (!response.ok) {
                    var problem = new Error('status ' + response.status);
                    problem.refused = response.status === 400;
                    return response.json().catch(function() { return {}; }).then(function(answer) {
                        problem.reason = answer.login ? answer.message : '';
                        throw problem;
                    });
                }
                return response.json();
            }), late]);
        },
        show: function(state, key) {
            previews[key] = state;
            decide(key);
        },
        settled: function() { decide(query()); },
        failed: function(error) {
            var refused = !!error && error.refused === true;
            var asked = pendingSave !== null && !refused;
            failedQuery = refused ? query() : null;
            held = null;
            ask(false);
            releaseSave(asked);
            if (asked) {
                $unsaved.text((error && error.reason) || gettext('The changes could not be saved. Try again.')).prop('hidden', false);
            }
        }
    });

    function schedule(event) {
        if (event && $(event.target).closest('#setup-preview').length) {
            return;
        }
        syncTemporixNote();
        if (!window.fetch) {
            return;
        }
        window.clearTimeout(timer);
        timer = window.setTimeout(loop.refresh, SETUP_PREVIEW.debounceMs);
    }

    function edited() {
        showSummary();
        if (typeof setChangesPendingStateEngine === 'function') {
            setChangesPendingStateEngine(true);
        }
    }

    function keepEdits() {
        held = null;
        presetRows = null;
        recompute = false;
        answered = heldQuery;
        ask(false);
        setupWriteLive($changes, moved);
        if (window.setupDraft) {
            window.setupDraft.record();
        }
    }

    function recomputeNow(explicit) {
        var state = held;
        if (!state) {
            return;
        }
        var before = setupBlockRows($block);
        var maximums = setupBlockMaximums($block);
        held = null;
        answered = heldQuery;
        if (explicit || !recompute) {
            recomputeSnapshot = explicit ? null : weightSnapshot;
        }
        recompute = true;
        api.applyState($.extend({}, state, {
            minimums: setupFollowingMinimums(before, state.minimums, followed), maximums: maximums}));
        presetRows = setupBlockRows($block);
        appliedRows = presetRows;
        var changes = setupPreviewChanges(before, presetRows);
        var names = [];
        $block.find('.wm-row').each(function() {
            if (changes[$(this).attr('data-key')] && !$(this).hasClass('wm-aggregate')) {
                names.push(rowName($(this)));
            }
        });
        ask(false);
        var weighed = names.length || !moved ? setupPreviewSummary(names, names.length) : '';
        setupWriteLive($changes, $.trim(weighed + ' ' + moved));
        edited();
    }

    function boxesMoved() {
        var saved = (window.initialStateStateEngine || {}).char_build_aspects || {};
        var moved = false;
        $form.find('input[type="checkbox"][name^="check_"]').each(function() {
            moved = moved || this.checked !== !!saved[this.name.substring('check_'.length)];
        });
        return moved;
    }

    function prioritySet() {
        var saved = (window.initialStateStateEngine || {}).priority;
        var now = $form.find('input[name="priority"]:checked').val();
        return (!!saved && saved !== 'balanced') || (!!now && now !== 'balanced');
    }

    function choicesMoved() {
        return (typeof choicesChanged === 'function' && choicesChanged()) || (prioritySet() && boxesMoved());
    }

    function recomputes() {
        return query() !== savedQuery && (recompute || choicesMoved());
    }

    function sendsRecompute(key) {
        var state = previews[key];
        return key !== savedQuery && (recompute || ((choicesMoved() || appliedRows !== null) && !!state && sameAsShown(state)));
    }

    window.setupWeightsRecomputes = recomputes;
    window.setupWeightsSending = function() {
        $unsaved.prop('hidden', true);
        if (held !== null) {
            $details.prop('open', true);
            $('#setup-preview-keep-yes').trigger('focus');
            return false;
        }
        if (previewPending()) {
            pendingSave = saveButton;
            window.clearTimeout(timer);
            loop.refresh();
            return false;
        }
        $form.find('input.setup-weights-field').remove();
        var current = setupBlockRows($block);
        var maximums = setupBlockMaximums($block);
        var key = query();
        var pending = sent ? sentFields : [];
        var weightsPending = setupWeightFields(pending.map(function(name) { return [name]; })).length > 0;
        if (appliedRows && !recompute) {
            pending = pending.concat(Object.keys(current).map(function(stat) { return 'weight_' + stat; }));
        }
        var changedMaximums = setupChangedMaximums(storedMaximums, maximums);
        if (sent) {
            changedMaximums = Array.from(new Set(changedMaximums.concat(sent.changedMaximums)));
        }
        var reset = $(resetField()).val() === '1';
        var reapply = sendsRecompute(key);
        var preset = appliedRows;
        if (reset) {
            preset = setupStateRows({weights: defaults, minimums: {}}, current);
        }
        var post = setupBlockPost({baseline: baseline, current: current, preset: preset,
                                   pending: pending,
                                   manualMinimums: Object.keys(manualMinimums),
                                   changedMaximums: changedMaximums,
                                   maximumsBefore: storedMaximums, maximumsNow: maximums,
                                   followed: window.detailTracker ? followed : null,
                                   minimums: !window.detailTracker && !!previews[key] && key !== savedQuery,
                                   weightSnapshot: weightsPending ? null
                                       : recompute ? recomputeSnapshot : weightSnapshot,
                                   recompute: reapply, reset: reset});
        sentFields = (sent ? sentFields : []).concat(post.fields.map(function(field) { return field[0]; }));
        var fields = post.fields.slice();
        $.each(post.groups, function(i, group) {
            fields.unshift(['setup_weights', group]);
        });
        if (post.reapply) {
            fields.unshift(['reapply', 'reapply']);
        } else if (choicesMoved()) {
            fields.unshift(['keep_choices', '1']);
        }
        $.each(fields, function(i, field) {
            $('<input type="hidden" class="setup-weights-field">').attr({name: field[0], value: field[1]})
                .appendTo($form);
        });
        sent = {rows: current, maximums: maximums, changedMaximums: changedMaximums,
                applied: appliedRows, minimums: Object.assign({}, manualMinimums)};
        return true;
    };
    window.setupWeightsRestore = function(saved, afterSave, kept) {
        var criteriaChanged = (kept || []).some(function(key) {
            return ['build', 'class', 'aspects', 'priority', 'play_mode', 'level', 'temporix'].indexOf(key) >= 0;
        });
        var shown = setupBlockRows($block);
        var edits = afterSave && sent ? setupEdits(sent.rows, shown) : {};
        var maximums = setupBlockMaximums($block);
        var previewMoved = criteriaChanged && sent && sent.applied !== appliedRows;
        var restoredMaximums = afterSave && sent
            ? setupRestoreMaximums(saved.maximums || [], sent.maximums, maximums) : saved.maximums || [];
        Object.keys(manualMinimums).forEach(function(name) {
            if (!afterSave || !sent || sent.minimums[name] === manualMinimums[name]) {
                delete manualMinimums[name];
            }
        });
        sent = null;
        $form.find('input.setup-weights-field').remove();
        baseline = setupStateRows(saved, shown);
        weightSnapshot = saved.weight_snapshot;
        storedMaximums = saved.maximums || [];
        if (afterSave) {
            var preset = saved.defaults ? setupStateRows({weights: saved.defaults, minimums: {}}, shown) : presetRows;
            storedAsPreset = preset !== null && sameWeights(preset, baseline);
        }
        var next = $.extend({}, saved, {weights: $.extend({}, saved.weights),
                                       minimums: $.extend({}, saved.minimums),
                                       maximums: restoredMaximums});
        Object.keys(shown).forEach(function(key) {
            var edit = edits[key];
            if (shown[key].weight !== undefined && (previewMoved || (edit && edit.weight))) {
                next.weights[key] = shown[key].weight;
            }
            if (edit && edit.min && followed.indexOf(key) < 0) {
                next.minimums[key] = shown[key].min;
            }
        });
        Object.keys(manualMinimums).forEach(function(name) {
            var key = name.slice(4);
            next.minimums[key] = shown[key].min;
        });
        followed = (saved.followed || []).filter(function(key) {
            return !manualMinimums['min_' + key] &&
                (followed.indexOf(key) >= 0 || !edits[key] || !edits[key].min);
        });
        storedFollowed = saved.followed || [];
        api.applyState(next, previewMoved ? api.base() : saved.weights);
        if (!previewMoved) {
            appliedRows = null;
            presetRows = storedAsPreset ? baseline : null;
            recompute = false;
        } else if (recomputeSnapshot) {
            recomputeSnapshot = weightSnapshot;
        }
        previewed = null;
        if (criteriaChanged) {
            schedule();
            return;
        }
        held = null;
        answered = query();
        previewed = answered;
        savedQuery = answered;
        failedQuery = null;
        releaseSave(!afterSave);
        setDefaults(saved.defaults || (previews[answered] ? previews[answered].weights
                    : (defaultsByQuery[answered] || defaults)));
        defaultsByQuery[answered] = defaults;
        syncTemporixNote();
        ask(false);
        moved = '';
        setupWriteLive($changes, afterSave ? movedText(shown) : '');
        if (setupChangedMaximums(storedMaximums, restoredMaximums).length || Object.keys(edits).length) {
            edited();
        }
    };

    window.setupWeightsDraft = {
        read: function() {
            return {answered: answered === query(), applied: appliedRows !== null, followed: followed};
        },
        apply: function(draft) {
            answered = draft.answered ? query() : null;
            previewed = null;
            schedule();
            if (draft.applied) {
                appliedRows = setupBlockRows($block);
            }
            followed = storedFollowed.filter(function(key) { return (draft.followed || []).indexOf(key) >= 0; });
            storedFollowed.forEach(function(key) {
                if (followed.indexOf(key) < 0) {
                    manualMinimums['min_' + key] = manualMinimums['min_' + key] || 1;
                }
            });
        }
    };

    $keep.on('click', '#setup-preview-keep-yes', keepEdits);
    $keep.on('click', '#setup-preview-keep-no', function() { recomputeNow(true); });
    $details.on('toggle', placeChanges);
    $block.on('change input', '.wm-input', edited);
    $block.on('change input', '.wm-min-input', function() {
        var key = $(this).closest('.wm-row').attr('data-key');
        var name = 'min_' + key;
        manualMinimums[name] = (manualMinimums[name] || 0) + 1;
        followed = followed.filter(function(kept) { return kept !== key; });
    });
    $form.on('change input', schedule);
    document.addEventListener('click', function(event) {
        var button = event.target && event.target.closest
            && event.target.closest('#button-save, #button-save-and-tailor');
        if (button) {
            saveButton = button.id;
        }
    }, true);
    answered = query();
    previewed = answered;
    savedQuery = answered;
    defaultsByQuery[answered] = defaults;
    syncTemporixNote();
    showSummary();
    if (document.documentElement.classList.contains('fm-modern') && window.matchMedia
            && window.matchMedia('(min-width: 901px)').matches) {
        $details.prop('open', true);
    }
    placeChanges();
});

$(document).ready(function() {
    var $section = $('#setup-recipes');
    var $form = $('#main_form');
    if (!$section.length || !$form.length || typeof aspectLayout === 'undefined'
            || typeof modeLayout === 'undefined') {
        return;
    }
    var $note = $('#setup-recipes-note');
    var $shareStatus = $('#setup-share-status');
    var $shareUrl = $('#setup-share-url');
    var $saved = $('#setup-saved');
    var $savedList = $('#setup-saved-list');
    var $savedStatus = $('#setup-saved-status');
    var $savedName = $('#setup-saved-name');
    var game = $section.attr('data-version') || '';
    var chips = [];
    var active = null;
    var storage = null;

    function aspectBox(aspect) {
        return $(document.getElementById('check_' + aspect));
    }

    function modeBox(mode) {
        return $(document.getElementById('mode_' + mode));
    }

    function describePage() {
        var focus = [];
        $.each(aspectLayout[2].concat(aspectLayout[3]), function(i, aspect) {
            if (aspect !== 'balanced') {
                focus.push(aspect);
            }
        });
        var boxes = [];
        $.each(aspectLayout[0].concat(focus), function(i, aspect) {
            if (aspectBox(aspect).length) {
                boxes.push(aspect);
            }
        });
        var classes = [];
        $('#select-char-class option').each(function() { if (this.value) { classes.push(this.value); } });
        var priorities = [];
        $form.find('input[name="priority"]').each(function() { priorities.push(this.value); });
        var modes = ['general'];
        $.each(modeLayout, function(i, mode) { modes.push(mode[0]); });
        var guards = [];
        $('#guard-percent option').each(function() { guards.push(Number(this.value)); });
        return {game: game, classes: classes, boxes: boxes, focus: focus, priorities: priorities,
                modes: modes, guards: guards, guardDefault: Number($section.attr('data-guard-default'))};
    }

    var page = describePage();
    var $weightsOnly = $('#weights-only');

    function readControls() {
        var focus = [];
        $.each(page.focus, function(i, aspect) {
            if (aspectBox(aspect).prop('checked')) {
                focus.push(aspect);
            }
        });
        return {focus: focus, priority: $form.find('input[name="priority"]:checked').val(),
                mode: $('#play-mode').val(), guard: $('#guard-percent').val(),
                weightsOnly: $weightsOnly.length ? $weightsOnly.prop('checked') : null};
    }

    function tick(aspect, on) {
        var $box = aspectBox(aspect);
        if ($box.length && $box.prop('checked') !== on) {
            $box.prop('checked', on).trigger('change');
        }
    }

    function setPriority(value) {
        var $radio = $form.find('input[name="priority"]').filter(function() { return this.value === value; });
        if ($radio.length && !$radio.prop('checked')) {
            $radio.prop('checked', true).trigger('change');
        }
    }

    function setMode(value) {
        if ($('#play-mode').val() === value) {
            return;
        }
        if (value === 'general') {
            $.each(modeLayout, function(i, mode) {
                var $box = modeBox(mode[0]);
                if ($box.prop('checked')) {
                    $box.prop('checked', false).trigger('change');
                }
            });
        } else {
            modeBox(value).prop('checked', true).trigger('change');
        }
    }

    function setGuard(value) {
        var $select = $('#guard-percent');
        if (String($select.val()) !== String(value) && page.guards.indexOf(Number(value)) !== -1) {
            $select.val(String(value)).trigger('change');
        }
    }

    function setWeightsOnly(on) {
        if ($weightsOnly.length && $weightsOnly.prop('checked') !== on) {
            $weightsOnly.prop('checked', on).trigger('change');
        }
    }

    function setTemporix(on) {
        var $box = $('#temporix-cb');
        if ($box.length && $box.prop('checked') !== on) {
            $box.prop('checked', on).trigger('change');
        }
    }

    function lockItem() {
        return setupShareItem($.trim($form.find('input[name="lock_item"]').val() || ''));
    }

    function setLockItem(item) {
        var $input = $form.find('input[name="lock_item"]');
        if (!$input.length) {
            $input = $('<input type="hidden" name="lock_item">').appendTo($form);
        }
        $input.val(item);
    }

    var formEnv = {
        tick: tick,
        priority: setPriority,
        mode: setMode,
        guard: setGuard,
        weightsOnly: setWeightsOnly,
        clearPanel: function() {
            if (window.SETUP_PANEL) {
                window.SETUP_PANEL.clear();
            }
        },
        setLevel: function(level) { $('#input-char-level').val(level).trigger('change'); },
        setClass: function(name) { $('#select-char-class').val(name).trigger('change'); },
        setTemporix: setTemporix,
        setItem: setLockItem,
        restorePanel: function(edits, now) {
            if (window.SETUP_PANEL) {
                window.SETUP_PANEL.restore(edits, now);
            }
        },
        finished: function() {
            active = null;
            refreshChips();
        }
    };

    function hasElement() {
        return typeof lacksElement === 'function' ? !lacksElement() : true;
    }

    function showNote() {
        setupWriteLive($note, setupRecipeNoteText(setupRecipeNote(active, hasElement())));
    }

    function refreshChips() {
        var current = readControls();
        var found = false;
        $.each(chips, function(i, chip) {
            var on = setupRecipeMatches(chip.target, current);
            chip.$chip.attr('aria-pressed', on ? 'true' : 'false');
            found = found || (on && !!active && active.key === chip.recipe.key);
        });
        if (!found) {
            active = null;
        }
        showNote();
    }

    function applyRecipe(chip) {
        setupFillControls({scope: page.focus, boxes: chip.target.focus, priority: chip.target.priority,
                           mode: chip.target.mode, guard: chip.target.guard, weightsOnly: false}, formEnv);
        active = chip.recipe;
        refreshChips();
        if (!chip.recipe.mule && !hasElement() && typeof flashRed === 'function') {
            flashRed($('#element_title'));
        }
    }

    function collectState(withItem) {
        var controls = readControls();
        var boxes = [];
        $.each(page.boxes, function(i, aspect) {
            if (aspectBox(aspect).prop('checked')) {
                boxes.push(aspect);
            }
        });
        var $temporix = $('#temporix-cb');
        return {game: game, className: $('#select-char-class').val(), level: $.trim($('#input-char-level').val()),
                boxes: boxes, priority: controls.priority, mode: controls.mode, guard: controls.guard,
                weightsOnly: controls.weightsOnly,
                temporix: $temporix.length ? $temporix.prop('checked') : null,
                item: withItem ? lockItem() : null,
                touched: window.SETUP_PANEL ? window.SETUP_PANEL.touched() : []};
    }

    function restoreSetup(state, now) {
        setupRestore(state, now, page, formEnv);
    }

    function shareAddress(fragment) {
        var origin = window.location.origin
            || window.location.protocol + '//' + window.location.host;
        return origin + window.location.pathname + '#' + fragment;
    }

    function selectAddress(address) {
        $shareUrl.val(address).prop('hidden', false);
        var field = $shareUrl.get(0);
        field.focus();
        field.select();
        var copied = false;
        try {
            copied = !!document.execCommand && document.execCommand('copy');
        } catch (error) {
            copied = false;
        }
        setupWriteLive($shareStatus, copied ? gettext('Link copied.') : gettext('Select the link and copy it.'));
    }

    function copyAddress() {
        var fragment = setupShareEncode(collectState(true));
        if (!setupShareFits(fragment)) {
            $shareUrl.prop('hidden', true);
            setupWriteLive($shareStatus, gettext('This setup has too many edited values to save or share. Reset some of them first.'));
            return;
        }
        var address = shareAddress(fragment);
        try {
            window.navigator.clipboard.writeText(address).then(function() {
                $shareUrl.prop('hidden', true);
                setupWriteLive($shareStatus, gettext('Link copied.'));
            }, function() {
                selectAddress(address);
            });
        } catch (error) {
            selectAddress(address);
        }
    }

    function renderSaved(list) {
        $savedList.empty();
        $.each(list, function(i, item) {
            var nameId = 'setup-saved-item-' + i;
            var $row = $('<li></li>');
            $('<span class="input-name setup-saved-label"></span>').attr('id', nameId).text(item.name)
                .appendTo($row);
            $('<button type="button" class="setup-action"></button>').attr({'data-load': item.name, 'aria-describedby': nameId})
                .text(gettext('Load')).appendTo($row);
            $('<button type="button" class="setup-action"></button>').attr({'data-delete': item.name, 'aria-describedby': nameId})
                .text(gettext('Delete')).appendTo($row);
            $row.appendTo($savedList);
        });
        if (!list.length) {
            $('<li class="small-explain setup-saved-empty"></li>').text(gettext('No saved setup yet.'))
                .appendTo($savedList);
        }
    }

    function saveSetup() {
        var put = setupSavedPut(setupSavedRead(storage, game), $savedName.val(), setupShareEncode(collectState(false)));
        if (put.result === 'blank') {
            setupWriteLive($savedStatus, gettext('Give the setup a name first.'));
        } else if (put.result === 'long') {
            setupWriteLive($savedStatus, gettext('This setup has too many edited values to save or share. Reset some of them first.'));
        } else if (put.result === 'full') {
            setupWriteLive($savedStatus, interpolate(
                gettext('You can keep up to %s setups. Delete one to save another.'), [SETUP_RECIPES.savedLimit]));
        } else if (!setupSavedWrite(storage, game, put.list)) {
            setupWriteLive($savedStatus, gettext('Your browser did not let this page save the setup.'));
        } else {
            renderSaved(put.list);
            $savedName.val('');
            setupWriteLive($savedStatus, gettext('Setup saved.'));
        }
    }

    function loadSetup(name) {
        var item = setupSavedFind(setupSavedRead(storage, game), name);
        var state = item ? setupShareParse(item.fragment, page) : null;
        if (!state) {
            setupWriteLive($savedStatus, gettext('This setup could not be loaded.'));
            return;
        }
        restoreSetup(state, true);
        setupWriteLive($savedStatus, gettext('Setup loaded.'));
    }

    function deleteSetup(name) {
        var list = setupSavedDrop(setupSavedRead(storage, game), name);
        var written = setupSavedWrite(storage, game, list);
        renderSaved(setupSavedRead(storage, game));
        setupWriteLive($savedStatus, written ? gettext('Setup deleted.')
                                             : gettext('Your browser did not let this page delete the setup.'));
    }

    function restoreFromAddress(now) {
        var state = setupShareParse(window.location.hash, page);
        if (state) {
            restoreSetup(state, now);
        }
    }

    $section.find('.setup-chip').each(function() {
        var $chip = $(this);
        var recipe = setupRecipeFromData({key: $chip.attr('data-recipe'), focus: $chip.attr('data-focus'),
                                          priority: $chip.attr('data-priority'), mode: $chip.attr('data-mode'),
                                          guard: $chip.attr('data-guard'), mule: $chip.attr('data-mule')});
        chips.push({$chip: $chip, recipe: recipe, target: setupRecipeTarget(recipe, page)});
    });
    $.each(chips, function(i, chip) {
        chip.$chip.on('click', function() { applyRecipe(chip); });
    });
    $('#setup-share-copy').on('click', copyAddress);
    $form.on('change', refreshChips);
    $(window).on('hashchange', function() { restoreFromAddress(true); });

    storage = setupOpenStorage(window);
    if (storage) {
        renderSaved(setupSavedRead(storage, game));
        $('#setup-saved-save').on('click', saveSetup);
        $savedName.on('keydown', function(event) {
            if (event.which === 13) {
                event.preventDefault();
                saveSetup();
            }
        });
        $savedList.on('click', '[data-load]', function() { loadSetup($(this).attr('data-load')); });
        $savedList.on('click', '[data-delete]', function() { deleteSetup($(this).attr('data-delete')); });
        $saved.prop('hidden', false);
    }

    restoreFromAddress(false);
    refreshChips();
    $section.prop('hidden', false);
});

$(document).ready(function() {
    var $section = $('#setup-more');
    var source = document.getElementById('setup-more-table');
    if (!$section.length || !source) {
        return;
    }
    var table = JSON.parse(source.textContent);
    var editing = $section.is('[data-edit]');
    var $badge = $('#setup-more-badge');
    var $level = $('#input-char-level');
    var shownLevel = Number($section.attr('data-level'));
    var baseline = null;
    var sent = null;
    var pendingDofus = new Set();
    var markedDofus = [];
    var pendingGroups = [];
    var kept = {};
    var touched = {};
    var $wisdom = $(document.getElementById('check_wis'));
    var $cawwot = $('#setup-more-cawwot');
    var names = [];
    $.each(table.groups, function(i, group) {
        names = names.concat(group[1]);
    });

    function field(name) {
        return $section.find('[name="' + name + '"]');
    }

    function read() {
        var values = {};
        $.each(names, function(i, name) {
            var value = null;
            field(name).each(function() {
                if (this.disabled) {
                    return;
                }
                if (this.type === 'radio' || this.type === 'checkbox') {
                    if (this.checked) {
                        value = this.value;
                    }
                } else {
                    value = this.value;
                }
            });
            values[name] = value;
        });
        return values;
    }

    function write(values) {
        $.each(values, function(name, value) {
            field(name).each(function() {
                if (this.type === 'radio') {
                    this.checked = this.value === value;
                } else if (this.type === 'checkbox') {
                    this.checked = value !== null && value !== undefined;
                } else {
                    this.value = value === null || value === undefined ? '' : value;
                    if (this.tagName === 'SELECT' && this.selectedIndex < 0) {
                        this.selectedIndex = 0;
                    }
                }
            });
        });
    }

    function shownValues(values) {
        var shown = {};
        $.each(names, function(i, name) {
            var value = values[name] === undefined ? null : values[name];
            if (setupMoreOwn(table.levels, name) && table.levels[name] > shownLevel) {
                value = null;
            }
            var select = field(name).filter('select')[0];
            if (select && value === null && select.options.length) {
                value = select.options[0].value;
            }
            shown[name] = value;
        });
        return shown;
    }

    function currentLevel() {
        var text = $.trim($level.val());
        if (!/^[0-9]{1,3}$/.test(text) || Number(text) < SETUP_PREVIEW.minLevel
                || Number(text) > SETUP_PREVIEW.maxLevel) {
            return null;
        }
        return Number(text);
    }

    function markUsable(level) {
        $.each(table.levels, function(key, needed) {
            var $box = field(key);
            var tooHigh = needed > level;
            $box.prop('disabled', tooHigh);
            $box.closest('.setup-more-box, .setup-more-passive').toggleClass('setup-more-too-high', tooHigh);
        });
    }

    function changedGroups(values) {
        var groups = setupMoreChanged(table.groups, baseline || setupMoreDefaults(table, shownLevel), values);
        return Array.from(new Set(groups.concat(pendingGroups)));
    }

    function showChanges() {
        var values = read();
        var groups = changedGroups(values);
        $section.find('input.setup-more-group').remove();
        $.each(groups, function(i, group) {
            $('<input type="hidden" class="setup-more-group">').attr({name: 'setup_options', value: group})
                .appendTo($section);
        });
        if (editing && baseline) {
            var changes = setupMoreDofusChanges(setupMoreDofusKeys(table), baseline, values, pendingDofus);
            markedDofus = changes.add.concat(changes.remove);
            $.each([['dofus_add', changes.add], ['dofus_remove', changes.remove]], function(i, field) {
                $.each(field[1], function(j, key) {
                    $('<input type="hidden" class="setup-more-group">').attr({name: field[0], value: key})
                        .appendTo($section);
                });
            });
        }
        $badge.text(groups.length ? setupPreviewBadge(groups.length) : '').prop('hidden', !groups.length);
    }

    function follow() {
        var level = currentLevel();
        if (level === null || level === shownLevel) {
            return;
        }
        var moved = setupMoreFollow(table, shownLevel, level, read(), kept, touched);
        kept = moved.kept;
        shownLevel = level;
        markUsable(level);
        write(moved.values);
        showChanges();
    }

    function showCawwot() {
        $cawwot.prop('hidden', !$wisdom.prop('checked'));
    }

    function pending() {
        if (editing && typeof setChangesPendingStateEngine === 'function') {
            setChangesPendingStateEngine(true);
        }
    }

    $section.on('click', '[data-check]', function() {
        var on = $(this).attr('data-check') === 'true';
        $section.find('.setup-more-grid input[type="checkbox"]').each(function() {
            if (!this.disabled) {
                this.checked = on;
                touched[this.name] = true;
            }
        });
        showChanges();
        pending();
    });
    $section.on('change input', function(event) {
        if (event.target.name) {
            touched[event.target.name] = true;
        }
        showChanges();
        pending();
    });
    markUsable(shownLevel);
    if (editing) {
        baseline = read();
        window.setupMoreSending = function() {
            sent = read();
            pendingGroups = changedGroups(sent);
            pendingDofus = new Set(markedDofus);
        };
        window.setupMoreDofusRestore = function(saved) {
            pendingDofus.clear();
            pendingGroups = pendingGroups.filter(function(group) { return group !== 'dofus'; });
            var shown = shownValues(saved.values);
            var dofus = {};
            setupMoreDofusKeys(table).forEach(function(key) {
                dofus[key] = shown[key];
            });
            write(dofus);
            var now = read();
            $.each(dofus, function(key) {
                baseline[key] = now[key];
            });
            $section.find('.advanced-options-chosen').text(saved.summary);
            showChanges();
        };
        window.setupMoreRestore = function(saved, afterSave) {
            pendingDofus.clear();
            pendingGroups = [];
            var current = read();
            var edited = afterSave && sent ? setupChangedFields(sent, current) : [];
            sent = null;
            shownLevel = saved.level;
            markUsable(shownLevel);
            write(saved.values);
            baseline = read();
            var changes = {};
            edited.forEach(function(name) { changes[name] = current[name]; });
            write(changes);
            $section.find('.advanced-options-chosen').text(saved.summary);
            showChanges();
            if (edited.length) {
                pending();
            }
        };
        showChanges();
        return;
    }
    touched = setupMoreProfileTouched(table);
    $level.on('change', follow);
    $section.closest('form').on('change', showCawwot);
    follow();
    showChanges();
    showCawwot();
});

$(document).ready(function() {
    var root = document.getElementById('characteristics');
    var source = document.getElementById('characteristics-data');
    if (!root || !source) {
        return;
    }
    var $root = $(root);
    var data = JSON.parse(source.textContent);
    var editing = $root.is('[data-edit]');
    var $level = $('#input-char-level');
    var $class = $('#select-char-class');
    var $badge = $root.find('.setup-more-badge');
    var baseline = null;
    var sent = null;
    var settled = null;
    var scrollsTyped = false;
    var pendingFields = [];

    function field(name) {
        return $root.find('[name="' + name + '"]');
    }

    function byId(id) {
        return $(document.getElementById(id));
    }

    function distributionBox() {
        return editing ? field('choose_stats') : $('#setup-more').find('input[name="choose_stats"]');
    }

    function distributed() {
        var box = distributionBox();
        return box.length ? box.prop('checked') : true;
    }

    function level() {
        return baseStatsLevel($level.val());
    }

    function cap() {
        return baseStatsCap(data.scroll_caps, level());
    }

    function caps() {
        return data.caps[$class.val()] || data.default_caps;
    }

    function read() {
        var values = {};
        $.each(BASE_STATS, function(i, stat) {
            values['scrolled_' + stat] = baseStatsWhole(field('scrolled_' + stat).val());
            values['points_' + stat] = baseStatsWhole(field('points_' + stat).val());
            values['point_cap_' + stat] = baseStatsPointCap(field('point_cap_' + stat).val());
        });
        values.choose_stats = distributed();
        return values;
    }

    function write(values) {
        $.each(BASE_STATS, function(i, stat) {
            $.each(['scrolled_', 'points_'], function(j, prefix) {
                var $input = field(prefix + stat);
                if ($input.val() !== String(values[prefix + stat])) {
                    $input.val(values[prefix + stat]);
                }
            });
        });
        if (editing) {
            field('choose_stats').prop('checked', !!values.choose_stats);
            $.each(BASE_STATS, function(i, stat) {
                var $cap = field('point_cap_' + stat);
                var cap = values['point_cap_' + stat] || '';
                if (baseStatsPointCap($cap.val()) !== cap) {
                    $cap.val(cap);
                }
            });
        }
    }

    function budgeted() {
        return $.extend(read(), {level: level(), char_class: $class.val()});
    }

    function over() {
        return distributed() ? 0 : Math.max(0, -baseStatsLeft(read(), caps(), level(), false, data.per_level));
    }

    window.setupBaseOverspent = function() {
        if (!baseStatsRefused(over(), editing, settled, budgeted())) {
            return false;
        }
        root.open = true;
        document.getElementById('base-stats-error-msg').scrollIntoView({block: 'center'});
        return true;
    };

    function showChanges() {
        $root.find('input.base-stats-group').remove();
        var groups = [];
        var rows = [];
        if (editing) {
            groups = baseline ? baseStatsGroups(baseline, read()) : [];
            rows = baseline ? baseStatsRows(baseline, read()) : [];
        } else if (!distributed() && baseStatsRows(baseStatsCreationValues(creationScroll()), read()).length) {
            groups = ['table'];
        }
        $.each(groups, function(i, group) {
            $('<input type="hidden" class="base-stats-group">').attr({name: 'setup_base_stats', value: group})
                .appendTo($root);
        });
        $.each(rows, function(i, stat) {
            $('<input type="hidden" class="base-stats-group">').attr({name: 'setup_base_stats_row', value: stat})
                .appendTo($root);
        });
        if (editing) {
            $badge.text(groups.length ? setupPreviewBadge(groups.length) : '').prop('hidden', !groups.length);
        }
    }

    function pointText(value) {
        if (Number.isInteger(value)) { return String(value); }
        var language = document.documentElement && document.documentElement.lang || 'en';
        return value.toLocaleString(language, {useGrouping: false});
    }

    function refresh() {
        var values = read();
        var statCaps = caps();
        var left = baseStatsLeft(values, statCaps, level(), data.push, data.per_level);
        byId('points').text(pointText(left));
        var excess = over();
        var $over = byId('base-stats-error-msg');
        $over.text(excess ? String($over.attr('data-over') || '').replace('{points}', pointText(excess)) : '');
        $.each(BASE_STATS, function(i, stat) {
            byId('total_' + stat).text(values['scrolled_' + stat] + values['points_' + stat]);
            field('scrolled_' + stat).attr('max', cap());
            field('points_' + stat).prop('readonly', values.choose_stats);
            var put = baseStatsPutPoints(statCaps[stat], values['scrolled_' + stat],
                                         values['points_' + stat], left, data.push);
            byId('button-put-points-' + stat).prop('disabled', values.choose_stats || put === null);
        });
        $root.find('.base-stats-cap').text(cap());
        $root.find('.base-stats-point-caps').prop('hidden', !values.choose_stats);
        showChanges();
    }

    function clampAll() {
        write(baseStatsClamped(read(), cap(), data.total));
    }

    function pending() {
        if (editing && typeof setChangesPendingStateEngine === 'function') {
            setChangesPendingStateEngine(true);
        }
    }

    function creationScroll() {
        var kind = $('#setup-more').find('input[name="scrolling"]:checked').val() || 'fully';
        return kind === 'hundred' ? Math.min(data.hundred, cap()) : (kind === 'clean' ? 0 : cap());
    }

    function followCreation(event) {
        if (event && event.target.name === 'scrolling') {
            scrollsTyped = false;
        }
        if (!scrollsTyped) {
            write(baseStatsScrolled(read(), 'fully', creationScroll(), data.hundred));
        }
        var hide = distributed();
        if (root.hidden !== hide) {
            root.hidden = hide;
            if (!hide) {
                root.open = true;
            }
        }
        refresh();
    }

    $root.on('input', 'input.scrolled_input, input.points_input', refresh);
    $root.on('input', 'input[name^="point_cap_"]', refresh);
    $root.on('change', 'input[name^="point_cap_"]', function() {
        var normal = baseStatsPointCap(this.value);
        if (this.value !== normal) {
            this.value = normal;
        }
        refresh();
        pending();
    });
    $root.on('change', 'input.scrolled_input, input.points_input', function() {
        if ($(this).hasClass('scrolled_input')) {
            scrollsTyped = true;
        }
        clampAll();
        refresh();
        pending();
    });
    $root.on('click', '.put-points-button', function() {
        var stat = this.id.replace('button-put-points-', '');
        var values = read();
        var left = baseStatsLeft(values, caps(), level(), data.push, data.per_level);
        var put = baseStatsPutPoints(caps()[stat], values['scrolled_' + stat], values['points_' + stat],
                                     left, data.push);
        if (put !== null) {
            field('points_' + stat).val(put);
            clampAll();
            refresh();
            pending();
        }
    });
    $root.on('click', '[data-scroll]', function() {
        scrollsTyped = true;
        write(baseStatsScrolled(read(), this.getAttribute('data-scroll'), cap(), data.hundred));
        clampAll();
        refresh();
        pending();
    });
    $level.on('input', refresh);
    $level.on('change', function() {
        clampAll();
        refresh();
    });
    $class.on('change', refresh);
    write(data.values);
    if (editing) {
        field('choose_stats').on('change', function() {
            refresh();
            pending();
        });
        baseline = read();
        settled = budgeted();
        window.setupBaseSending = function() {
            sent = read();
            pendingFields = setupChangedFields(baseline, sent, pendingFields);
            return pendingFields.map(function(name) { return '&setup_base_field=' + name; }).join('');
        };
        window.setupBaseRestore = function(saved, afterSave, state) {
            var current = read();
            var kept = afterSave && sent ? setupChangedFields(sent, current) : [];
            sent = null;
            if (afterSave) {
                settled = $.extend({}, saved.values, {
                    level: state ? baseStatsLevel(state.char_level) : level(),
                    char_class: state ? state.char_class : $class.val()
                });
            }
            pendingFields = [];
            baseline = $.extend({}, saved.values);
            var values = $.extend({}, saved.values);
            kept.forEach(function(name) { values[name] = current[name]; });
            write(values);
            $root.find('.base-stats-chosen').text(saved.summary);
            refresh();
            if (kept.length) {
                pending();
            }
        };
        refresh();
        return;
    }
    $level.on('change', followCreation);
    $('#setup-more').on('change', 'input[name="scrolling"], input[name="choose_stats"]', followCreation);
    followCreation();
});

function lockSlotChanges(baseline, current, pending) {
    return Object.keys(current).filter(function(slot) {
        return (pending && pending.has(slot)) || String(baseline[slot] || '') !== String(current[slot] || '');
    });
}

function lockOverrideFlat(overrides) {
    var flat = {};
    Object.keys(overrides || {}).forEach(function(item) {
        Object.keys(overrides[item] || {}).forEach(function(stat) {
            flat[item + ':' + stat] = String(overrides[item][stat]);
        });
    });
    return flat;
}

function lockOverrideCopy(overrides) {
    return JSON.parse(JSON.stringify(overrides || {}));
}

function lockOverrideSame(stored, key, value) {
    var flat = lockOverrideFlat(stored);
    return value === '' ? !(key in flat) : flat[key] === String(value);
}

function lockOverrideLines(edits) {
    return Object.keys(edits).sort().map(function(key) {
        return key + ':' + String(edits[key]);
    });
}

function lockOverrideRebase(stored, edits) {
    var kept = {};
    Object.keys(edits).forEach(function(key) {
        if (!lockOverrideSame(stored, key, edits[key])) {
            kept[key] = edits[key];
        }
    });
    return kept;
}

function lockOverridesDuringSave(storedThen, sentEdits, edits) {
    var during = {};
    var before = lockOverrideFlat(storedThen);
    Object.keys(edits).forEach(function(key) {
        if (!(key in sentEdits) || String(sentEdits[key]) !== String(edits[key])) {
            during[key] = edits[key];
        }
    });
    Object.keys(sentEdits).forEach(function(key) {
        if (!(key in edits)) {
            during[key] = key in before ? before[key] : '';
        }
    });
    return during;
}

function sexMarker(baseline, shown) {
    return shown === null || shown === undefined || String(shown) === String(baseline) ? null : String(shown);
}

function sexField(initial, view) {
    var baseline = String(initial);
    var sent = null;
    var pending = false;

    function show() {
        var marker = sexMarker(pending ? null : baseline, view.shown());
        view.marker(marker);
        return marker;
    }

    show();
    return {
        changed: show,
        sending: function() {
            sent = view.shown();
            pending = pending || sexMarker(baseline, sent) !== null;
            return show();
        },
        restore: function(saved, afterSave) {
            var shown = view.shown();
            baseline = String(saved);
            pending = false;
            if (!afterSave || sent === null || String(shown) === String(sent)) {
                view.show(baseline);
            }
            sent = null;
            return show();
        }
    };
}

function setupSaveThenTailor(answer, showSaved, tailor) {
    showSaved(answer);
    if (!lockRefused(answer && answer.locks)) {
        tailor();
        return true;
    }
    return false;
}

function lockRefused(saved) {
    var notes = (saved && saved.notes) || {};
    return Object.keys(notes).some(function(slot) {
        return !notes[slot].locked;
    });
}

function lockSection(data, view) {
    var slots = data.slots;
    var pieces = {};
    var baseline = {};
    var sent = null;
    var pendingSlots = new Set();
    var stored = lockOverrideCopy(data.state.overrides);
    var edits = {};
    var sentEdits = null;
    var storedThen = null;

    function idOf(piece) {
        if (!piece) {
            return '';
        }
        return String(piece.id) + (piece.dracorune ? '|' + piece.dracorune : (piece.plain_copy ? '|' : ''));
    }

    function ids() {
        var now = {};
        slots.forEach(function(slot) {
            now[slot] = idOf(pieces[slot]);
        });
        return now;
    }

    function marked() {
        var now = ids();
        var changed = lockSlotChanges(baseline, now, pendingSlots);
        return {slots: changed.map(function(slot) { return [slot, now[slot]]; }),
                overrides: lockOverrideLines(edits)};
    }

    function show() {
        var now = marked();
        var items = {};
        now.overrides.forEach(function(line) {
            items[line.split(':')[0]] = true;
        });
        view.markers(now);
        view.badge(now.slots.length + Object.keys(items).length);
        return now;
    }

    function put(slot, piece) {
        pieces[slot] = piece || null;
        view.cell(slot, pieces[slot]);
    }

    function changed() {
        show();
        view.pending();
    }

    slots.forEach(function(slot) {
        put(slot, data.state.pieces[slot]);
    });
    view.notes(data.state.notes || {});
    baseline = ids();
    show();

    return {
        pick: function(slot, piece) {
            put(slot, piece);
            view.note(slot, null);
            changed();
        },
        unlock: function(slot) {
            put(slot, null);
            view.note(slot, null);
            changed();
        },
        piece: function(slot) {
            return pieces[slot];
        },
        overrideOf: function(item, stat) {
            var key = String(item) + ':' + String(stat);
            if (key in edits) {
                return edits[key] === '' ? undefined : edits[key];
            }
            var per = stored[String(item)];
            return per && String(stat) in per ? per[String(stat)] : undefined;
        },
        override: function(item, stat, value) {
            var key = String(item) + ':' + String(stat);
            value = value === null || value === undefined ? '' : value;
            if (lockOverrideSame(stored, key, value)) {
                if (sentEdits && key in sentEdits) {
                    edits[key] = String(value);
                } else {
                    delete edits[key];
                }
            } else {
                edits[key] = value;
            }
            changed();
        },
        sending: function() {
            sent = ids();
            lockSlotChanges(baseline, sent).forEach(function(slot) { pendingSlots.add(slot); });
            sentEdits = lockOverrideCopy(edits);
            storedThen = lockOverrideCopy(stored);
        },
        restore: function(saved, afterSave, reset) {
            var during = reset ? lockSlotChanges(baseline, ids())
                : afterSave && sent !== null ? lockSlotChanges(sent, ids()) : [];
            var editsDuring = afterSave && sentEdits !== null
                ? lockOverridesDuringSave(storedThen, sentEdits, edits) : {};
            if (reset) {
                var removed = slots.filter(function(slot) {
                    return baseline[slot] && !saved.pieces[slot] && during.indexOf(slot) < 0;
                }).map(function(slot) { return baseline[slot].split('|')[0]; });
                Object.keys(edits).forEach(function(key) {
                    if (removed.indexOf(key.split(':')[0]) < 0) {
                        editsDuring[key] = edits[key];
                    }
                });
            } else {
                sent = null;
                pendingSlots.clear();
                sentEdits = null;
                storedThen = null;
            }
            var notes = {};
            slots.forEach(function(slot) {
                if (during.indexOf(slot) < 0) {
                    put(slot, saved.pieces[slot]);
                    if (saved.notes && saved.notes[slot]) {
                        notes[slot] = saved.notes[slot];
                    }
                }
                baseline[slot] = idOf(saved.pieces[slot]);
            });
            stored = lockOverrideCopy(saved.overrides);
            edits = lockOverrideRebase(stored, editsDuring);
            view.overrides();
            view.notes(notes);
            view.summary(saved.summary);
            view.lifted(afterSave ? saved.lifted || '' : '');
            var now = show();
            if (now.slots.length || now.overrides.length) {
                view.pending();
            }
            return now;
        },
        marked: marked,
        draft: function() {
            var now = ids();
            return {slots: lockSlotChanges(baseline, now).map(function(slot) {
                        return [slot, baseline[slot], pieces[slot] || null];
                    }),
                    overrides: lockOverrideCopy(edits)};
        },
        applyDraft: function(draft) {
            (draft.slots || []).forEach(function(entry) {
                if (slots.indexOf(entry[0]) >= 0 && String(baseline[entry[0]] || '').split('|')[0] === String(entry[1] || '').split('|')[0]) {
                    put(entry[0], entry[2]);
                    view.note(entry[0], null);
                }
            });
            Object.keys(draft.overrides || {}).forEach(function(key) {
                if (lockOverrideSame(stored, key, draft.overrides[key])) {
                    delete edits[key];
                } else {
                    edits[key] = draft.overrides[key];
                }
            });
            view.overrides();
            changed();
        }
    };
}

$(document).ready(function() {
    var root = document.getElementById('locks');
    var source = document.getElementById('locks-data');
    if (!root || !source) {
        return;
    }
    var $root = $(root);
    var data = JSON.parse(source.textContent);
    var charId = root.getAttribute('data-char');
    var detailsUrl = root.getAttribute('data-details-url');
    var pendingPicks = {};
    if (typeof window.apiBase === 'undefined') {
        window.apiBase = root.getAttribute('data-api-base') || '';
    }
    window.popupDracoruneSlots = data.dracorune_slots || [];
    window.popupDracoruneLocks = true;
    if (typeof usePopupSwapAccount === 'function') {
        usePopupSwapAccount(data.swap_account || null);
    }

    function byId(id) {
        return $(document.getElementById(id));
    }

    function pending() {
        if (typeof setChangesPendingStateEngine === 'function') {
            setChangesPendingStateEngine(true);
        }
    }

    function noteLine(slot) {
        var line = byId('lock-note-' + slot);
        if (!line.length) {
            line = $("<div class='red-text lock-note'></div>").attr('id', 'lock-note-' + slot);
            byId(slot + '-name').after(line);
        }
        return line;
    }

    var view = {
        cell: function(slot, piece) {
            byId('item-id-' + slot).val(piece ? piece.id : '');
            byId(slot + '-name').text(piece ? piece.name : '');
            if (piece && piece.dracorune_label) {
                byId(slot + '-name').append($('<br>'), $('<span class="small-explain"></span>').text(piece.dracorune_label));
            }
            $.each((piece && piece.addition_labels) || [], function(i, label) {
                byId(slot + '-name').append($('<br>'), $('<span class="small-explain"></span>').text(label));
            });
            byId('item-level-' + slot).text(piece && piece.level !== null && piece.level !== undefined
                                            ? gettext("Lvl.") + " " + piece.level : '');
            byId('item-picture-' + slot).attr('src', (piece && piece.file) || data.images[slot]);
            byId('button-remove-' + slot).toggle(!!piece);
            byId('button-add-' + slot).toggle(!piece);
            byId('td-' + slot).attr('align', piece ? 'left' : 'center');
            byId('stat-override-toggle-' + slot).toggle(!!piece);
            var panel = byId('stat-override-section-' + slot);
            if (!piece || String(panel.data('item')) !== String(piece.id)) {
                panel.hide().empty().removeData('item');
            }
        },
        note: function(slot, note) {
            var line = noteLine(slot);
            line.text(note ? note.text : '').toggle(!!note);
        },
        notes: function(notes) {
            $.each(data.slots, function(i, slot) {
                view.note(slot, notes[slot] || null);
            });
        },
        summary: function(text) {
            $root.find('.lock-items-chosen').text(text);
        },
        lifted: function(text) {
            byId('locks-lifted').text(text).prop('hidden', !text);
        },
        markers: function(now) {
            $root.find('input.lock-items-marker').remove();
            function add(name, value) {
                $('<input type="hidden" class="lock-items-marker">').attr({name: name, value: value}).appendTo($root);
            }
            if (now.slots.length) {
                add('setup_locks', 'slots');
                $.each(now.slots, function(i, pair) {
                    add('setup_locks_slot', pair[0]);
                    add('lock_' + pair[0], pair[1]);
                });
            }
            if (now.overrides.length) {
                add('setup_locks', 'overrides');
                $.each(now.overrides, function(i, line) {
                    add('setup_locks_override', line);
                });
            }
        },
        badge: function(count) {
            byId('locks-badge').text(count ? setupPreviewBadge(count) : '').prop('hidden', !count);
        },
        overrides: function() {
            $root.find('.lock-override-row').each(function() {
                var refresh = $(this).data('refresh');
                if (refresh) {
                    refresh();
                }
            });
        },
        pending: pending
    };

    var section = lockSection(data, view);

    function loaderImage() {
        var loader = data.loader;
        if (loader && typeof loader === 'object') {
            return loader[typeof fmAutoTheme === 'function' ? fmAutoTheme() : 'lighttheme'];
        }
        return loader;
    }

    function closePicker() {
        if (byId('popUpDiv').is(':visible')) {
            popupSwitch(window.pageYOffset + 10);
        }
    }

    function renderOverrides(slot, itemId, info) {
        var panel = byId('stat-override-section-' + slot);
        panel.empty();
        $.each(info.stats || [], function(i, stat) {
            var row = $("<label class='lock-override-row'></label>");
            var name = $("<span class='lock-override-name'></span>").text(stat.name);
            var input = $("<input type='number' class='lock-override-input white-pretty-input'>");
            function refresh() {
                var shown = section.overrideOf(itemId, stat.stat_id);
                input.val(shown !== undefined ? shown : stat.value);
                row.toggleClass('lock-override-changed', shown !== undefined);
            }
            row.data('refresh', refresh);
            refresh();
            input.on('change', function() {
                var text = $.trim(input.val());
                var number = parseInt(text, 10);
                if (text !== '' && (isNaN(number) || Math.abs(number) > data.max_stat_value)) {
                    var kept = section.overrideOf(itemId, stat.stat_id);
                    input.val(kept !== undefined ? kept : stat.value);
                    return;
                }
                var most = (info.limits || {})[String(stat.stat_id)];
                var refused = text !== '' && most !== undefined && number > most
                    && number !== section.overrideOf(itemId, stat.stat_id);
                byId('locks-lifted').text(refused ? info.limit_text.replace('{name}', stat.name).replace('{max}', most) : '')
                    .prop('hidden', !refused);
                if (refused) {
                    refresh();
                    return;
                }
                var cleared = text === '' || number === stat.value;
                if (cleared) {
                    input.val(stat.value);
                }
                section.override(itemId, stat.stat_id, cleared ? '' : number);
                row.toggleClass('lock-override-changed', !cleared);
            });
            row.append(name).append(input);
            panel.append(row);
        });
    }

    $.each(data.slots, function(i, slot) {
        byId('button-add-' + slot).on('click', function(event) {
            event.stopPropagation();
            clearSwitchDiv('', loaderImage());
            populateSwitchDivInitial(slot, 1, null, charId, "", function(itemId, pickedSlot, pickedChar, dracorune, row) {
                closePicker();
                var pick = {};
                pendingPicks[slot] = pick;
                $.post(detailsUrl, {item: itemId}, function(info) {
                    if (pendingPicks[slot] === pick && info && info.id !== undefined) {
                        section.pick(slot, {id: info.id, name: info.name, level: info.level, file: info.file,
                                            dracorune: dracorune || null,
                                            plain_copy: !dracorune && popupDracoruneVariantsOn(slot, true),
                                            dracorune_label: dracorune && row ? row.dracorune_label || null : null});
                    }
                });
            }, false);
            popupSwitch(window.pageYOffset + 10);
        });
        byId('button-remove-' + slot).on('click', function() {
            var focused = document.activeElement === this;
            delete pendingPicks[slot];
            section.unlock(slot);
            if (focused) byId('button-add-' + slot).trigger('focus');
        });
        byId('stat-override-link-' + slot).on('click', function(event) {
            event.preventDefault();
            var panel = byId('stat-override-section-' + slot);
            var piece = section.piece(slot);
            if (!piece || panel.is(':visible')) {
                panel.hide();
                return;
            }
            $.post(detailsUrl, {item: piece.id}, function(info) {
                if (section.piece(slot) && String(section.piece(slot).id) === String(piece.id)) {
                    renderOverrides(slot, piece.id, info);
                    panel.data('item', piece.id).show();
                }
            });
        });
    });
    $('.cancel-popup').on('click', closePicker);
    byId('blanket').on('click', closePicker);
    function shownSex() {
        var shown = $("input[name='char_gender']:checked").val();
        return shown === undefined ? null : shown;
    }

    var sex = sexField(typeof initialState === 'object' && initialState ? initialState.gender : 0, {
        shown: shownSex,
        show: function(value) {
            $("input[name='char_gender']").filter(function() {
                return this.value === String(value);
            }).prop('checked', true);
        },
        marker: function(value) {
            $('#main_form input.sex-marker').remove();
            if (value !== null) {
                $('<input type="hidden" class="sex-marker" name="gender">').val(value).appendTo($('.setup-sex'));
            }
        }
    });
    $("input[name='char_gender']").on('change', function() {
        sex.changed();
    });

    window.popupGender = shownSex;
    window.setupSexRestore = function(saved, afterSave) {
        if (sex.restore(saved, afterSave) !== null && afterSave) {
            pending();
        }
    };
    window.setupLocksDraft = {read: section.draft, apply: section.applyDraft};
    window.setupLocksSending = function() {
        section.sending();
        sex.sending();
    };
    window.setupLocksRestore = function(saved, afterSave, reset) {
        if (!afterSave && !reset) {
            pendingPicks = {};
        }
        section.restore(saved, afterSave, reset);
        if (afterSave && lockRefused(saved)) {
            root.open = true;
            root.scrollIntoView({block: 'start'});
        }
    };
    window.setupLocksRefused = function(state) {
        return lockRefused(state && state.locks);
    };
});

function forbidChanges(baseline, current, boxed, pending) {
    pending = pending || new Set();
    var before = new Set(baseline);
    var after = new Set(current);
    var add = current.filter(function(id) { return (!before.has(id) || pending.has(id)) && !boxed(id); });
    pending.forEach(function(id) { before.add(id); });
    return {add: add, remove: Array.from(before).filter(function(id) { return !after.has(id) && !boxed(id); })};
}

function forbidBoxOwns(box) {
    return !!box && !box.disabled;
}

function forbidCopy(list) {
    return JSON.parse(JSON.stringify(list || []));
}

function forbidIndex(list, field, value) {
    for (var i = 0; i < list.length; i++) {
        if (String(list[i][field]) === String(value)) {
            return i;
        }
    }
    return -1;
}

function forbidEdits(before, after, field) {
    return {
        added: after.filter(function(entry) { return forbidIndex(before, field, entry[field]) < 0; }),
        removed: before.filter(function(entry) { return forbidIndex(after, field, entry[field]) < 0; })
    };
}

function forbidSection(data, view) {
    var items = [];
    var resources = [];
    var baseline = {items: [], resources: []};
    var pendingItems = new Set();
    var pendingResources = new Set();
    var markers;
    var sent = null;

    function ids(list, field) {
        return list.map(function(entry) { return String(entry[field]); });
    }

    function boxed(id) {
        return view.boxed(String(id));
    }

    function marked() {
        var pieces = forbidChanges(baseline.items, ids(items, 'id'), boxed, pendingItems);
        var bans = forbidChanges(baseline.resources, ids(resources, 'key'), function() { return false; },
                                 pendingResources);
        return {add: pieces.add, remove: pieces.remove, resourceAdd: bans.add, resourceRemove: bans.remove};
    }

    function show() {
        var now = marked();
        markers = now;
        view.markers(now);
        view.badge(now.add.length + now.remove.length + now.resourceAdd.length + now.resourceRemove.length);
        return now;
    }

    function drawn() {
        view.total('');
        view.draw(items, resources);
        return show();
    }

    function changed() {
        drawn();
        view.pending();
    }

    function load(state) {
        items = forbidCopy(state.items);
        resources = forbidCopy(state.resources);
        baseline = {items: ids(items, 'id'), resources: ids(resources, 'key')};
        view.draw(items, resources);
        view.total(state.total_text || '');
    }

    load(data.state);
    view.notes([]);
    show();

    return {
        draft: function() {
            var now = marked();
            return {add: items.filter(function(entry) { return now.add.indexOf(String(entry.id)) >= 0; }),
                    remove: now.remove,
                    resourceAdd: resources.filter(function(entry) {
                        return now.resourceAdd.indexOf(String(entry.key)) >= 0;
                    }),
                    resourceRemove: now.resourceRemove};
        },
        applyDraft: function(draft) {
            (draft.add || []).forEach(function(entry) {
                if (entry && entry.type && forbidIndex(items, 'id', entry.id) < 0) {
                    items.push({id: entry.id, name: entry.name, type: entry.type});
                    view.box(String(entry.id), true);
                }
            });
            (draft.remove || []).forEach(function(id) {
                var i = forbidIndex(items, 'id', id);
                if (i >= 0) {
                    items.splice(i, 1);
                    view.box(String(id), false);
                }
            });
            (draft.resourceRemove || []).forEach(function(key) {
                var i = forbidIndex(resources, 'key', key);
                if (i >= 0) {
                    resources.splice(i, 1);
                }
            });
            (draft.resourceAdd || []).forEach(function(entry) {
                if (entry && forbidIndex(resources, 'key', entry.key) < 0 && resources.length < data.max_resources) {
                    resources.push({key: entry.key, name: entry.name, count: null, image_url: entry.image_url || null});
                }
            });
            changed();
        },
        has: function(id) {
            return forbidIndex(items, 'id', id) >= 0;
        },
        forbid: function(item) {
            if (!item.type || forbidIndex(items, 'id', item.id) >= 0) {
                return false;
            }
            items.push({id: item.id, name: item.name, type: item.type});
            view.box(String(item.id), true);
            changed();
            return true;
        },
        unforbid: function(id) {
            var i = forbidIndex(items, 'id', id);
            if (i < 0) {
                return false;
            }
            items.splice(i, 1);
            view.box(String(id), false);
            changed();
            return true;
        },
        follow: function(item, forbidden) {
            var i = forbidIndex(items, 'id', item.id);
            if (forbidden && i < 0 && item.type) {
                items.push({id: item.id, name: item.name, type: item.type});
            } else if (!forbidden && i >= 0) {
                items.splice(i, 1);
            } else {
                return;
            }
            drawn();
        },
        forbidResource: function(resource) {
            if (forbidIndex(resources, 'key', resource.key) >= 0) {
                return 'kept';
            }
            if (resources.length >= data.max_resources) {
                view.limit(true);
                return 'cap';
            }
            view.limit(false);
            resources.push({key: resource.key, name: resource.name, count: null,
                            image_url: resource.image_url || null});
            changed();
            return 'added';
        },
        unforbidResource: function(key) {
            var i = forbidIndex(resources, 'key', key);
            if (i < 0) {
                return false;
            }
            resources.splice(i, 1);
            view.limit(false);
            changed();
            return true;
        },
        sending: function() {
            pendingItems = new Set(markers.add.concat(markers.remove));
            pendingResources = new Set(markers.resourceAdd.concat(markers.resourceRemove));
            sent = {items: forbidCopy(items), resources: forbidCopy(resources)};
        },
        resetting: function() {
            return {items: forbidCopy(items), resources: baseline.resources.map(function(key) { return {key: key}; })};
        },
        restore: function(saved, afterSave, reset) {
            var before = reset || (afterSave && sent);
            var during = before
                ? {items: forbidEdits(before.items, items, 'id'), resources: forbidEdits(before.resources, resources, 'key')}
                : null;
            if (!reset) {
                sent = null;
                pendingItems.clear();
                pendingResources.clear();
            }
            load(saved);
            if (during) {
                during.items.added.forEach(function(entry) {
                    if (forbidIndex(items, 'id', entry.id) < 0) {
                        items.push(entry);
                    }
                });
                during.items.removed.forEach(function(entry) {
                    var i = forbidIndex(items, 'id', entry.id);
                    if (i >= 0) {
                        items.splice(i, 1);
                    }
                });
                during.resources.added.forEach(function(entry) {
                    if (forbidIndex(resources, 'key', entry.key) < 0) {
                        resources.push(entry);
                    }
                });
                during.resources.removed.forEach(function(entry) {
                    var i = forbidIndex(resources, 'key', entry.key);
                    if (i >= 0) {
                        resources.splice(i, 1);
                    }
                });
                if (during.items.added.length || during.items.removed.length
                        || during.resources.added.length || during.resources.removed.length) {
                    view.total('');
                    view.draw(items, resources);
                }
            }
            view.summary(saved.summary);
            view.notes(afterSave ? saved.notes || [] : []);
            view.limit(false);
            var now = show();
            if (now.add.length || now.remove.length || now.resourceAdd.length || now.resourceRemove.length) {
                view.pending();
            }
            return now;
        },
        marked: marked
    };
}

$(document).ready(function() {
    var root = document.getElementById('forbids');
    var source = document.getElementById('forbids-data');
    if (!root || !source) {
        return;
    }
    var $root = $(root);
    var data = JSON.parse(source.textContent);
    data.state = (typeof initialState === 'object' && initialState && initialState.forbids)
        || {items: [], resources: []};
    var cross = root.getAttribute('data-cross');
    var catalogueUrl = root.getAttribute('data-catalogue') + '?v=' + encodeURIComponent(data.stamp);
    var catalogue = null;
    var cataloguePending = null;
    var interfacePending = null;
    var dofusById = {};
    $.each(data.dofus, function(key, entry) {
        dofusById[String(entry.id)] = {key: key, id: entry.id, name: entry.name, type: entry.type};
    });

    function byId(id) {
        return $(document.getElementById(id));
    }

    function box(id) {
        var entry = dofusById[String(id)];
        if (!entry) {
            return null;
        }
        return $('#setup-more').find('input[type="checkbox"][name="' + entry.key + '"]')[0] || null;
    }

    function pending() {
        if (typeof setChangesPendingStateEngine === 'function') {
            setChangesPendingStateEngine(true);
        }
    }

    function rounded(header, open) {
        header.css('border-radius', open ? '10px 10px 0px 0px' : '10px');
    }

    function crossFor(item) {
        var icon = $("<img class='button-unforbid'>").attr({alt: '', src: cross});
        return $("<button type='button' class='cross-button'></button>").attr('aria-label', gettext('Remove') + ' ' + item.name)
            .append(icon).on('click', function() {
                var table = this.closest('table');
                var index = this.closest('tr').rowIndex;
                section.unforbid(item.id);
                var buttons = table.querySelectorAll('button');
                (buttons[index] || buttons[index - 1] || document.getElementById('input-item-to-forbid')).focus();
            });
    }

    function itemRow(item) {
        var row = $('<tr></tr>');
        row.append($('<td></td>').append(crossFor(item)));
        row.append($("<td class='forbidden-item'></td>").text(' ' + item.name));
        return row;
    }

    function resourceRow(resource) {
        var row = $("<tr class='forbidden-resource'></tr>");
        var cell = $("<td class='forbidden-item'></td>");
        if (resource.image_url) {
            cell.append($("<img class='resource-icon'>").attr(
                {alt: '', src: resource.image_url, width: 24, height: 24}));
            cell.append(document.createTextNode(' '));
        }
        cell.append($("<span class='resource-name'></span>").text(resource.name));
        if (resource.count !== null && resource.count !== undefined) {
            cell.append($('<br>'));
            cell.append($("<span class='small-explain resource-count'></span>").text(interpolate(
                ngettext('%(count)s item forbidden', '%(count)s items forbidden', resource.count),
                {count: resource.count}, true)));
        }
        row.append($('<td></td>').append(allowResourceButton(resource, function() {
            section.unforbidResource(resource.key);
        })));
        return row.append(cell);
    }

    var view = {
        boxed: function(id) {
            return forbidBoxOwns(box(id));
        },
        box: function(id, forbidden) {
            var input = box(id);
            if (input && input.checked === forbidden) {
                input.checked = !forbidden;
                if (forbidBoxOwns(input)) {
                    $(input).trigger('change');
                }
            }
        },
        draw: function(items, resources) {
            var used = {};
            $root.find('.excluded-items-for-type-container').empty();
            $.each(items, function(i, item) {
                var table = byId('table-forbidden-gear-' + item.type);
                if (item.type && table.length) {
                    table.append(itemRow(item));
                    used[item.type] = true;
                }
            });
            $root.find('[id^="div-forbidden-gear-"]').each(function() {
                rounded($(this).find('.type-name-span'), used[this.id.slice('div-forbidden-gear-'.length)]);
            });
            var bans = byId('table-forbidden-resources');
            $.each(resources, function(i, resource) {
                bans.append(resourceRow(resource));
            });
            rounded(byId('div-forbidden-resources').find('.type-name-span'), resources.length > 0);
        },
        total: function(text) {
            byId('resources-total').text(text).prop('hidden', !text);
        },
        summary: function(text) {
            $root.find('.forbid-items-chosen').text(text);
        },
        notes: function(notes) {
            byId('forbids-notes').text(notes.join(' ')).prop('hidden', !notes.length);
        },
        limit: function(on) {
            byId('resources-limit-note').text(on ? interpolate(
                gettext('You can forbid at most %(count)s resources.'), {count: data.max_resources}, true) : '')
                .prop('hidden', !on);
        },
        markers: function(now) {
            $root.find('input.forbid-items-marker').remove();
            function add(name, value) {
                $('<input type="hidden" class="forbid-items-marker">').attr({name: name, value: value}).appendTo($root);
            }
            if (now.add.length || now.remove.length) {
                add('setup_forbids', 'items');
                $.each(now.add, function(i, id) { add('forbid_add', id); });
                $.each(now.remove, function(i, id) { add('forbid_remove', id); });
            }
            if (now.resourceAdd.length || now.resourceRemove.length) {
                add('setup_forbids', 'resources');
                $.each(now.resourceAdd, function(i, key) { add('resource_add', key); });
                $.each(now.resourceRemove, function(i, key) { add('resource_remove', key); });
            }
        },
        badge: function(count) {
            byId('forbids-badge').text(count ? setupPreviewBadge(count) : '').prop('hidden', !count);
        },
        pending: pending
    };

    var section = forbidSection(data, view);

    function followBoxes() {
        $.each(dofusById, function(id, entry) {
            var input = box(id);
            if (forbidBoxOwns(input)) {
                section.follow(entry, !input.checked);
            }
        });
    }

    function loadCatalogue() {
        if (cataloguePending === null) {
            cataloguePending = fetch(catalogueUrl, {credentials: 'same-origin'}).then(function(answer) {
                if (!answer.ok) {
                    throw new Error('catalogue ' + answer.status);
                }
                return answer.json();
            }).then(function(body) {
                catalogue = body;
                byId('catalogue-failed-note').prop('hidden', true);
                return body;
            }).catch(function(error) {
                cataloguePending = null;
                byId('catalogue-failed-note').prop('hidden', false);
                throw error;
            });
        }
        return cataloguePending;
    }

    function loadInterface() {
        if (interfacePending === null) {
            interfacePending = new Promise(function(resolve) {
                var template = document.getElementById('forbids-jqueryui');
                var last = null;
                if (($.ui && $.ui.autocomplete) || !template) {
                    resolve();
                    return;
                }
                Array.prototype.forEach.call(template.content.children, function(node) {
                    var copy = document.createElement(node.tagName.toLowerCase());
                    Array.prototype.forEach.call(node.attributes, function(attribute) {
                        copy.setAttribute(attribute.name, attribute.value);
                    });
                    if (copy.tagName === 'SCRIPT') {
                        copy.async = false;
                        last = copy;
                    }
                    document.head.appendChild(copy);
                });
                if (last === null) {
                    resolve();
                    return;
                }
                last.onload = resolve;
                last.onerror = resolve;
            });
        }
        return interfacePending;
    }

    var $item = byId('input-item-to-forbid');
    var $resource = byId('input-resource-to-forbid');

    function suggest(input, keys) {
        return function(request, response) {
            loadCatalogue().then(function(body) {
                response($.ui.autocomplete.filter(Object.keys(keys(body)), request.term).slice(0, 10));
            }, function() {
                response([]);
            });
        };
    }

    function attachSuggestions() {
        if (!$.fn.autocomplete || $item.data('ui-autocomplete')) {
            return;
        }
        $item.autocomplete({
            source: suggest($item, function(body) { return body.names; }),
            open: function() {
                $item.autocomplete('widget').width(250);
            }
        });
        $resource.autocomplete({
            source: suggest($resource, function(body) { return body.resources; }),
            open: function() {
                var menu = $resource.autocomplete('widget');
                var room = $(window).width() - menu.offset().left - 16;
                menu.width(Math.max(120, Math.min(250, room)));
            }
        }).autocomplete('instance')._renderItem = function(ul, entry) {
            var found = catalogue && catalogue.resources[entry.label];
            var line = $('<div></div>');
            if (found && found[2] && data.icon_base) {
                line.append($("<img class='resource-icon'>").attr({
                    alt: '', width: 24, height: 24, loading: 'lazy',
                    src: data.icon_base + found[0].split(':')[0] + '-60-60.png'}));
            }
            line.append(document.createTextNode(entry.label));
            return $('<li></li>').append(line).appendTo(ul);
        };
        $.each([$item, $resource], function(i, input) {
            if (input.is(':focus') && input.val()) {
                input.autocomplete('search', input.val());
            }
        });
    }

    function forbidTyped() {
        var label = $item.val();
        if (!$.trim(label)) {
            return;
        }
        loadCatalogue().then(function(body) {
            var doors = [];
            if (body.names[label] == null) {
                $.each(body.sets[label] || [], function(i, piece) {
                    doors.push([piece, body.plain_names[piece] || body.names[piece] || []]);
                });
            } else {
                doors.push([label, body.names[label]]);
            }
            $.each(doors, function(i, door) {
                $.each($.isArray(door[1]) ? door[1] : [door[1]], function(j, id) {
                    section.forbid({id: id, name: door[0], type: body.items[id]});
                });
            });
            if (doors.length && $item.val() === label) {
                $item.val('');
            }
        }, function() {});
    }

    function forbidResourceNamed(label) {
        var typed = $resource.val();
        if (!$.trim(label)) {
            return;
        }
        loadCatalogue().then(function(body) {
            var entry = body.resources[label];
            if (!entry) {
                return;
            }
            if ($resource.val() === typed) {
                $resource.val('');
            }
            section.forbidResource({
                key: entry[0],
                name: label,
                image_url: entry[2] && data.icon_base ? data.icon_base + entry[0].split(':')[0] + '-60-60.png' : null
            });
        }, function() {});
    }

    function onEnter(input, run) {
        input.on('keydown', function(event) {
            if (event.which !== 13) {
                return;
            }
            event.preventDefault();
            if (input.data('ui-autocomplete')) {
                var widget = input.autocomplete('widget');
                var highlighted = widget.is(':visible') ? $.trim(widget.find('.ui-state-active').text()) : '';
                event.stopImmediatePropagation();
                input.autocomplete('close');
                if (highlighted) {
                    input.val(highlighted);
                }
            }
            run();
        });
    }

    $item.add($resource).one('focus', function() {
        loadCatalogue().catch(function() {});
        loadInterface().then(attachSuggestions);
    });
    onEnter($item, forbidTyped);
    onEnter($resource, function() { forbidResourceNamed($resource.val()); });
    byId('button-forbid').on('click', function(event) {
        event.preventDefault();
        forbidTyped();
    });
    byId('button-forbid-resource').on('click', function(event) {
        event.preventDefault();
        forbidResourceNamed($resource.val());
    });
    function askReset(open) {
        byId('forbids-reset-ask').prop('hidden', !open);
        byId('button-reset-forbids').attr('aria-expanded', open ? 'true' : 'false');
    }
    byId('button-reset-forbids').on('click', function(event) {
        event.preventDefault();
        askReset(true);
        byId('forbids-reset-yes').trigger('focus');
    });
    byId('forbids-reset-no').on('click', function(event) {
        event.preventDefault();
        askReset(false);
        byId('button-reset-forbids').trigger('focus');
    });
    byId('forbids-reset-yes').on('click', function(event) {
        event.preventDefault();
        var button = byId('button-reset-forbids')[0];
        var yes = this;
        if (yes.disabled) {
            return;
        }
        yes.disabled = true;
        var reset = section.resetting();
        $.post(button.getAttribute('data-url')).done(function(saved) {
            if (saved.more && typeof window.setupMoreDofusRestore === 'function') {
                window.setupMoreDofusRestore(saved.more);
            }
            if (saved.locks && typeof window.setupLocksRestore === 'function') {
                window.setupLocksRestore(saved.locks, false, true);
            }
            if (window.initialStateStateEngine) {
                if (saved.locks) {
                    window.initialStateStateEngine.locks = saved.locks;
                }
                window.initialStateStateEngine.forbids = saved.forbids;
            }
            window.setupForbidsRestore(saved.forbids, false, reset);
            if (window.setupDraft) {
                window.setupDraft.record();
            }
        }).fail(function() {
            view.notes([button.getAttribute('data-failed')]);
        }).always(function() {
            yes.disabled = false;
            askReset(false);
            button.focus();
        });
    });
    $('#setup-more').on('change click', followBoxes);
    followBoxes();

    window.setupForbidsDraft = {read: section.draft, apply: section.applyDraft};
    window.setupForbidsSending = function() {
        section.sending();
    };
    window.setupForbidsRestore = function(saved, afterSave, reset) {
        section.restore(saved, afterSave, reset);
        followBoxes();
        if (afterSave && saved.notes && saved.notes.length) {
            root.open = true;
        }
    };
});

var SETUP_SECTIONS = {
    character: 'character',
    intent: 'table-checkboxes',
    weights: 'setup-preview-details',
    minimums: 'setup-preview-details',
    options: 'setup-more',
    characteristics: 'characteristics',
    locks: 'locks',
    forbids: 'forbids'
};

var SETUP_FOLDS = ['advanced-options', 'setup-preview-details', 'setup-more', 'characteristics', 'locks', 'forbids'];

function setupSectionOf(hash) {
    var key = String(hash || '').replace(/^#/, '');
    return Object.prototype.hasOwnProperty.call(SETUP_SECTIONS, key) ? key : null;
}

function setupDraftChanges(baseline, current, order) {
    var keys = [];
    function differs(key) {
        return Object.prototype.hasOwnProperty.call(current, key) && current[key] !== baseline[key]
            && keys.indexOf(key) < 0;
    }
    (order || []).forEach(function(key) {
        if (differs(key)) {
            keys.push(key);
        }
    });
    Object.keys(current).sort().forEach(function(key) {
        if (differs(key)) {
            keys.push(key);
        }
    });
    return keys.map(function(key) {
        return [key, key in baseline ? baseline[key] : null, current[key]];
    });
}

function setupDraftFits(fields, now) {
    return (fields || []).filter(function(entry) {
        return Object.prototype.hasOwnProperty.call(now, entry[0]) && now[entry[0]] === entry[1];
    });
}

function setupDraftEmpty(draft) {
    if (!draft || typeof draft !== 'object') {
        return true;
    }
    var locks = draft.locks || {};
    var forbids = draft.forbids || {};
    return !(draft.fields || []).length && !(locks.slots || []).length
        && !Object.keys(locks.overrides || {}).length
        && !['add', 'remove', 'resourceAdd', 'resourceRemove'].some(function(kind) {
            return (forbids[kind] || []).length;
        });
}

function setupDraftRead(storage, key) {
    if (!storage) {
        return null;
    }
    try {
        var draft = JSON.parse(storage.getItem(key));
        return setupDraftEmpty(draft) ? null : draft;
    } catch (error) {
        return null;
    }
}

function setupDraftWrite(storage, key, draft) {
    if (!storage) {
        return false;
    }
    try {
        if (setupDraftEmpty(draft)) {
            storage.removeItem(key);
        } else {
            storage.setItem(key, JSON.stringify(draft));
        }
        return true;
    } catch (error) {
        return false;
    }
}

function setupOpenSession(host) {
    try {
        var storage = host.sessionStorage;
        storage.setItem('fashionista.probe', '1');
        storage.removeItem('fashionista.probe');
        return storage;
    } catch (error) {
        return null;
    }
}

function setupDraftFieldMap(elements) {
    var found = {};
    var counts = {};
    Array.prototype.forEach.call(elements, function(el) {
        var type = (el.type || '').toLowerCase();
        if (type === 'radio' && el.name) {
            found[el.name] = found[el.name] || {type: 'radio', els: []};
            found[el.name].els.push(el);
            return;
        }
        var name = el.id || (el.name + (type === 'checkbox' || type === 'radio' ? '=' + el.value : ''));
        counts[name] = (counts[name] || 0) + 1;
        found[counts[name] > 1 ? name + '#' + counts[name] : name] = {type: type, els: [el]};
    });
    return found;
}

function setupDraftValue(entry) {
    if (entry.type === 'radio') {
        for (var i = 0; i < entry.els.length; i++) {
            if (entry.els[i].checked) {
                return String(entry.els[i].value);
            }
        }
        return '';
    }
    var el = entry.els[0];
    return entry.type === 'checkbox' ? (el.checked ? '1' : '0') : String(el.value);
}

function setupDraftSet(entry, value, fire) {
    if (entry.type === 'radio') {
        var target = entry.els.filter(function(el) { return String(el.value) === value; })[0];
        if (!target || target.checked) {
            return false;
        }
        target.checked = true;
        fire(target);
        return true;
    }
    var el = entry.els[0];
    if (entry.type === 'checkbox') {
        el.checked = value === '1';
    } else {
        el.value = value;
    }
    fire(el);
    return true;
}

function setupDraftFill(fits, map, fire, setMaximums) {
    function everyElement(entry) {
        return entry[0] === 'check_omni';
    }
    var others = fits.filter(function(entry) { return !everyElement(entry); });
    $.each(others.concat(fits.filter(everyElement)), function(i, entry) {
        if (entry[0] === 'wm-maximums') {
            setMaximums(entry[2]);
        } else if (map[entry[0]]) {
            setupDraftSet(map[entry[0]], entry[2], fire);
        }
    });
}

function setupBadgeOf(el) {
    return {
        id: el.id,
        hidden: !!el.hidden,
        text: String(el.textContent || '').replace(/^\s+|\s+$/g, ''),
        asking: /(^|\s)setup-asking(\s|$)/.test(el.className || '')
    };
}

function setupIsPlayerEvent(event) {
    return !!(event && event.originalEvent);
}

function setupBadgeMeansEdit(badge) {
    return !badge.hidden && badge.text !== '' && (badge.id !== 'setup-preview-badge' || !!badge.asking);
}

function setupStatusText(unsaved, changed, unsavedMessage, changedMessage) {
    if (unsaved) {
        return unsavedMessage;
    }
    return changed ? changedMessage : '';
}

function setupChecksToOpen(before, now, afterSave) {
    var weights = (now.weights || []).join(' ');
    var locks = now.locks || [];
    var open = [];
    if (before === null || afterSave) {
        var weightsBefore = before === null ? '' : (before.weights || []).join(' ');
        var locksBefore = before === null ? [] : before.locks || [];
        if (weights && weights !== weightsBefore) {
            open.push('setup-preview-details');
        }
        if (locks.some(function(slot) { return locksBefore.indexOf(slot) < 0; })) {
            open.push('locks');
        }
    }
    return open;
}

var setupChecksShown = null;

function setupChecksRestore(checks, afterSave) {
    var before = setupChecksShown;
    setupChecksShown = checks;
    setupWriteLive($('#setup-checks-weights'), (checks.weights || []).join(' '));
    $.each(setupChecksToOpen(before, checks, !!afterSave), function(i, id) {
        var el = document.getElementById(id);
        if (el && el.tagName === 'DETAILS') {
            el.open = true;
        }
    });
    var $line = $('#setup-jumps-unsaved');
    if (!$line.length) {
        return;
    }
    $line.attr('data-changed', checks.changed ? '1' : '');
    var unsaved = $line.text() !== '' && $line.text() === $line.attr('data-message');
    setupWriteLive($line, setupStatusText(unsaved, !!checks.changed, $line.attr('data-message'),
                                          $line.attr('data-changed-message') || ''));
}

function setupDraftSession(env) {
    var held = setupDraftRead(env.storage, env.key);
    var sent = null;
    var baseline = {};
    var order = [];
    var ready = false;
    env.question(!!held);

    function draftNow() {
        var found = setupDraftChanges(baseline, env.snapshot(), order);
        order = found.map(function(entry) { return entry[0]; });
        return {fields: found, locks: env.locks(), forbids: env.forbids(),
                weights: env.weights ? env.weights() : undefined};
    }

    var session = {
        held: function() { return held; },
        ready: function() { return ready; },
        start: function() {
            baseline = env.snapshot();
            order = [];
            ready = true;
            session.record(false);
        },
        record: function(byPlayer) {
            if (!ready) {
                return null;
            }
            var draft = draftNow();
            env.dots(draft);
            if (held && byPlayer && !setupDraftEmpty(draft)) {
                held = null;
                env.question(false, true);
            }
            if (!held) {
                setupDraftWrite(env.storage, env.key, draft);
            }
            return draft;
        },
        answer: function(keep) {
            var kept = held;
            held = null;
            env.question(false);
            if (keep && kept) {
                env.restore(setupDraftFits(kept.fields, env.snapshot()), kept);
            }
            session.record(false);
        },
        settled: function() {
            if (!ready) {
                return;
            }
            held = null;
            env.question(false, true);
            setupDraftWrite(env.storage, env.key, null);
        },
        sending: function() {
            sent = env.snapshot();
        },
        rebaseline: function(before, saved) {
            baseline = env.snapshot();
            if (sent && before) {
                var names = {'input-proj-name': 'proj_name', 'input-char-name': 'char_name',
                             'input-char-level': 'char_level'};
                setupChangedFields(sent, before).forEach(function(key) {
                    if (baseline[key] === before[key]) {
                        baseline[key] = names[key] ? String(saved[names[key]]) : sent[key];
                    }
                });
            }
            sent = null;
            order = [];
            session.record(false);
        }
    };
    return session;
}

$(document).ready(function() {
    var $jumps = $('#setup-jumps');
    var form = document.getElementById('main_form');
    if (!$jumps.length || !form) {
        return;
    }
    var $prompt = $('#setup-draft');
    var $unsaved = $('#setup-jumps-unsaved');
    var timer = null;
    var byPlayer = false;

    function skipped(el) {
        var type = (el.type || '').toLowerCase();
        return el.disabled || !(el.name || el.id)
            || ['hidden', 'submit', 'button', 'reset', 'file', 'image'].indexOf(type) >= 0
            || $(el).closest('#locks, #forbids, #wm-max-rows, .wm-aggregate, #setup-preview-keep, #compare-target-picker').length > 0;
    }

    function fields() {
        return setupDraftFieldMap(Array.prototype.filter.call(form.elements, function(el) {
            return !skipped(el);
        }));
    }

    function maximums() {
        return JSON.stringify($('#wm-max-rows .wm-max-row').map(function() {
            var $row = $(this);
            return [[$row.find('.wm-max-stat').val(), $row.find('.wm-max-mode').val(),
                     $row.find('.wm-max-input').val()]];
        }).get());
    }

    function snapshot() {
        var now = {};
        $.each(fields(), function(name, entry) {
            now[name] = setupDraftValue(entry);
        });
        if ($('#wm-max-rows').length) {
            now['wm-maximums'] = maximums();
        }
        return now;
    }

    function inside(roots, el) {
        return !!el && roots.filter(function() { return this === el || $.contains(this, el); }).length > 0;
    }

    function dots(draft) {
        var map = fields();
        var any = false;
        $jumps.find('.setup-jump').each(function() {
            var $chip = $(this);
            var roots = $($chip.attr('data-roots'));
            var dirty = roots.find('.setup-badge').filter(function() {
                return setupBadgeMeansEdit(setupBadgeOf(this));
            }).length > 0 || draft.fields.some(function(entry) {
                if (entry[0] === 'wm-maximums') {
                    return inside(roots, document.getElementById('wm-max-rows'));
                }
                return !!map[entry[0]] && map[entry[0]].els.some(function(el) { return inside(roots, el); });
            });
            any = any || dirty;
            $chip.toggleClass('setup-jump-dirty', dirty);
            if (dirty) {
                $chip.attr('aria-describedby', 'setup-jumps-unsaved');
            } else {
                $chip.removeAttr('aria-describedby');
            }
        });
        setupWriteLive($unsaved, setupStatusText(any, $unsaved.attr('data-changed') === '1',
                                                 $unsaved.attr('data-message'),
                                                 $unsaved.attr('data-changed-message') || ''));
    }

    function fire(el) {
        $(el).trigger('input').trigger('change');
    }

    function setMaximums(value) {
        var wanted = [];
        try {
            wanted = JSON.parse(value) || [];
        } catch (error) {
            return;
        }
        $('#wm-max-rows .wm-max-remove').trigger('click');
        $.each(wanted, function(i, entry) {
            $('#button-add-maximum').trigger('click');
            var $row = $('#wm-max-rows .wm-max-row').last();
            $row.find('.wm-max-stat').val(entry[0]).trigger('change');
            $row.find('.wm-max-mode').val(entry[1]).trigger('change');
            $row.find('.wm-max-input').val(entry[2]).trigger('input').trigger('change');
        });
    }

    var session = setupDraftSession({
        storage: setupOpenSession(window),
        key: 'fashionista.draft.' + $jumps.attr('data-char'),
        snapshot: snapshot,
        locks: function() { return window.setupLocksDraft ? window.setupLocksDraft.read() : null; },
        forbids: function() { return window.setupForbidsDraft ? window.setupForbidsDraft.read() : null; },
        weights: function() { return window.setupWeightsDraft ? window.setupWeightsDraft.read() : null; },
        dots: dots,
        question: function(on, inPlace) {
            if (on) {
                $prompt.prop('hidden', false).removeClass('setup-draft-passed');
            } else if (!$prompt.prop('hidden') && !$prompt.hasClass('setup-draft-passed')) {
                if (inPlace) {
                    $prompt.addClass('setup-draft-passed');
                } else {
                    $prompt.prop('hidden', true);
                }
            }
        },
        restore: function(fits, draft) {
            var map = fields();
            if (fits.some(function(entry) { return entry[0].indexOf('temporix') === 0; })) {
                $('.wm-min-input').removeAttr('max');
            }
            setupDraftFill(fits, map, fire, setMaximums);
            if (draft.weights && window.setupWeightsDraft && fits.length === draft.fields.length) {
                window.setupWeightsDraft.apply(draft.weights);
            }
            if (draft.forbids && window.setupForbidsDraft) {
                window.setupForbidsDraft.apply(draft.forbids);
            }
            if (draft.locks && window.setupLocksDraft) {
                window.setupLocksDraft.apply(draft.locks);
            }
        }
    });

    function record(player) {
        byPlayer = byPlayer || !!player;
        window.clearTimeout(timer);
        timer = window.setTimeout(function() {
            var made = byPlayer;
            byPlayer = false;
            session.record(made);
        }, 60);
    }

    window.setupDraft = {
        sending: session.sending,
        snapshot: snapshot,
        record: function() { record(false); },
        restored: function(before, saved) {
            if (session.ready()) {
                window.clearTimeout(timer);
                byPlayer = false;
                session.settled();
                session.rebaseline(before, saved);
            }
        }
    };

    function open(name, jump, focus) {
        var el = document.getElementById(SETUP_SECTIONS[name]);
        if (!el) {
            return;
        }
        if (el.tagName === 'DETAILS') {
            el.open = true;
        }
        var target = el;
        var heading = $(el).children('summary')[0] || el;
        if (name === 'minimums') {
            var group = el.querySelector('.wm-section');
            if (group) {
                group.open = true;
                target = group.querySelector('.wm-head') || group;
                heading = $(group).children('summary')[0] || group;
            }
        }
        if (jump) {
            target.scrollIntoView({block: 'start'});
        }
        if (focus) {
            if (heading.tagName !== 'SUMMARY' && !heading.hasAttribute('tabindex')) {
                heading.setAttribute('tabindex', '-1');
            }
            heading.focus({preventScroll: true});
        }
    }

    function jump(link, event) {
        var name = setupSectionOf(link.hash);
        if (!name) {
            return;
        }
        event.preventDefault();
        if (window.history && window.history.replaceState) {
            window.history.replaceState(null, '', '#' + name);
        }
        open(name, true, true);
    }

    function fold(on) {
        $.each(SETUP_FOLDS, function(i, id) {
            var el = document.getElementById(id);
            if (el && el.tagName === 'DETAILS') {
                el.open = on;
            }
        });
    }

    if (typeof window.setChangesPendingStateEngine === 'function') {
        var shown = window.setChangesPendingStateEngine;
        window.setChangesPendingStateEngine = function(on) {
            shown(on);
            if (on) {
                record(true);
            }
        };
    }
    $(form).on('change input', function(event) { record(setupIsPlayerEvent(event)); });
    var bar = document.getElementById('save-mode');
    if (bar && typeof window.ResizeObserver === 'function') {
        new window.ResizeObserver(function() {
            form.style.setProperty('--setup-savebar-h', bar.offsetHeight + 'px');
        }).observe(bar);
    }
    $jumps.on('click', 'a.setup-jump', function(event) { jump(this, event); });
    $(document).on('click', 'a.menu-section-link', function(event) {
        if (this.pathname === window.location.pathname) {
            jump(this, event);
        }
    });
    $('#setup-open-all').on('click', function() { fold(true); });
    $('#setup-close-all').on('click', function() { fold(false); });
    $(window).on('hashchange', function() {
        var name = setupSectionOf(window.location.hash);
        if (name) {
            open(name, true, true);
        }
    });
    $('#setup-draft-restore').on('click', function() { session.answer(true); });
    $('#setup-draft-drop').on('click', function() { session.answer(false); });

    var first = setupSectionOf(window.location.hash);
    if (first) {
        open(first, true, false);
    }
    window.setTimeout(function() { session.start(); }, 0);
});
