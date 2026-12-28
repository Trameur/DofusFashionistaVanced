// Search, add and remove on the Wakfu inventory page.
(function () {
    'use strict';
    var box = document.getElementById('wakfu-inv');
    if (!box) {
        return;
    }
    var input = document.getElementById('wakfu-inv-search');
    var results = document.getElementById('wakfu-inv-results');
    var line = document.getElementById('wakfu-inv-save-status');
    var searchStatus = document.getElementById('wakfu-inv-search-status');
    var token = box.querySelector('input[name=csrfmiddlewaretoken]').value;
    var timer = null;
    var asked = 0;

    function post(url, fields) {
        var body = new FormData();
        body.append('csrfmiddlewaretoken', window.freshToken && window.freshToken() || token);
        Object.keys(fields).forEach(function (key) { body.append(key, fields[key]); });
        fetch(url, {method: 'POST', body: body, credentials: 'same-origin'})
            .then(function (response) { return response.json(); })
            .then(function (answer) {
                if (answer.ok) {
                    window.location.reload();
                } else {
                    line.textContent = answer.error === 'full'
                        ? box.dataset.full : box.dataset.failed;
                }
            }).catch(function () {
                line.textContent = box.dataset.failed;
            });
    }

    function hideResults() {
        clearTimeout(timer);
        asked += 1;
        results.style.display = 'none';
        searchStatus.textContent = '';
    }

    function show(items) {
        results.textContent = '';
        items.forEach(function (item) {
            var row = document.createElement('button');
            row.type = 'button';
            row.className = 'inv-search-result';
            var picture = document.createElement('img');
            picture.src = item.image_url;
            picture.alt = '';
            var text = document.createElement('span');
            text.textContent = item.name + ' (' + item.rarity_name + ', ' + box.dataset.level
                + ' ' + item.level + ')';
            row.append(picture, text);
            row.addEventListener('click', function () {
                hideResults();
                post(box.dataset.add, {folder_id: box.dataset.folder, item_id: item.id});
            });
            results.appendChild(row);
        });
        if (!items.length) {
            results.textContent = box.dataset.none;
        }
        results.style.display = 'block';
        searchStatus.textContent = items.length
            ? box.dataset.resultsLabel + ' (' + items.length + ')' : box.dataset.none;
    }

    input.addEventListener('input', function () {
        var text = input.value.trim();
        if (text.length < 2) {
            hideResults();
            return;
        }
        clearTimeout(timer);
        var mine = ++asked;
        timer = setTimeout(function () {
            fetch(box.dataset.search + '?q=' + encodeURIComponent(text))
                .then(function (response) { return response.json(); })
                .then(function (answer) {
                    if (mine === asked) {
                        show(answer.items);
                    }
                }).catch(function () {
                    if (mine === asked) { hideResults(); }
                });
        }, 250);
    });

    box.addEventListener('keydown', function (event) {
        if (event.key === 'Escape') {
            hideResults();
            input.focus();
        }
    });
    document.addEventListener('click', function (event) {
        if (!box.contains(event.target)) {
            hideResults();
        }
        var row = event.target.closest('[data-wakfu-remove]');
        if (row) {
            post(box.dataset.remove, {id: row.getAttribute('data-wakfu-remove')});
        }
    });
})();
