// Comparison cart: collect builds from any page (localStorage) and compare them
// in one click. Shown as a small cart in the header -- hovering previews the
// builds, clicking compares them. Lightweight alternative to the old flow.
(function () {
    'use strict';

    var KEY = 'ffCompareTray';
    var MAX = 4;
    var cfg = window.COMPARE_TRAY_CONFIG || {apiBase: '', i18n: {}};
    var t = cfg.i18n || {};
    var hoverCapable = !(window.matchMedia && window.matchMedia('(hover: none)').matches);

    function esc(s) {
        return String(s == null ? '' : s)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;')
            .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }

    function normalizeBase(base) {
        return String(base || '').replace(/\/+$/, '');
    }

    function currentBase() {
        return normalizeBase(cfg.apiBase || '');
    }

    function storageKey() {
        return KEY + ':' + currentBase();
    }

    function buildBase(build) {
        if (build && build.base != null) {
            return normalizeBase(build.base);
        }
        return currentBase();
    }

    function read(key) {
        try {
            var arr = JSON.parse(localStorage.getItem(key) || '[]');
            return Array.isArray(arr) ? arr : [];
        } catch (e) {
            return [];
        }
    }

    function stored(key) {
        try {
            return localStorage.getItem(key);
        } catch (e) {
            return null;
        }
    }

    function load() {
        // An ABSENT versioned key means this reader predates the per-version
        // split and their tray still lives under the old shared one. An EMPTY
        // versioned key means they just emptied the tray. Branching on the
        // parsed list being empty could not tell the two apart, so Clear, and
        // removing the last build, wrote [] and then read the old list straight
        // back on the next render. save() never writes the legacy key, so it
        // never healed either: the tray could not be emptied at all.
        var arr = stored(storageKey()) === null
            ? read(KEY).filter(function (build) {
                  return buildBase(build) === currentBase();
              })
            : read(storageKey());
        return arr.filter(function (build) {
            return buildBase(build) === currentBase();
        });
    }

    function save(arr) {
        try {
            localStorage.setItem(storageKey(), JSON.stringify(arr));
            return true;
        } catch (e) {
            return false;
        }
    }

    function has(arr, id) {
        for (var i = 0; i < arr.length; i++) {
            if (String(arr[i].id) === String(id)) {
                return true;
            }
        }
        return false;
    }

    function add(build) {
        if (!build || !build.id) {
            return;
        }
        var arr = load();
        if (has(arr, build.id)) {
            flash(t.already || 'Already in comparison');
            return;
        }
        if (arr.length >= MAX) {
            flash(t.full || 'You can compare up to 4 builds');
            return;
        }
        build.base = buildBase(build);
        arr.push(build);
        if (!save(arr)) {
            flash(t.failed || 'Could not save', true);
            return;
        }
        render();
        flash(t.added || 'Added to comparison');
    }

    function remove(id) {
        save(load().filter(function (b) {
            return String(b.id) !== String(id);
        }));
        render();
    }

    function refocusRemove(index) {
        var buttons = document.querySelectorAll('[data-ct-remove]');
        var toggle = document.querySelector('.compare-cart-toggle');
        if (buttons.length) {
            if (toggle) {
                toggle.focus({preventScroll: true});
            }
            buttons[Math.min(index, buttons.length - 1)].focus();
        }
    }

    function clear() {
        save([]);
        render();
    }

    function go() {
        var arr = load();
        if (arr.length < 2) {
            flash(t.needTwo || 'Add at least 2 builds to compare');
            return;
        }
        var base = currentBase();
        var ids = arr.map(function (b) { return encodeURIComponent(b.id); });
        window.location.href = base + '/compare_sets/' + ids.join('/');
    }

    function removeLabel() {
        return (typeof gettext === 'function')
            ? gettext('Remove from the comparison') : 'Remove';
    }

    function rowHtml(b) {
        var av = b.avatar
            ? '<img src="' + esc(b.avatar) + '" alt="" class="cc-av">' : '';
        var lvl = b.level
            ? ' <span class="cc-lvl">' + esc(b.level) + '</span>' : '';
        return '<div class="cc-row">' + av +
            '<span class="cc-name">' + esc(b.name || ('#' + b.id)) + lvl + '</span>' +
            '<button type="button" class="cc-x" data-ct-remove="' + esc(b.id) +
            '" aria-label="' + esc(removeLabel()) + '">&times;</button></div>';
    }

    function render() {
        var cart = document.getElementById('compare-cart');
        var panel = document.getElementById('compare-cart-panel');
        if (!cart || !panel) {
            return;
        }
        var arr = load();
        var count = cart.querySelector('.cc-count');
        if (count) {
            count.textContent = arr.length;
        }
        if (!arr.length) {
            cart.hidden = true;
            cart.classList.remove('cc-open');
            panel.innerHTML = '';
            return;
        }
        cart.hidden = false;
        var canGo = arr.length >= 2;
        panel.innerHTML =
            '<div class="cc-title">' + esc(t.label || 'Comparison') + '</div>' +
            '<div class="cc-rows">' + arr.map(rowHtml).join('') + '</div>' +
            '<div class="cc-actions">' +
                '<button type="button" class="cc-go button-generic"' +
                    (canGo ? '' : ' disabled') + '>' +
                    esc(t.compare || 'Compare') + ' (' + arr.length + ')</button>' +
                '<button type="button" class="cc-clear">' +
                    esc(t.clear || 'Clear') + '</button>' +
            '</div>';
    }

    function flash(msg, failed) {
        var f = document.getElementById('cc-toast');
        if (!f) {
            f = document.createElement('div');
            f.id = 'cc-toast';
            document.body.appendChild(f);
        }
        f.className = failed ? 'cc-toast cc-toast-failed' : 'cc-toast';
        f.textContent = msg;
        f.classList.add('cc-toast-show');
        clearTimeout(f._t);
        f._t = setTimeout(function () {
            f.classList.remove('cc-toast-show');
        }, 1600);
    }

    document.addEventListener('focusout', function (e) {
        var cart = e.target.closest('#compare-cart');
        if (!cart || !e.relatedTarget || cart.contains(e.relatedTarget)) {
            return;
        }
        cart.classList.remove('cc-open');
        if (cart.matches(':hover')) {
            cart.classList.add('cc-left');
            cart.addEventListener('pointerleave', function () {
                cart.classList.remove('cc-left');
            }, {once: true});
        }
    });

    document.addEventListener('click', function (e) {
        var addBtn = e.target.closest('[data-compare-add]');
        if (addBtn) {
            e.preventDefault();
            add({
                id: addBtn.getAttribute('data-build-id'),
                name: addBtn.getAttribute('data-build-name'),
                cls: addBtn.getAttribute('data-build-cls'),
                level: addBtn.getAttribute('data-build-level'),
                avatar: addBtn.getAttribute('data-build-avatar'),
                base: addBtn.getAttribute('data-build-base')
            });
            return;
        }
        var rm = e.target.closest('[data-ct-remove]');
        if (rm) {
            e.preventDefault();
            var at = Array.prototype.indexOf.call(
                document.querySelectorAll('[data-ct-remove]'), rm);
            remove(rm.getAttribute('data-ct-remove'));
            if (e.detail === 0) {
                refocusRemove(at);
            }
            return;
        }
        if (e.target.closest('.cc-go')) {
            go();
            return;
        }
        if (e.target.closest('.cc-clear')) {
            clear();
            return;
        }
        if (e.target.closest('.compare-cart-toggle')) {
            var cart = document.getElementById('compare-cart');
            if (hoverCapable) {
                go();
            } else if (cart) {
                cart.classList.toggle('cc-open');
            }
            return;
        }
        var openCart = document.getElementById('compare-cart');
        if (openCart && !e.target.closest('#compare-cart')) {
            openCart.classList.remove('cc-open');
        }
    });

    // Keep the cart in sync when builds are added from another tab. Both keys:
    // storageKey() is the only one save() writes, so matching KEY alone made
    // this listener dead the day the tray went per-version, and KEY still has
    // to be watched for a tab whose tray has not been migrated yet.
    window.addEventListener('storage', function (e) {
        if (e.key === storageKey() || e.key === KEY) {
            render();
        }
    });

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', render);
    } else {
        render();
    }

    window.FashionCompareTray = {
        add: add,
        remove: remove,
        clear: clear,
        _storageKey: storageKey
    };
})();
