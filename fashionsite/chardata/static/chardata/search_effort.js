(function() {
    function readStored(key) {
        try {
            return window.localStorage.getItem(key);
        } catch (e) {
            return null;
        }
    }

    function keep(key, value) {
        try {
            window.localStorage.setItem(key, value);
        } catch (e) {
        }
    }

    function share(key, value, seconds) {
        var secure = window.location && window.location.protocol === 'https:' ? '; Secure' : '';
        document.cookie = key + '=' + encodeURIComponent(value) + '; path=/; max-age=' + seconds + '; SameSite=Lax' + secure;
    }

    function shared(key) {
        return ('; ' + String(document.cookie || '')).indexOf('; ' + key + '=') >= 0;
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
                keep(key, level);
            }
            if (store || chosen) {
                share(key, level, 31536000);
            } else if (shared(key)) {
                share(key, '', 0);
            }
            if (typeof showChosenOptions === 'function') {
                showChosenOptions();
            }
        }

        var stored = readStored(key);
        var chosen = false;
        each(steps, function(step) {
            if (step.getAttribute('data-power') === stored) {
                range.value = step.getAttribute('data-index');
                chosen = true;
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

    function start() {
        setupSlider();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', start);
    } else {
        start();
    }
})();
