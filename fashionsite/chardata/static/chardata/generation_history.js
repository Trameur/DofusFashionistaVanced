(function () {
    var list = document.querySelector('.solution-history-list');
    if (!list) {
        return;
    }
    var hideTimer = null;
    var filling = false;

    function clearMessages() {
        clearTimeout(hideTimer);
        list.querySelectorAll('.solution-history-message').forEach(function (message) {
            message.textContent = '';
        });
    }

    function say(title, text) {
        clearMessages();
        title.querySelector('.solution-history-message').textContent = text;
        hideTimer = setTimeout(clearMessages, 10000);
    }

    function send(title, url, field, value) {
        var body = new URLSearchParams();
        body.set('csrfmiddlewaretoken', title.querySelector('input[name=csrfmiddlewaretoken]').value);
        body.set(field, value);
        return fetch(url, {method: 'POST', body: body, credentials: 'same-origin'})
            .then(function (response) {
                return response.json().then(function (answer) {
                    if (!response.ok) {
                        throw answer.error;
                    }
                    return answer;
                });
            })
            .catch(function (error) {
                say(title, typeof error === 'string' ? error : list.dataset.error);
                return null;
            });
    }

    function toggleKept(button) {
        if (button.dataset.busy) {
            return;
        }
        button.dataset.busy = '1';
        clearMessages();
        var kept = button.getAttribute('aria-pressed') !== 'true';
        send(button.parentNode, button.dataset.url, 'kept', kept).then(function (answer) {
            delete button.dataset.busy;
            if (answer) {
                button.setAttribute('aria-pressed', answer.kept ? 'true' : 'false');
            }
        });
    }

    function nameOf(title) {
        return title.querySelector('.solution-history-entry-name');
    }

    function openRename(title) {
        clearMessages();
        var form = title.querySelector('form');
        form.hidden = false;
        title.classList.add('solution-history-renaming');
        form.elements.name.value = nameOf(title).textContent;
        form.elements.name.focus();
        form.elements.name.select();
    }

    function closeRename(title, refocus) {
        title.classList.remove('solution-history-renaming');
        title.querySelector('form').hidden = true;
        if (refocus) {
            title.querySelector('.solution-history-rename').focus();
        }
    }

    function saveName(title, refocus) {
        var form = title.querySelector('form');
        var value = form.elements.name.value;
        if (form.hidden || form.dataset.busy) {
            return;
        }
        if (value.trim() === nameOf(title).textContent) {
            closeRename(title, refocus);
            return;
        }
        form.dataset.busy = '1';
        send(title, form.getAttribute('action'), 'name', value).then(function (answer) {
            delete form.dataset.busy;
            if (answer) {
                nameOf(title).textContent = answer.name;
                closeRename(title, refocus);
            }
        });
    }

    function fillScores() {
        var waiting = list.querySelector('[data-score-url]');
        filling = !!waiting;
        if (!waiting) {
            return;
        }
        fetch(waiting.dataset.scoreUrl, {credentials: 'same-origin'})
            .then(function (response) {
                return response.ok ? response.json() : {html: ''};
            })
            .catch(function () {
                return {html: ''};
            })
            .then(function (answer) {
                waiting.outerHTML = answer.html;
                if (window.linkSpellTipPanels) {
                    window.linkSpellTipPanels(list);
                }
                fillScores();
            });
    }

    list.addEventListener('click', function (event) {
        var button = event.target.closest('.solution-history-icon');
        if (!button) {
            return;
        }
        if (button.classList.contains('solution-history-keep')) {
            toggleKept(button);
        } else {
            openRename(button.parentNode);
        }
    });
    list.addEventListener('submit', function (event) {
        if (event.target.classList.contains('solution-history-name-form')) {
            event.preventDefault();
            saveName(event.target.parentNode, true);
        }
    });
    list.addEventListener('focusout', function (event) {
        if (event.target.name === 'name') {
            saveName(event.target.form.parentNode, false);
        }
    });
    list.addEventListener('keydown', function (event) {
        if (event.key !== 'Escape') {
            return;
        }
        clearMessages();
        if (event.target.name === 'name') {
            event.preventDefault();
            closeRename(event.target.form.parentNode, true);
        }
    });
    window.fillHistoryScores = function () {
        if (!filling) {
            fillScores();
        }
    };
    fillScores();
})();
