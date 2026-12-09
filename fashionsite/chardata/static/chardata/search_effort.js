(function() {
    function readStored(key) {
        try {
            return window.localStorage.getItem(key);
        } catch (e) {
            return null;
        }
    }

    function keep(storage, key, value) {
        try {
            window[storage].setItem(key, value);
        } catch (e) {
        }
    }

    function each(nodes, callback) {
        Array.prototype.forEach.call(nodes, callback);
    }

    function setupSlider() {
        var row = document.getElementById('setup-power-row');
        var range = document.getElementById('setup-power');
        if (!row || !range) {
            return;
        }
        var key = row.getAttribute('data-storage-key');
        var steps = row.querySelectorAll('.setup-power-step');
        var texts = row.querySelectorAll('.setup-power-text > [data-power]');

        function show(store) {
            var level = null;
            each(steps, function(step) {
                var on = step.getAttribute('data-index') === String(range.value);
                step.classList.toggle('setup-power-on', on);
                if (on) {
                    level = step.getAttribute('data-power');
                    range.setAttribute('aria-valuetext', step.textContent.trim());
                }
            });
            if (level === null) {
                return;
            }
            each(texts, function(text) {
                text.classList.toggle('setup-power-off', text.getAttribute('data-power') !== level);
            });
            if (store) {
                keep('localStorage', key, level);
            }
            if (typeof showChosenOptions === 'function') {
                showChosenOptions();
            }
        }

        var stored = readStored(key);
        each(steps, function(step) {
            if (step.getAttribute('data-power') === stored) {
                range.value = step.getAttribute('data-index');
            }
        });
        range.addEventListener('input', function() { show(true); });
        range.addEventListener('change', function() { show(true); });
        each(steps, function(step) {
            step.addEventListener('click', function() {
                range.value = step.getAttribute('data-index');
                show(true);
                range.focus();
            });
        });
        show(false);
    }

    function chainSearch() {
        var form = document.querySelector('form.infeasible-again[data-chain="1"]');
        if (!form) {
            return;
        }
        var rounds;
        try {
            rounds = JSON.parse(form.getAttribute('data-rounds'));
        } catch (e) {
            return;
        }
        var level = readStored(form.getAttribute('data-storage-key'));
        var total = rounds[level] || rounds[form.getAttribute('data-default')] || 1;
        var attempt = parseInt(form.getAttribute('data-attempt'), 10) || 0;
        if (attempt + 1 >= total) {
            return;
        }
        var chainKey = 'fm_search_chain:' + form.getAttribute('action');
        var last = null;
        try {
            last = window.sessionStorage.getItem(chainKey);
        } catch (e) {
            return;
        }
        if (attempt > 0 && last !== null && attempt <= Number(last)) {
            return;
        }
        keep('sessionStorage', chainKey, String(attempt));
        var text = form.getAttribute('data-round-text');
        var heading = document.querySelector('.loading .tailoring');
        if (text && heading) {
            var line = document.createElement('p');
            line.className = 'loading-round';
            line.setAttribute('align', 'center');
            line.textContent = text.replace('{round}', attempt + 2).replace('{rounds}', total);
            heading.parentNode.insertBefore(line, heading.nextSibling);
        }
        if (typeof form.requestSubmit === 'function') {
            form.requestSubmit();
        } else {
            if (typeof form.onsubmit === 'function') {
                form.onsubmit();
            }
            form.submit();
        }
    }

    function start() {
        setupSlider();
        chainSearch();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', start);
    } else {
        start();
    }
})();
