(function () {
    // The browser replaces the page by its own error, and with it what was typed
    var note = document.getElementById('form-not-sent');

    document.addEventListener('submit', function (event) {
        if (navigator.onLine !== false || !/^post$/i.test(event.target.getAttribute('method') || '')) {
            return;
        }
        event.preventDefault();
        event.stopImmediatePropagation();
        note.hidden = false;
    }, true);
    window.addEventListener('online', function () { note.hidden = true; });
})();
