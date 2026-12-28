(function () {
    // Logging in from another tab changes the token: a page left open takes the current one.
    var FIELD = 'csrfmiddlewaretoken';

    function current() {
        var match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        return match ? match[1] : '';
    }

    window.freshToken = current;

    function refresh() {
        var token = current();
        if (!token) {
            return;
        }
        document.querySelectorAll('form[method] input[name=' + FIELD + ']').forEach(function (input) {
            input.value = token;
        });
    }

    $.ajaxPrefilter(function (options) {
        var token = current();
        if (!token || options.crossDomain || typeof options.data !== 'string' || /^GET$/i.test(options.type)) {
            return;
        }
        options.data = options.data.replace(/(^|&)csrfmiddlewaretoken=[^&]*/, '$1' + FIELD + '=' + token);
    });

    document.addEventListener('submit', refresh, true);
    window.addEventListener('pageshow', refresh);
    window.addEventListener('focus', refresh);
    document.addEventListener('visibilitychange', refresh);
})();
