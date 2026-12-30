(function () {
    'use strict';

    var MAX_OWNED_DEFAULT = 9999999;
    var MAX_QUANTITY = 999;
    var SAVE_DEBOUNCE_MS = 400;
    var SAVE_TIMEOUT_MS = 20000;
    // An aborted craft or add may still be done, so it waits longer than the server works
    var ONCE_TIMEOUT_MS = 130000;
    var MAX_KEYS_PER_REQUEST_DEFAULT = 300;
    var MAX_SUBRECIPE_DEPTH = 8;

    function clampOwned(raw, max) {
        var limit = max || MAX_OWNED_DEFAULT;
        if (typeof raw === 'string' && /^\d{1,3}(?:[ \u00a0\u202f]\d{3})+$/.test(raw.trim())) {
            raw = raw.replace(/[ \u00a0\u202f]/g, '');
        }
        var n = parseInt(raw, 10);
        if (!isFinite(n) || isNaN(n) || n < 0) {
            return 0;
        }
        return Math.min(n, limit);
    }

    function clampQuantity(raw) {
        var n = parseInt(raw, 10);
        if (!isFinite(n) || isNaN(n) || n < 1) {
            return 1;
        }
        return Math.min(n, MAX_QUANTITY);
    }

    function rowState(owned, need) {
        owned = owned || 0;
        need = need || 0;
        if (need <= 0) {
            return 'done';
        }
        if (owned <= 0) {
            return 'none';
        }
        if (owned >= need) {
            return 'done';
        }
        return 'part';
    }

    function cardState(rows) {
        if (!rows || !rows.length) {
            return 'norecipe';
        }
        var doneCount = 0;
        var anyOwned = false;
        for (var i = 0; i < rows.length; i++) {
            var owned = rows[i].owned || 0;
            if (rowState(owned, rows[i].need) === 'done') {
                doneCount++;
            }
            if (owned > 0) {
                anyOwned = true;
            }
        }
        if (doneCount === rows.length) {
            return 'done';
        }
        if (!anyOwned) {
            return 'none';
        }
        return 'part';
    }

    function stillMissing(total, owned) {
        return Math.max(0, (total || 0) - (owned || 0));
    }

    function subrecipeChildNeed(childQuantity, intermediateNeed, intermediateOwned) {
        return (childQuantity || 0) * stillMissing(intermediateNeed, intermediateOwned);
    }

    function cardMatchesFilter(state, filter) {
        if (filter === 'ready') {
            return state === 'done';
        }
        if (filter === 'progress') {
            return state === 'part';
        }
        if (filter === 'notstarted') {
            return state === 'none';
        }
        return true;
    }

    function filterCounts(states) {
        var counts = {all: 0, ready: 0, progress: 0, notstarted: 0};
        (states || []).forEach(function (state) {
            counts.all++;
            if (state === 'done') {
                counts.ready++;
            } else if (state === 'part') {
                counts.progress++;
            } else if (state === 'none') {
                counts.notstarted++;
            }
        });
        return counts;
    }

    var CARD_SORT_RANK = {none: 0, part: 1, done: 2, norecipe: 3};

    function sortCards(cards, sortKey) {
        var indexed = (cards || []).map(function (card, i) {
            return {card: card, i: i};
        });
        indexed.sort(function (a, b) {
            var diff = 0;
            if (sortKey === 'level') {
                diff = (b.card.level || 0) - (a.card.level || 0);
            } else if (sortKey === 'name') {
                diff = String(a.card.name || '').localeCompare(String(b.card.name || ''));
            } else if (sortKey === 'state') {
                var rankA = CARD_SORT_RANK[a.card.state];
                var rankB = CARD_SORT_RANK[b.card.state];
                diff = (rankA === undefined ? 3 : rankA) - (rankB === undefined ? 3 : rankB);
            } else {
                diff = (a.card.order || 0) - (b.card.order || 0);
            }
            return diff !== 0 ? diff : a.i - b.i;
        });
        return indexed.map(function (entry) { return entry.card; });
    }

    function keyOf(ankamaId, subtype) {
        return String(ankamaId) + ':' + String(subtype);
    }

    function format(template, vars) {
        return String(template == null ? '' : template).replace(/\{(\w+)\}/g, function (whole, name) {
            return Object.prototype.hasOwnProperty.call(vars, name) ? String(vars[name]) : whole;
        });
    }

    function chunkKeys(keys, size) {
        var limit = size > 0 ? size : keys.length;
        var chunks = [];
        for (var offset = 0; offset < keys.length; offset += limit) {
            chunks.push(keys.slice(offset, offset + limit));
        }
        return chunks;
    }

    function sourceKind(info) {
        if (info && info.monsters && info.monsters.length) {
            return 'drops';
        }
        if (info && info.crafted) {
            return 'crafted';
        }
        return 'none';
    }

    function formatDropRate(rate) {
        if (!rate || rate <= 0) {
            return '0%';
        }
        var shown = rate < 0.01 ? '< 0.01' : String(Math.round(rate * 100) / 100);
        var language = (document.documentElement || {}).lang || 'en';
        return (language.indexOf('en') === 0 ? shown : shown.replace('.', ',')) + '%';
    }

    function csvField(value, separator) {
        var s = value === null || value === undefined ? '' : String(value);
        var sep = separator || ',';
        if (/["\r\n]/.test(s) || s.indexOf(sep) !== -1) {
            s = '"' + s.replace(/"/g, '""') + '"';
        }
        return s;
    }

    function buildCsv(headers, rows, separator) {
        var sep = separator || ',';
        var field = function (value) { return csvField(value, sep); };
        var lines = [(headers || []).map(field).join(sep)];
        (rows || []).forEach(function (row) {
            lines.push((row || []).map(field).join(sep));
        });
        return lines.join('\r\n');
    }

    function buildMissingListText(items) {
        return (items || [])
            .filter(function (item) { return (item.missing || 0) > 0; })
            .map(function (item) { return item.name + ': ' + item.missing; })
            .join('\n');
    }

    function csvSeparatorFor(language) {
        return String(language || 'en').slice(0, 2).toLowerCase() === 'en' ? ',' : ';';
    }

    function buildMissingListCsv(items, headers, separator) {
        headers = headers || {};
        var rows = (items || []).map(function (item) {
            return [item.name, item.needed || 0, item.owned || 0, item.missing || 0];
        });
        var csv = buildCsv(
            [headers.name, headers.needed, headers.owned, headers.missing], rows, separator);
        return String.fromCharCode(0xFEFF) + csv;
    }

    function hideGatheredFromStored(stored) {
        return stored !== '0';
    }

    function shoppingRowHidden(hideGathered, gathered, focused) {
        return !!(hideGathered && gathered && !focused);
    }

    function saveProblem(result) {
        if (result.redirected || result.status === 401 || result.status === 403 || (result.ok && !result.parsed)) {
            return 'session';
        }
        if (result.status >= 500 || result.status === 408 || result.status === 429) {
            return 'network';
        }
        return result.ok && result.data.success ? null : 'refused';
    }

    function unsavedSummary(names) {
        var shown = names.slice(0, 3).join(', ');
        return names.length > 3 ? shown + ', +' + (names.length - 3) : shown;
    }

    var pure = {
        clampOwned: clampOwned,
        clampQuantity: clampQuantity,
        rowState: rowState,
        cardState: cardState,
        stillMissing: stillMissing,
        keyOf: keyOf,
        format: format,
        chunkKeys: chunkKeys,
        cardMatchesFilter: cardMatchesFilter,
        filterCounts: filterCounts,
        sortCards: sortCards,
        sourceKind: sourceKind,
        formatDropRate: formatDropRate,
        csvField: csvField,
        buildCsv: buildCsv,
        buildMissingListText: buildMissingListText,
        buildMissingListCsv: buildMissingListCsv,
        csvSeparatorFor: csvSeparatorFor,
        subrecipeChildNeed: subrecipeChildNeed,
        hideGatheredFromStored: hideGatheredFromStored,
        shoppingRowHidden: shoppingRowHidden,
        saveProblem: saveProblem,
        unsavedSummary: unsavedSummary
    };

    if (typeof window === 'undefined' || !document.getElementById('ws-undo-status')) {
        if (typeof window !== 'undefined') {
            window.FashionWorkshop = pure;
        }
        return;
    }

    var cfg = window.WORKSHOP_CONFIG || {};
    var i18n = cfg.i18n || {};
    var quantityFormatter = new Intl.NumberFormat((document.documentElement || {}).lang || 'en',
        {useGrouping: 'always'});

    function formatQuantity(quantity) {
        if (quantity < 1000) {
            return String(quantity);
        }
        var shown = quantityFormatter.format(quantity);
        return quantityFormatter.resolvedOptions().locale.indexOf('es') === 0 ? shown.replace(/\./g, '\u00a0') : shown;
    }

    function jsonData(id) {
        var el = document.getElementById(id);
        if (!el) {
            return null;
        }
        try {
            return JSON.parse(el.textContent);
        } catch (e) {
            return null;
        }
    }

    var cardRows = jsonData('ws-card-rows-data') || {};
    var resourceTotals = jsonData('ws-resource-totals-data') || [];
    var resourceTotalsByKey = {};
    resourceTotals.forEach(function (item) {
        resourceTotalsByKey[keyOf(item.ankama_id, item.subtype)] = item;
    });
    var stock = jsonData('ws-stock-data') || {};
    var savedStock = Object.assign({}, stock);
    var hideGathered = loadHideGathered();
    var stockLimits = jsonData('ws-stock-limits-data') || {};
    var maxOwned = stockLimits.max_owned || MAX_OWNED_DEFAULT;
    var maxKeysPerRequest = stockLimits.max_keys_per_request || MAX_KEYS_PER_REQUEST_DEFAULT;

    var csrfInput = document.querySelector('#ws-csrf input[name=csrfmiddlewaretoken]');
    var csrf = csrfInput ? csrfInput.value : '';

    var cardsById = {};
    var multipliers = {};
    var rowElsByKey = {};
    var resourceIndex = {};
    var pendingKeys = {};
    var pendingQty = {};
    var refusedSaves = {};
    var saveTrouble = null;
    var editSeq = 0;
    var failedSaves = 0;
    var MAX_SAVE_RETRIES = 3;
    var saveTimer = null;
    var saving = false;
    var waitingForSaves = [];
    var reloadAfterAdd = false;
    var removedIds = {};
    var currentFilter = 'all';
    var pointerHeld = false;
    var afterRelease = [];
    var currentSort = 'added';
    var undoClearTimer = null;
    var SORT_STORAGE_KEY = 'wsSort';
    var REMOVED_STORAGE_KEY = 'wsRemoved';
    var sourceCache = {};
    var subrecipeCache = {};
    var subrecipeDependents = {};

    function timeLimit(ms) {
        return window.AbortSignal && AbortSignal.timeout ? AbortSignal.timeout(ms) : undefined;
    }

    function saveSignal() {
        return timeLimit(SAVE_TIMEOUT_MS);
    }

    function onceSignal() {
        return timeLimit(ONCE_TIMEOUT_MS);
    }

    function pageOwner(page) {
        return page.querySelector('.workshop-wrapper').getAttribute('data-user');
    }

    // Logging in again changes the token, so read it back from a fresh copy of this page.
    function refreshToken() {
        return fetch(window.location.href, {cache: 'no-store'}).then(function (response) {
            return response.text();
        }).then(function (html) {
            var page = new DOMParser().parseFromString(html, 'text/html');
            var input = page.querySelector('#ws-csrf input[name=csrfmiddlewaretoken]');
            if (!input || pageOwner(page) !== pageOwner(document)) {
                return false;
            }
            csrf = input.value;
            return true;
        }).catch(function () {
            return false;
        });
    }

    function send(url, options, resent) {
        return fetch(url, options()).then(function (response) {
            return response.json().then(function (data) {
                return {data: data || {}, parsed: true};
            }, function () {
                return {data: {}, parsed: false};
            }).then(function (result) {
                result.ok = response.ok;
                result.status = response.status;
                result.redirected = response.redirected;
                if (resent || result.status !== 403) {
                    return result;
                }
                return refreshToken().then(function (fresh) {
                    return fresh ? send(url, options, true) : result;
                });
            });
        });
    }

    function sendJson(url, payload) {
        return send(url, function () {
            return {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrf,
                    'X-Requested-With': 'XMLHttpRequest'
                },
                body: JSON.stringify(payload),
                signal: saveSignal()
            };
        });
    }

    function sendForm(url, data, signal) {
        return send(url, function () {
            var body = new URLSearchParams(data || {});
            body.append('csrfmiddlewaretoken', csrf);
            return {
                method: 'POST',
                headers: {'X-Requested-With': 'XMLHttpRequest'},
                body: body,
                signal: signal && signal()
            };
        });
    }

    function postForm(url, data) {
        return sendForm(url, data, onceSignal).then(function (result) {
            return saveProblem(result) === 'session'
                ? {error: i18n.sessionEnded || ''} : result.data;
        });
    }

    function announce(text) {
        var el = document.getElementById('ws-save-status');
        if (el) {
            el.textContent = text || '';
        }
    }

    function announceUndo(text, onUndo) {
        clearTimeout(undoClearTimer);
        var el = document.getElementById('ws-undo-status');
        if (!el) {
            return;
        }
        el.textContent = '';
        el.appendChild(document.createTextNode((text || '') + ' '));
        var btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'ws-undo-inline';
        btn.textContent = i18n.undoButton || '';
        btn.addEventListener('click', function () {
            clearTimeout(undoClearTimer);
            el.textContent = '';
            onUndo();
        });
        el.appendChild(btn);
        undoClearTimer = setTimeout(function () {
            if (el.contains(btn)) {
                el.textContent = '';
            }
        }, 10000);
    }

    function buildResourceIndex() {
        Object.keys(cardRows).forEach(function (itemId) {
            (cardRows[itemId] || []).forEach(function (row) {
                var key = keyOf(row.ankama_id, row.subtype);
                var entry = resourceIndex[key];
                if (!entry) {
                    entry = resourceIndex[key] = {meta: row, items: {}};
                }
                entry.items[itemId] = (entry.items[itemId] || 0) + (row.quantity || 0);
            });
        });
    }

    function liveCards(key) {
        var entry = resourceIndex[key];
        return entry ? Object.keys(entry.items).filter(function (itemId) {
            return !removedIds[itemId];
        }) : [];
    }

    function liveTotalNeed(key) {
        var entry = resourceIndex[key];
        var total = 0;
        liveCards(key).forEach(function (itemId) {
            total += entry.items[itemId] * (multipliers[itemId] || 1);
        });
        return total;
    }

    function cardRowsWithState(itemId) {
        return (cardRows[itemId] || []).map(function (row) {
            var key = keyOf(row.ankama_id, row.subtype);
            return {
                owned: stock[key] || 0,
                need: (row.quantity || 0) * (multipliers[itemId] || 1)
            };
        });
    }

    function registerRow(key, entry) {
        (rowElsByKey[key] = rowElsByKey[key] || []).push(entry);
    }

    function iconEl(cls) {
        var span = document.createElement('span');
        span.className = 'fm-ico ' + cls;
        span.setAttribute('aria-hidden', 'true');
        return span;
    }

    function renderSourcePanel(panel, info) {
        panel.innerHTML = '';
        var kind = sourceKind(info);
        if (kind === 'crafted') {
            var craftedLine = document.createElement('p');
            craftedLine.className = 'ws-source-line';
            craftedLine.textContent = i18n.craftableLabel || '';
            panel.appendChild(craftedLine);
            return;
        }
        if (kind === 'none') {
            var emptyLine = document.createElement('p');
            emptyLine.className = 'ws-source-line';
            emptyLine.textContent = i18n.noKnownDrop || '';
            panel.appendChild(emptyLine);
            return;
        }
        var list = document.createElement('ul');
        list.className = 'ws-source-list';
        (info.monsters || []).forEach(function (monster) {
            var item = document.createElement('li');
            item.className = 'ws-source-monster';

            var nameEl = document.createElement('span');
            nameEl.className = 'ws-source-name';
            if (monster.url) {
                var link = document.createElement('a');
                link.href = monster.url;
                link.textContent = monster.name;
                nameEl.appendChild(link);
            } else {
                nameEl.textContent = monster.name;
            }
            item.appendChild(nameEl);

            if (monster.level) {
                var levelEl = document.createElement('span');
                levelEl.className = 'ws-source-level';
                levelEl.textContent = monster.level;
                item.appendChild(levelEl);
            }

            var rateEl = document.createElement('span');
            rateEl.className = 'ws-source-rate';
            rateEl.textContent = formatDropRate(monster.rate);
            item.appendChild(rateEl);

            if (monster.has_conditions && monster.conditions_text) {
                var condEl = document.createElement('span');
                condEl.className = 'ws-source-conditions';
                condEl.textContent = monster.conditions_text;
                item.appendChild(condEl);
            }

            list.appendChild(item);
        });
        panel.appendChild(list);
    }

    function fetchSource(key, panel) {
        panel.textContent = i18n.loading || '';
        fetch(cfg.sourcesUrl + '?keys=' + encodeURIComponent(key), {
            headers: {'X-Requested-With': 'XMLHttpRequest'}
        }).then(function (response) {
            return response.json();
        }).then(function (data) {
            var info = (data && data.sources && data.sources[key])
                || {monsters: [], crafted: false};
            sourceCache[key] = info;
            renderSourcePanel(panel, info);
        }).catch(function () {
            panel.textContent = i18n.saveError || '';
        });
    }

    function buildSourceDisclosure(key) {
        var wrap = document.createElement('div');
        wrap.className = 'ws-source-wrap';

        var toggle = document.createElement('button');
        toggle.type = 'button';
        toggle.className = 'ws-source-toggle';
        toggle.setAttribute('aria-expanded', 'false');
        toggle.textContent = i18n.whereToGetIt || '';

        var panel = document.createElement('div');
        panel.className = 'ws-source-panel';
        panel.setAttribute('aria-live', 'polite');
        panel.hidden = true;

        toggle.addEventListener('click', function () {
            var expanded = toggle.getAttribute('aria-expanded') === 'true';
            if (expanded) {
                toggle.setAttribute('aria-expanded', 'false');
                panel.hidden = true;
                return;
            }
            toggle.setAttribute('aria-expanded', 'true');
            panel.hidden = false;
            if (sourceCache[key] !== undefined) {
                renderSourcePanel(panel, sourceCache[key]);
            } else {
                fetchSource(key, panel);
            }
        });

        wrap.appendChild(toggle);
        wrap.appendChild(panel);
        return wrap;
    }

    function registerSubrecipeDependent(parentKey, entry) {
        (subrecipeDependents[parentKey] = subrecipeDependents[parentKey] || []).push(entry);
    }

    function cascadeSubrecipe(key) {
        (subrecipeDependents[key] || []).forEach(function (entry) {
            updateRow(entry);
            cascadeSubrecipe(entry.el.getAttribute('data-res-key'));
        });
    }

    function fetchSubrecipe(key, depth, ancestorPath, callback) {
        if (subrecipeCache[key] !== undefined) {
            callback(subrecipeCache[key]);
            return;
        }
        var url = cfg.subrecipeUrl + '?keys=' + encodeURIComponent(key) + '&depth=' + depth;
        if (ancestorPath.length) {
            url += '&path=' + encodeURIComponent(ancestorPath.join(','));
        }
        fetch(url, {headers: {'X-Requested-With': 'XMLHttpRequest'}}).then(function (response) {
            if (!response.ok) {
                throw new Error('subrecipe request failed');
            }
            return response.json();
        }).then(function (data) {
            var info = (data && data.subrecipes && data.subrecipes[key])
                || {found: false, children: []};
            subrecipeCache[key] = info;
            callback(info);
        }).catch(function () {
            callback(null);
        });
    }

    function renderSubrecipePanel(panel, key, meta, getNeed, depth, ancestorPath, onDone) {
        panel.innerHTML = '';

        if (meta.craftable_item_id) {
            var addBtn = document.createElement('button');
            addBtn.type = 'button';
            addBtn.className = 'ws-mini-btn ws-subrecipe-add';
            addBtn.textContent = i18n.addAsOwnCard || '';
            addBtn.addEventListener('click', function () {
                if (addBtn.disabled) {
                    return;
                }
                addBtn.disabled = true;
                afterSaves(function () {
                    return postForm(cfg.addUrl, {item_id: meta.craftable_item_id, quantity: 1})
                        .then(function (resp) {
                            if (resp && resp.success) {
                                announce(format(i18n.addedAsCard || '', {name: meta.name}));
                                reloadAfterAdd = true;
                            } else {
                                addBtn.disabled = false;
                                announce((resp && resp.error) || i18n.saveError || '');
                            }
                        }).catch(function () {
                            addBtn.disabled = false;
                            announce(i18n.saveError || '');
                        });
                }, function () {
                    addBtn.disabled = false;
                });
            });
            panel.appendChild(addBtn);
        }

        var body = document.createElement('div');
        body.className = 'ws-subrecipe-body';
        body.textContent = i18n.loading || '';
        panel.appendChild(body);

        fetchSubrecipe(key, depth, ancestorPath, function (info) {
            body.innerHTML = '';
            if (!info) {
                var errMsg = document.createElement('p');
                errMsg.className = 'ws-source-line';
                errMsg.textContent = i18n.saveError || '';
                body.appendChild(errMsg);
                if (onDone) {
                    onDone(false);
                }
                return;
            }
            var children = (info.found && !info.cycle) ? info.children : [];
            if (!children.length) {
                var msg = document.createElement('p');
                msg.className = 'ws-source-line';
                msg.textContent = i18n.noSubrecipe || '';
                body.appendChild(msg);
                if (onDone) {
                    onDone(true);
                }
                return;
            }
            var list = document.createElement('ul');
            list.className = 'ws-subrecipe-list';
            var selfPath = ancestorPath.concat([key]);
            children.forEach(function (child) {
                var childKey = keyOf(child.ankama_id, child.subtype);
                var childGetNeed = function () {
                    return subrecipeChildNeed(child.quantity, getNeed(), stock[key] || 0);
                };
                var entry = buildRowElement(childKey, child, childGetNeed, 'subrecipe', null);
                registerSubrecipeDependent(key, entry);
                list.appendChild(entry.el);
                updateRow(entry);

                if (child.craftable && depth < MAX_SUBRECIPE_DEPTH
                    && selfPath.indexOf(childKey) === -1) {
                    entry.el.appendChild(buildSubrecipeDisclosure(
                        childKey, child, childGetNeed, depth + 1, selfPath));
                }
            });
            body.appendChild(list);
            if (onDone) {
                onDone(true);
            }
        });
    }

    function buildSubrecipeDisclosure(key, meta, getNeed, depth, ancestorPath) {
        var wrap = document.createElement('div');
        wrap.className = 'ws-subrecipe-wrap';

        var toggle = document.createElement('button');
        toggle.type = 'button';
        toggle.className = 'ws-subrecipe-toggle';
        toggle.setAttribute('aria-expanded', 'false');
        toggle.setAttribute('aria-label', format(i18n.showSubrecipe, {name: meta.name}));
        toggle.textContent = i18n.craftableLabel || '';

        var panel = document.createElement('div');
        panel.className = 'ws-subrecipe-panel';
        panel.setAttribute('aria-live', 'polite');
        panel.hidden = true;

        var loaded = false;

        toggle.addEventListener('click', function () {
            var expanded = toggle.getAttribute('aria-expanded') === 'true';
            if (expanded) {
                toggle.setAttribute('aria-expanded', 'false');
                panel.hidden = true;
                return;
            }
            toggle.setAttribute('aria-expanded', 'true');
            panel.hidden = false;
            if (!loaded) {
                renderSubrecipePanel(panel, key, meta, getNeed, depth, ancestorPath,
                    function (ok) {
                        loaded = ok;
                    });
            }
        });

        wrap.appendChild(toggle);
        wrap.appendChild(panel);
        return wrap;
    }

    function buildRowElement(key, meta, getNeed, context, itemId) {
        var owned = stock[key] || 0;

        var li = document.createElement('li');
        li.className = 'ws-row';
        li.setAttribute('data-res-key', key);

        if (meta.image_url) {
            var img = document.createElement('img');
            img.className = 'ws-row-img';
            img.src = meta.image_url;
            img.alt = '';
            li.appendChild(img);
        } else {
            var placeholder = document.createElement('span');
            placeholder.className = 'ws-row-img';
            li.appendChild(placeholder);
        }

        var nameEl = document.createElement('span');
        nameEl.className = 'ws-row-name';
        var link = meta.local_item_url || meta.resource_url;
        if (link && /^(https?:\/\/|\/[^\/\\])/i.test(link)) {
            var a = document.createElement('a');
            a.href = link;
            a.textContent = meta.name;
            nameEl.appendChild(a);
        } else {
            nameEl.textContent = meta.name;
        }
        li.appendChild(nameEl);

        var needEl = document.createElement('span');
        needEl.className = 'ws-row-need';
        var needIcon = iconEl('');
        var needText = document.createElement('span');
        needText.className = 'ws-row-need-text';
        needEl.appendChild(needIcon);
        needEl.appendChild(needText);
        li.appendChild(needEl);

        var ctl = document.createElement('div');
        ctl.className = 'ws-row-ctl';

        var zeroBtn = document.createElement('button');
        zeroBtn.type = 'button';
        zeroBtn.className = 'ws-step ws-step-zero';
        zeroBtn.textContent = '0';
        zeroBtn.setAttribute('aria-label', format(i18n.setZeroLabel, {name: meta.name}));
        zeroBtn.addEventListener('click', function () {
            setStockValue(key, 0);
        });
        ctl.appendChild(zeroBtn);

        var input = document.createElement('input');
        input.type = 'text';
        input.inputMode = 'numeric';
        input.pattern = '[0-9]*';
        input.className = 'ws-num pretty-input ws-owned-input';
        input.setAttribute('data-res-key', key);
        input.setAttribute('aria-label', format(i18n.ownedLabel, {name: meta.name}));
        input.value = String(owned);
        input.addEventListener('input', function () {
            setStockValue(key, input.value);
        });
        input.addEventListener('change', function () {
            input.value = String(stock[key] || 0);
        });
        ctl.appendChild(input);

        var maxBtn = document.createElement('button');
        maxBtn.type = 'button';
        maxBtn.className = 'ws-step ws-step-max';
        maxBtn.textContent = i18n.maxButton || 'Max';
        maxBtn.setAttribute('aria-label', format(i18n.setMaxLabel, {name: meta.name}));
        maxBtn.addEventListener('click', function () {
            var target;
            if (context === 'card') {
                var row = (cardRows[itemId] || []).filter(function (r) {
                    return keyOf(r.ankama_id, r.subtype) === key;
                })[0];
                var perUnit = row ? row.quantity : 0;
                target = Math.max(stock[key] || 0, perUnit * (multipliers[itemId] || 1));
            } else if (context === 'subrecipe') {
                target = Math.max(stock[key] || 0, getNeed());
            } else {
                target = liveTotalNeed(key);
            }
            setStockValue(key, target);
        });
        ctl.appendChild(maxBtn);

        li.appendChild(ctl);

        var extra = null;
        var sharedNote = null;
        if (context === 'card') {
            sharedNote = document.createElement('div');
            sharedNote.className = 'ws-row-shared';
            sharedNote.hidden = true;
            li.appendChild(sharedNote);
        } else if (context === 'list') {
            extra = document.createElement('div');
            extra.className = 'ws-row-extra';
            var missingSpan = document.createElement('span');
            missingSpan.className = 'ws-row-missing';
            var usedBySpan = document.createElement('span');
            usedBySpan.className = 'ws-row-usedby';
            extra.appendChild(missingSpan);
            extra.appendChild(usedBySpan);
            li.appendChild(extra);
            li.appendChild(buildSourceDisclosure(key));
        }

        var entry = {
            el: li,
            input: input,
            needIcon: needIcon,
            needText: needText,
            nameEl: nameEl,
            sharedNote: sharedNote,
            extra: extra,
            meta: meta,
            getNeed: getNeed,
            context: context
        };
        registerRow(key, entry);
        return entry;
    }

    var STATE_ICON = {done: 'fm-ico-check', part: 'fm-ico-warn', none: 'fm-ico-close'};

    function updateRow(entry) {
        var key = entry.el.getAttribute('data-res-key');
        var owned = stock[key] || 0;
        var need = entry.getNeed();
        var state = rowState(owned, need);

        entry.el.setAttribute('data-state', state);
        entry.needIcon.className = 'fm-ico ' + (STATE_ICON[state] || '');
        entry.needText.textContent = formatQuantity(owned) + ' / ' + formatQuantity(need);
        entry.nameEl.classList.toggle('ws-row-name-done', state === 'done');

        if (document.activeElement !== entry.input) {
            entry.input.value = String(owned);
        }

        if (entry.context === 'card' && entry.sharedNote) {
            var total = liveTotalNeed(key);
            if (state === 'done' && total > owned) {
                entry.sharedNote.hidden = false;
                entry.sharedNote.textContent = format(i18n.sharedNote, {
                    total: formatQuantity(total),
                    missing: formatQuantity(stillMissing(total, owned))
                });
            } else {
                entry.sharedNote.hidden = true;
                entry.sharedNote.textContent = '';
            }
        }

        if (entry.context === 'list' && entry.extra) {
            var missing = stillMissing(need, owned);
            entry.extra.querySelector('.ws-row-missing').textContent =
                format(i18n.stillMissingLabel, {count: formatQuantity(missing)});
            entry.extra.querySelector('.ws-row-usedby').textContent =
                format(i18n.usedByLabel, {count: liveCards(key).length});
        }
    }

    function refreshCardFooter(itemId) {
        var card = cardsById[itemId];
        if (!card || removedIds[itemId] || card.dataset.missing === '1') {
            return;
        }
        var rows = cardRowsWithState(itemId);
        var state = cardState(rows);
        var progress = card.querySelector('.ws-progress');
        var progressBar = progress ? progress.querySelector('span') : null;
        var status = card.querySelector('.ws-status');
        var statusIcon = status ? status.querySelector('.fm-ico') : null;
        var statusText = status ? status.querySelector('.ws-status-text') : null;
        var craftBtn = card.querySelector('.ws-craft-btn');
        if (craftBtn) {
            craftBtn.hidden = state !== 'done';
        }

        if (state === 'norecipe') {
            card.removeAttribute('data-state');
            var bulk = card.querySelector('.ws-card-bulk');
            if (bulk) {
                bulk.hidden = true;
            }
            if (progress) {
                progress.hidden = true;
            }
            if (statusIcon) {
                statusIcon.className = 'fm-ico';
                statusIcon.hidden = true;
            }
            if (statusText) {
                statusText.textContent = i18n.noRecipe || '';
            }
            return;
        }

        card.setAttribute('data-state', state);

        var doneCount = rows.filter(function (r) {
            return rowState(r.owned, r.need) === 'done';
        }).length;
        var pct = rows.length ? Math.round((doneCount / rows.length) * 100) : 0;

        if (progress) {
            progress.hidden = false;
            progress.setAttribute('aria-valuenow', String(pct));
            var name = card.querySelector('.ws-name');
            if (name) {
                progress.setAttribute('aria-label', name.textContent.trim());
            }
            progress.setAttribute('aria-valuetext', doneCount + ' / ' + rows.length);
            if (progressBar) {
                progressBar.style.width = pct + '%';
            }
        }

        if (statusIcon) {
            statusIcon.hidden = false;
        }
        if (state === 'done') {
            if (statusIcon) {
                statusIcon.className = 'fm-ico fm-ico-check';
            }
            if (statusText) {
                statusText.textContent = i18n.ready || '';
            }
        } else if (state === 'none') {
            if (statusIcon) {
                statusIcon.className = 'fm-ico fm-ico-close';
            }
            if (statusText) {
                statusText.textContent = i18n.notStarted || '';
            }
        } else {
            if (statusIcon) {
                statusIcon.className = 'fm-ico fm-ico-warn';
            }
            if (statusText) {
                statusText.textContent = format(i18n.progress, {
                    done: formatQuantity(doneCount), total: formatQuantity(rows.length)
                });
            }
        }
    }

    function cardStateForFilter(itemId) {
        var card = cardsById[itemId];
        if (!card || removedIds[itemId]) {
            return 'norecipe';
        }
        if (card.dataset.missing === '1') {
            return 'norecipe';
        }
        return cardState(cardRowsWithState(itemId));
    }

    function updateFilterChipCounts(counts) {
        var spans = {
            all: document.getElementById('ws-chip-all'),
            ready: document.getElementById('ws-chip-ready'),
            progress: document.getElementById('ws-chip-progress'),
            notstarted: document.getElementById('ws-chip-notstarted')
        };
        Object.keys(spans).forEach(function (key) {
            if (spans[key]) {
                spans[key].textContent = String(counts[key] || 0);
            }
        });
    }

    function refreshHeading() {
        var el = document.getElementById('ws-meta-count');
        var forms = jsonData('ws-meta-forms-data') || [];
        var kept = Object.keys(cardsById).filter(function (itemId) { return !removedIds[itemId]; });
        var form = forms[Math.min(kept.length, 2)];
        if (el && form) {
            el.textContent = format(form, {
                count: formatQuantity(kept.length),
                units: formatQuantity(kept.reduce(function (sum, itemId) {
                    return sum + multipliers[itemId];
                }, 0))
            });
        }
    }

    function refreshSummary() {
        refreshHeading();
        var el = document.getElementById('ws-summary');
        var totalCards = 0;
        var readyCards = 0;
        var filterStates = [];
        Object.keys(cardsById).forEach(function (itemId) {
            var card = cardsById[itemId];
            if (removedIds[itemId]) {
                card.hidden = true;
                return;
            }
            var state = cardStateForFilter(itemId);
            if (state !== 'norecipe') {
                totalCards++;
            }
            filterStates.push(state);
            if (state === 'done') {
                readyCards++;
            }
            card.hidden = !cardMatchesFilter(state, currentFilter) && !card.contains(document.activeElement);
        });

        var missingResources = 0;
        Object.keys(resourceIndex).forEach(function (key) {
            if (stillMissing(liveTotalNeed(key), stock[key] || 0) > 0) {
                missingResources++;
            }
        });

        if (el) {
            var readyText = format(i18n.summaryReady, {ready: readyCards, total: totalCards});
            var missingText = format(i18n.summaryMissing, {count: formatQuantity(missingResources)});
            el.textContent = totalCards ? (readyText + '  ·  ' + missingText) : '';
        }

        updateFilterChipCounts(filterCounts(filterStates));
    }

    function refreshKey(key) {
        (rowElsByKey[key] || []).forEach(updateRow);
        cascadeSubrecipe(key);
        var entry = resourceIndex[key];
        if (entry) {
            Object.keys(entry.items).forEach(refreshCardFooter);
        }
        refreshSummary();
        applyHideGathered(hideGathered);
    }

    function setStockValue(key, raw) {
        stock[key] = clampOwned(raw, maxOwned);
        editSeq++;
        pendingKeys[key] = editSeq;
        delete refusedSaves[key];
        refreshKey(key);
        scheduleSave();
    }

    function scheduleSave() {
        clearTimeout(saveTimer);
        saveTimer = setTimeout(flushSave, SAVE_DEBOUNCE_MS);
    }

    function stockUpdatesFor(keys) {
        return keys.map(function (key) {
            var sep = key.lastIndexOf(':');
            return {
                ingredient_ankama_id: parseInt(key.slice(0, sep), 10),
                subtype: key.slice(sep + 1),
                owned: stock[key] || 0,
                previous_owned: savedStock[key] || 0
            };
        });
    }

    function qtyUrl(itemId) {
        return cfg.setQtyUrlBase
            + cardsById[itemId].querySelector('.ws-qty-input').getAttribute('data-workshop-id') + '/';
    }

    function notRefused(key) {
        return !refusedSaves[key];
    }

    function nextBatch() {
        var keys = Object.keys(pendingKeys).filter(notRefused);
        if (keys.length) {
            return {keys: chunkKeys(keys, maxKeysPerRequest)[0], pending: pendingKeys};
        }
        keys = Object.keys(pendingQty).filter(notRefused);
        return keys.length ? {keys: [keys[0]], pending: pendingQty} : null;
    }

    function sendBatch(batch) {
        if (batch.pending === pendingKeys) {
            return sendJson(cfg.stockUrl, {updates: stockUpdatesFor(batch.keys)});
        }
        return sendForm(qtyUrl(batch.keys[0]), {quantity: multipliers[batch.keys[0]]}, saveSignal);
    }

    function flushSave() {
        var batch = nextBatch();
        if (!batch || saving) {
            return;
        }
        clearTimeout(saveTimer);
        var sentSeq = {};
        batch.keys.forEach(function (key) {
            sentSeq[key] = batch.pending[key];
        });
        saving = true;
        sendBatch(batch).then(function (result) {
            var problem = saveProblem(result);
            saving = false;
            if (!problem) {
                failedSaves = 0;
                batch.keys.forEach(function (key) {
                    if (batch.pending[key] === sentSeq[key]) {
                        delete batch.pending[key];
                    }
                });
            }
            var conflicts = result.data.conflicts || [];
            if (batch.pending === pendingKeys) {
                conflicts.forEach(function (key) {
                    delete pendingKeys[key];
                });
                mergeStockResult(result.data.stock, true);
                var others = {};
                if (conflicts.length) {
                    var all = result.data.all_stock || {};
                    Object.keys(Object.assign({}, stock, all)).forEach(function (key) {
                        if (!pendingKeys[key] && batch.keys.indexOf(key) === -1) {
                            others[key] = all[key] || 0;
                        }
                    });
                    mergeStockResult(others);
                }
                conflicts.concat(Object.keys(others)).forEach(function (key) {
                    (rowElsByKey[key] || []).forEach(function (row) {
                        row.input.value = String(stock[key] || 0);
                    });
                    refreshKey(key);
                });
            }
            if (problem) {
                batch.keys = batch.keys.filter(function (key) {
                    return conflicts.indexOf(key) === -1;
                });
                saveFailed(problem, batch, result.data.error);
            } else if (conflicts.length) {
                dropWaiting();
            }
            if (conflicts.length) {
                announce(i18n.stockChanged || '');
            }
            if (problem) {
                return;
            }
            if (nextBatch()) {
                scheduleSave();
            } else if (!hasUnsavedEdits()) {
                saveTrouble = null;
                if (!conflicts.length) {
                    announce(i18n.saved || '');
                }
            } else {
                saveTrouble = {kind: 'refused', text: saveTrouble && saveTrouble.text};
                dropWaiting();
            }
            showUnsaved();
            runWaiting();
        }).catch(function () {
            saving = false;
            saveFailed('network', batch);
        });
    }

    // A craft reads the stock on the server, so the counts typed before it must be saved first.
    function afterSaves(run, dropped) {
        if (hasUnsavedTrouble()) {
            dropped();
            return;
        }
        waitingForSaves.push({run: run, dropped: dropped});
        flushSave();
        runWaiting();
    }

    function runWaiting() {
        if (saving || nextBatch()) {
            return;
        }
        if (!waitingForSaves.length) {
            if (reloadAfterAdd && !hasUnsavedEdits()) {
                window.location.reload();
            }
            return;
        }
        saving = true;
        waitingForSaves.shift().run().then(function () {
            saving = false;
            if (nextBatch()) {
                scheduleSave();
            }
            runWaiting();
        });
    }

    function dropWaiting() {
        waitingForSaves.splice(0).forEach(function (waiting) {
            waiting.dropped();
        });
    }

    function saveFailed(problem, batch, serverText) {
        saveTrouble = {kind: problem, text: serverText};
        dropWaiting();
        announce('');
        if (problem === 'refused') {
            batch.keys.forEach(function (key) {
                refusedSaves[key] = true;
            });
            if (nextBatch()) {
                scheduleSave();
            }
        } else if (problem !== 'session' && failedSaves < MAX_SAVE_RETRIES) {
            failedSaves++;
            clearTimeout(saveTimer);
            saveTimer = setTimeout(flushSave, 3000 * failedSaves);
        }
        showUnsaved();
    }

    function hasUnsavedEdits() {
        return Object.keys(pendingKeys).length > 0 || Object.keys(pendingQty).length > 0;
    }

    function unsavedNames() {
        return Object.keys(pendingKeys).map(function (key) {
            var row = (rowElsByKey[key] || [])[0];
            return (row ? row.meta.name : key) + ' (' + formatQuantity(stock[key] || 0) + ')';
        }).concat(Object.keys(pendingQty).map(function (itemId) {
            return cardsById[itemId].querySelector('.ws-name').textContent.trim()
                + ' \u00d7 ' + multipliers[itemId];
        }));
    }

    function settleTrouble() {
        if (!hasUnsavedEdits()) {
            saveTrouble = null;
        }
    }

    function showUnsaved() {
        var box = document.getElementById('ws-unsaved');
        var names = saveTrouble ? unsavedNames() : [];
        var hadFocus = box.contains(document.activeElement);
        box.hidden = !names.length;
        if (box.hidden) {
            if (hadFocus) {
                document.getElementById('ws-save-status').focus({preventScroll: true});
            }
            return;
        }
        var why = {
            network: i18n.noAnswer,
            session: i18n.sessionEnded,
            refused: saveTrouble.text || i18n.refused
        }[saveTrouble.kind];
        setText('ws-unsaved-what', format(i18n.notSaved || '', {names: unsavedSummary(names)}));
        setText('ws-unsaved-why', why || '');
        document.getElementById('ws-unsaved-login').hidden = saveTrouble.kind !== 'session';
    }

    function setText(id, text) {
        var el = document.getElementById(id);
        if (el.textContent !== text) {
            el.textContent = text;
        }
    }

    function retryUnsaved() {
        if (saving || !saveTrouble) {
            return;
        }
        refusedSaves = {};
        failedSaves = 0;
        setText('ws-unsaved-why', i18n.loading || '');
        if (saveTrouble.kind !== 'session') {
            flushSave();
            return;
        }
        saving = true;
        refreshToken().then(function () {
            saving = false;
            flushSave();
        });
    }

    function hasUnsavedTrouble() {
        if (!saveTrouble) {
            return false;
        }
        document.getElementById('ws-unsaved-retry').focus();
        return true;
    }

    function wireUnsaved() {
        document.getElementById('ws-unsaved-retry').addEventListener('click', retryUnsaved);
        window.addEventListener('online', retryUnsaved);
        window.addEventListener('beforeunload', function (e) {
            if (saveTrouble) {
                e.preventDefault();
                e.returnValue = '';
            }
        });
    }

    function flushPendingOnUnload() {
        var keys = Object.keys(pendingKeys);
        chunkKeys(keys, maxKeysPerRequest).forEach(function (chunk) {
            try {
                fetch(cfg.stockUrl, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrf,
                        'X-Requested-With': 'XMLHttpRequest'
                    },
                    body: JSON.stringify({updates: stockUpdatesFor(chunk)}),
                    keepalive: true
                });
            } catch (e) {}
        });
        Object.keys(pendingQty).forEach(function (itemId) {
            fetch(qtyUrl(itemId), {
                method: 'POST',
                headers: {'X-Requested-With': 'XMLHttpRequest'},
                body: new URLSearchParams({
                    quantity: multipliers[itemId], csrfmiddlewaretoken: csrf}),
                keepalive: true
            }).catch(function () {});
        });
    }

    function sortedResourceTotals() {
        return resourceTotals.slice().sort(function (a, b) {
            var aKey = keyOf(a.ankama_id, a.subtype);
            var bKey = keyOf(b.ankama_id, b.subtype);
            var aMissing = stillMissing(a.quantity, stock[aKey] || 0) > 0 ? 0 : 1;
            var bMissing = stillMissing(b.quantity, stock[bKey] || 0) > 0 ? 0 : 1;
            if (aMissing !== bMissing) {
                return aMissing - bMissing;
            }
            return String(a.name || '').localeCompare(String(b.name || ''));
        });
    }

    function onceReleased(work) {
        if (!pointerHeld) {
            setTimeout(work, 0);
            return;
        }
        afterRelease.push(work);
    }

    function trackPointer() {
        document.addEventListener('pointerdown', function () {
            pointerHeld = true;
        }, true);
        ['pointerup', 'pointercancel'].forEach(function (name) {
            document.addEventListener(name, function () {
                pointerHeld = false;
                afterRelease.splice(0).forEach(function (work) {
                    setTimeout(work, 0);
                });
            }, true);
        });
    }

    function buildCards() {
        document.querySelectorAll('.ws-card').forEach(function (card) {
            var itemId = card.dataset.itemId;
            cardsById[itemId] = card;
            card.addEventListener('focusout', function (event) {
                if (currentFilter !== 'all' && !card.contains(event.relatedTarget)) {
                    onceReleased(refreshSummary);
                }
            });
            var qtyInput = card.querySelector('.ws-qty-input');
            multipliers[itemId] = clampQuantity(qtyInput ? qtyInput.value : 1);
            if (qtyInput) {
                qtyInput.value = String(multipliers[itemId]);
                qtyInput.addEventListener('input', function () {
                    onQuantityChange(card, qtyInput);
                });
                qtyInput.addEventListener('change', function () {
                    qtyInput.value = String(multipliers[itemId]);
                });
            }

            var removeBtn = card.querySelector('.ws-remove');
            if (removeBtn) {
                removeBtn.addEventListener('click', function () {
                    var workshopId = removeBtn.getAttribute('data-workshop-id');
                    postForm(cfg.removeUrlBase + workshopId + '/').then(function (resp) {
                        if (resp && resp.success) {
                            delete pendingQty[itemId];
                            settleTrouble();
                            keepRemoved(card, itemId);
                            window.location.reload();
                        } else {
                            announce((resp && resp.error) || i18n.saveError || '');
                        }
                    }).catch(function () {
                        announce(i18n.saveError || '');
                    });
                });
            }

            var resList = card.querySelector('.ws-res');
            if (!resList) {
                return;
            }
            (cardRows[itemId] || []).forEach(function (row) {
                var key = keyOf(row.ankama_id, row.subtype);
                var getNeed = (function (rowQuantity) {
                    return function () {
                        return rowQuantity * (multipliers[itemId] || 1);
                    };
                })(row.quantity || 0);
                var entry = buildRowElement(key, row, getNeed, 'card', itemId);
                resList.appendChild(entry.el);
                if (row.craftable) {
                    entry.el.appendChild(buildSubrecipeDisclosure(key, row, getNeed, 1, []));
                }
            });
        });
    }

    function onQuantityChange(card, qtyInput) {
        var itemId = card.dataset.itemId;
        var typed = qtyInput.value.trim();
        if (typed && !/^[+-]?\d+$/.test(typed)) {
            return;
        }
        multipliers[itemId] = clampQuantity(qtyInput.value);

        var keys = {};
        (cardRows[itemId] || []).forEach(function (row) {
            keys[keyOf(row.ankama_id, row.subtype)] = true;
        });
        Object.keys(keys).forEach(refreshKey);
        refreshHeading();

        editSeq++;
        pendingQty[itemId] = editSeq;
        delete refusedSaves[itemId];
        scheduleSave();
    }

    function buildShoppingList() {
        var list = document.getElementById('ws-shopping-list');
        if (!list) {
            return;
        }
        sortedResourceTotals().forEach(function (item) {
            var key = keyOf(item.ankama_id, item.subtype);
            var entry = buildRowElement(key, item, function () {
                return liveTotalNeed(key);
            }, 'list', null);
            list.appendChild(entry.el);
        });
    }

    function shoppingListSnapshot() {
        var list = document.getElementById('ws-shopping-list');
        var rows = list ? list.querySelectorAll('.ws-row') : [];
        return Array.prototype.map.call(rows, function (row) {
            var key = row.getAttribute('data-res-key');
            var item = resourceTotalsByKey[key] || {};
            var needed = liveTotalNeed(key);
            var owned = stock[key] || 0;
            return {
                name: item.name || '',
                needed: needed,
                owned: owned,
                missing: stillMissing(needed, owned)
            };
        }).filter(function (item) { return item.needed > 0; });
    }

    function copyTextToClipboardFallback(text) {
        return new Promise(function (resolve, reject) {
            try {
                var textarea = document.createElement('textarea');
                textarea.value = text;
                textarea.setAttribute('readonly', '');
                textarea.style.position = 'fixed';
                textarea.style.left = '-9999px';
                document.body.appendChild(textarea);
                textarea.select();
                textarea.setSelectionRange(0, textarea.value.length);
                var ok = document.execCommand('copy');
                document.body.removeChild(textarea);
                if (ok) {
                    resolve();
                } else {
                    reject(new Error('copy command failed'));
                }
            } catch (e) {
                reject(e);
            }
        });
    }

    function copyTextToClipboard(text) {
        try {
            if (navigator.clipboard && navigator.clipboard.writeText) {
                return navigator.clipboard.writeText(text).catch(function () {
                    return copyTextToClipboardFallback(text);
                });
            }
        } catch (e) {
            // fall through to the textarea fallback below
        }
        return copyTextToClipboardFallback(text);
    }

    function downloadCsv(csvText, filename) {
        try {
            var blob = new Blob([csvText], {type: 'text/csv;charset=utf-8;'});
            var url = URL.createObjectURL(blob);
            var link = document.createElement('a');
            link.href = url;
            link.download = filename;
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
            setTimeout(function () {
                URL.revokeObjectURL(url);
            }, 1000);
        } catch (e) {
            announceExport(i18n.saveError || '');
        }
    }

    function announceExport(text) {
        var el = document.getElementById('ws-export-status');
        if (el) {
            el.textContent = text || '';
        }
    }

    function wireExportButtons() {
        var copyBtn = document.getElementById('ws-copy-missing');
        var csvBtn = document.getElementById('ws-download-csv');

        if (copyBtn) {
            copyBtn.addEventListener('click', function () {
                var text = buildMissingListText(shoppingListSnapshot());
                if (!text) {
                    announceExport(i18n.copyNothing || '');
                    return;
                }
                copyTextToClipboard(text).then(function () {
                    announceExport(i18n.copySuccess || '');
                }).catch(function () {
                    announceExport(i18n.copyError || '');
                });
            });
        }

        if (csvBtn) {
            csvBtn.addEventListener('click', function () {
                var csv = buildMissingListCsv(shoppingListSnapshot(), {
                    name: i18n.csvHeaderName || '',
                    needed: i18n.csvHeaderNeeded || '',
                    owned: i18n.csvHeaderOwned || '',
                    missing: i18n.csvHeaderMissing || ''
                }, csvSeparatorFor(document.documentElement.lang));
                downloadCsv(csv, 'workshop-shopping-list.csv');
            });
        }
    }

    function loadHideGathered() {
        try {
            return hideGatheredFromStored(localStorage.getItem('wsHideGathered'));
        } catch (e) {
            return true;
        }
    }

    function saveHideGathered(value) {
        try {
            localStorage.setItem('wsHideGathered', value ? '1' : '0');
        } catch (e) {}
    }

    function applyHideGathered(hidden) {
        hideGathered = hidden;
        var list = document.getElementById('ws-shopping-list');
        var emptyMsg = document.getElementById('ws-shopping-empty');
        if (!list) {
            return;
        }
        var visibleCount = 0;
        var active = document.activeElement;
        Array.prototype.forEach.call(list.querySelectorAll('.ws-row'), function (row) {
            var key = row.getAttribute('data-res-key');
            var need = liveTotalNeed(key);
            var gathered = stillMissing(need, stock[key] || 0) === 0;
            var hide = !need || shoppingRowHidden(hidden, gathered, !!active && row.contains(active));
            row.hidden = hide;
            if (!hide) {
                visibleCount++;
            }
        });
        if (emptyMsg) {
            if (!resourceTotals.length) {
                emptyMsg.hidden = false;
                emptyMsg.textContent = i18n.noRecipeData || '';
            } else if (!visibleCount) {
                emptyMsg.hidden = false;
                emptyMsg.textContent = i18n.nothingMissing || '';
            } else {
                emptyMsg.hidden = true;
            }
        }
    }

    function cardSortRecord(itemId) {
        var card = cardsById[itemId];
        var nameEl = card.querySelector('.ws-name');
        return {
            itemId: itemId,
            order: parseInt(card.getAttribute('data-order'), 10) || 0,
            level: parseInt(card.getAttribute('data-level'), 10) || 0,
            name: nameEl ? nameEl.textContent.trim() : '',
            state: cardStateForFilter(itemId)
        };
    }

    function applySort() {
        var list = document.getElementById('ws-list');
        if (!list) {
            return;
        }
        var records = Object.keys(cardsById).map(cardSortRecord);
        sortCards(records, currentSort).forEach(function (record) {
            list.appendChild(cardsById[record.itemId]);
        });
    }

    function loadSort() {
        try {
            var value = localStorage.getItem(SORT_STORAGE_KEY);
            return (value === 'level' || value === 'name' || value === 'state')
                ? value : 'added';
        } catch (e) {
            return 'added';
        }
    }

    function saveSort(value) {
        try {
            localStorage.setItem(SORT_STORAGE_KEY, value);
        } catch (e) {}
    }

    function wireSortSelect() {
        var select = document.getElementById('ws-sort-select');
        if (!select) {
            return;
        }
        select.value = currentSort;
        select.addEventListener('change', function () {
            currentSort = select.value;
            saveSort(currentSort);
            applySort();
        });
    }

    function wireFilterChips() {
        var chips = document.querySelectorAll('.ws-chip');
        chips.forEach(function (chip) {
            chip.addEventListener('click', function () {
                currentFilter = chip.getAttribute('data-filter');
                chips.forEach(function (c) {
                    c.setAttribute('aria-pressed', c === chip ? 'true' : 'false');
                });
                refreshSummary();
            });
        });
    }

    function wireCardBulkButtons() {
        document.querySelectorAll('.ws-all-zero').forEach(function (btn) {
            btn.addEventListener('click', function () {
                var itemId = btn.getAttribute('data-item-id');
                (cardRows[itemId] || []).forEach(function (row) {
                    setStockValue(keyOf(row.ankama_id, row.subtype), 0);
                });
            });
        });
        document.querySelectorAll('.ws-all-max').forEach(function (btn) {
            btn.addEventListener('click', function () {
                var itemId = btn.getAttribute('data-item-id');
                (cardRows[itemId] || []).forEach(function (row) {
                    var key = keyOf(row.ankama_id, row.subtype);
                    var need = (row.quantity || 0) * (multipliers[itemId] || 1);
                    setStockValue(key, Math.max(stock[key] || 0, need));
                });
            });
        });
    }

    function mergeStockResult(stockResult, savedEdit) {
        Object.keys(stockResult || {}).forEach(function (key) {
            if (savedEdit || !pendingKeys[key]) {
                savedStock[key] = stockResult[key];
            }
            if (!pendingKeys[key]) {
                stock[key] = stockResult[key];
            }
        });
    }

    function refreshItemKeys(itemId) {
        (cardRows[itemId] || []).forEach(function (row) {
            refreshKey(keyOf(row.ankama_id, row.subtype));
        });
    }

    function undoCraft(itemId, workshopId) {
        return postForm(cfg.uncraftUrlBase + workshopId + '/').then(function (resp) {
            if (resp && resp.success) {
                delete removedIds[itemId];
                multipliers[itemId] = resp.quantity;
                mergeStockResult(resp.stock);
                var card = cardsById[itemId];
                // The server deletes a card a craft emptied, and undo recreates it under a new id.
                var newId = resp.workshop_item_id != null
                    ? String(resp.workshop_item_id) : workshopId;
                if (card) {
                    card.setAttribute('data-workshop-id', newId);
                    var qtyInput = card.querySelector('.ws-qty-input');
                    if (qtyInput) {
                        qtyInput.value = String(resp.quantity);
                        qtyInput.setAttribute('data-workshop-id', newId);
                    }
                    var removeBtn = card.querySelector('.ws-remove');
                    if (removeBtn) {
                        removeBtn.setAttribute('data-workshop-id', newId);
                    }
                    var craftBtn = card.querySelector('.ws-craft-btn');
                    if (craftBtn) {
                        craftBtn.setAttribute('data-workshop-id', newId);
                    }
                }
                refreshItemKeys(itemId);
                applySort();
                announce(i18n.restored || '');
            } else {
                announce((resp && resp.error) || i18n.saveError || '');
            }
        }).catch(function () {
            announce(i18n.saveError || '');
        });
    }

    function keepRemoved(card, itemId) {
        if (card.dataset.missing === '1') {
            return;
        }
        try {
            sessionStorage.setItem(REMOVED_STORAGE_KEY, JSON.stringify({
                page: window.location.pathname,
                item: itemId,
                quantity: multipliers[itemId],
                name: card.querySelector('.ws-name').textContent.trim()
            }));
        } catch (e) {}
    }

    function offerRemovedBack() {
        var removed = null;
        try {
            removed = JSON.parse(sessionStorage.getItem(REMOVED_STORAGE_KEY));
            sessionStorage.removeItem(REMOVED_STORAGE_KEY);
        } catch (e) {}
        if (!removed || removed.page !== window.location.pathname) {
            return;
        }
        announceUndo(format(i18n.removed, {name: removed.name}), function () {
            afterSaves(function () {
                return postForm(cfg.addUrl, {item_id: removed.item, quantity: removed.quantity}).then(function (resp) {
                    if (resp && resp.success) {
                        window.location.reload();
                    } else {
                        announce((resp && resp.error) || i18n.saveError || '');
                    }
                }).catch(function () {
                    announce(i18n.saveError || '');
                });
            }, function () {});
        });
    }

    function wireCraftButtons() {
        document.querySelectorAll('.ws-craft-btn').forEach(function (btn) {
            btn.addEventListener('click', function () {
                var workshopId = btn.getAttribute('data-workshop-id');
                var itemId = btn.getAttribute('data-item-id');
                var card = cardsById[itemId];
                var qtyInput = card ? card.querySelector('.ws-qty-input') : null;
                function setBusy(busy) {
                    btn.disabled = busy;
                    if (qtyInput) {
                        qtyInput.disabled = busy;
                    }
                }
                setBusy(true);
                afterSaves(function () {
                    return postForm(cfg.craftUrlBase + workshopId + '/').then(function (resp) {
                        if (resp && resp.success) {
                            mergeStockResult(resp.stock);
                            delete pendingQty[itemId];
                            if (resp.removed) {
                                removedIds[itemId] = true;
                                multipliers[itemId] = 0;
                            } else {
                                multipliers[itemId] = resp.quantity;
                                if (qtyInput) {
                                    qtyInput.value = String(resp.quantity);
                                }
                            }
                            refreshItemKeys(itemId);
                            applySort();
                            announceUndo(i18n.crafted || '', function () {
                                afterSaves(function () {
                                    return undoCraft(itemId, workshopId);
                                }, function () {});
                            });
                        } else {
                            announce((resp && resp.error) || i18n.saveError || '');
                        }
                    }).catch(function () {
                        announce(i18n.saveError || '');
                    }).finally(function () {
                        setBusy(false);
                    });
                }, function () {
                    setBusy(false);
                });
            });
        });
    }

    function wireResetStock() {
        var btn = document.getElementById('ws-reset-stock');
        if (!btn) {
            return;
        }
        btn.addEventListener('click', function () {
            if (!window.confirm(i18n.resetConfirm || '')) {
                return;
            }
            postForm(cfg.resetStockUrl).then(function (resp) {
                if (resp && resp.success) {
                    pendingKeys = {};
                    settleTrouble();
                    window.location.reload();
                } else {
                    announce((resp && resp.error) || i18n.saveError || '');
                }
            }).catch(function () {
                announce(i18n.saveError || '');
            });
        });
    }

    function wireSearch() {
        var input = document.getElementById('ws-search-input');
        var results = document.getElementById('ws-search-results');
        if (!input || !results) {
            return;
        }
        var timer = null;
        var searchNumber = 0;

        function hideResults() {
            clearTimeout(timer);
            searchNumber++;
            results.hidden = true;
            results.innerHTML = '';
        }

        function addSearchResult(item) {
            hideResults();
            input.focus();
            postForm(cfg.addUrl, {item_id: item.id, quantity: 1}).then(function (resp) {
                if (resp && resp.success) {
                    window.location.reload();
                } else {
                    announce((resp && resp.error) || i18n.saveError || '');
                }
            }).catch(function () {
                announce(i18n.saveError || '');
            });
        }

        function renderResults(items) {
            results.innerHTML = '';
            if (!items.length) {
                var empty = document.createElement('div');
                empty.className = 'ws-search-result';
                empty.textContent = i18n.noItemFound || '';
                results.appendChild(empty);
            }
            items.forEach(function (item) {
                var row = document.createElement('div');
                row.className = 'ws-search-result';
                row.setAttribute('role', 'button');
                row.setAttribute('tabindex', '0');
                if (item.image_url) {
                    var img = document.createElement('img');
                    img.src = item.image_url;
                    img.alt = '';
                    row.appendChild(img);
                }
                var label = document.createElement('span');
                label.textContent = item.level
                    ? item.name + ' (' + (item.rarity_name ? item.rarity_name + ', ' : '')
                        + item.level + ')' : item.name;
                row.appendChild(label);
                row.addEventListener('click', function () {
                    addSearchResult(item);
                });
                row.addEventListener('keydown', function (e) {
                    if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        addSearchResult(item);
                    }
                });
                results.appendChild(row);
            });
            results.hidden = false;
        }

        input.addEventListener('input', function () {
            var query = input.value.trim();
            if (query.length < 2) {
                hideResults();
                return;
            }
            clearTimeout(timer);
            var request = ++searchNumber;
            timer = setTimeout(function () {
                fetch(cfg.searchUrl + '?q=' + encodeURIComponent(query) + '&all_types=1&with_recipe=1', {
                    headers: {'X-Requested-With': 'XMLHttpRequest'}
                }).then(function (response) {
                    return response.json();
                }).then(function (data) {
                    if (request === searchNumber) renderResults(data.items || []);
                }).catch(function () {
                    if (request === searchNumber) hideResults();
                });
            }, 250);
        });

        function onEscape(e) {
            if (e.key === 'Escape') {
                hideResults();
                input.focus();
            }
        }
        input.addEventListener('keydown', onEscape);
        results.addEventListener('keydown', onEscape);

        document.addEventListener('click', function (e) {
            if (!results.contains(e.target) && e.target !== input) {
                hideResults();
            }
        });
    }

    function wireEvents() {
        var clearLink = document.getElementById('workshop_clear');
        if (clearLink) {
            clearLink.addEventListener('click', function (e) {
                e.preventDefault();
                if (!window.confirm(i18n.clearConfirm || '')) {
                    return;
                }
                postForm(cfg.clearUrl).then(function (resp) {
                    if (resp && resp.success) {
                        pendingQty = {};
                        settleTrouble();
                        window.location.reload();
                    } else {
                        announce((resp && resp.error) || i18n.saveError || '');
                    }
                }).catch(function () {
                    announce(i18n.saveError || '');
                });
            });
        }

        var toggle = document.getElementById('ws-hide-gathered-toggle');
        if (toggle) {
            toggle.checked = loadHideGathered();
            toggle.addEventListener('change', function () {
                saveHideGathered(toggle.checked);
                applyHideGathered(toggle.checked);
            });
        }
        trackPointer();
        var shoppingList = document.getElementById('ws-shopping-list');
        if (shoppingList) {
            shoppingList.addEventListener('focusout', function () {
                onceReleased(function () {
                    applyHideGathered(hideGathered);
                });
            });
        }

        wireResetStock();
        wireCardBulkButtons();
        wireCraftButtons();
        wireFilterChips();
        wireSortSelect();
        wireSearch();
        wireExportButtons();
        wireUnsaved();

        window.addEventListener('beforeunload', flushPendingOnUnload);
    }

    function refreshEverything() {
        Object.keys(rowElsByKey).forEach(function (key) {
            rowElsByKey[key].forEach(updateRow);
        });
        Object.keys(cardsById).forEach(refreshCardFooter);
        refreshSummary();
    }

    function init() {
        if (!document.getElementById('ws-list')) {
            offerRemovedBack();
            return;
        }
        currentSort = loadSort();
        buildResourceIndex();
        buildCards();
        buildShoppingList();
        refreshEverything();
        applySort();
        wireEvents();
        applyHideGathered(hideGathered);
        offerRemovedBack();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

    window.FashionWorkshop = pure;
})();
