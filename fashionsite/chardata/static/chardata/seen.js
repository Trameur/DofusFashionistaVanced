// Tells the server this page reached someone: the tab is visible and was used,
// or stayed on screen a few seconds. Of the referrer it sends only the host.
// Whatever never runs a script is never counted.
(function () {
    'use strict';

    var script = document.currentScript;
    var token = script && script.getAttribute('data-seen');
    if (!token || !navigator.sendBeacon || navigator.webdriver) {
        return;
    }

    var ON_SCREEN_MS = 5000;
    var GESTURES = ['pointerdown', 'pointermove', 'keydown', 'scroll', 'touchstart'];
    var LISTENING = {capture: true, passive: true};
    var CAMPAIGN_FIELDS = {us: 'utm_source', um: 'utm_medium', uc: 'utm_campaign'};
    var timer = null;

    function onScreen() {
        return document.visibilityState === 'visible';
    }

    function referrerHost() {
        try {
            return new URL(document.referrer).hostname;
        } catch (e) {
            return '';
        }
    }

    // Only what the page already wears: the design, the theme and whether it was chosen, a screen class
    function look(fields) {
        var html = document.documentElement.classList;
        var stored = (document.cookie.match(/(?:^|;\s*)theme=([^;]+)/) || [])[1];
        var width = window.innerWidth || document.documentElement.clientWidth;
        if (!html.contains('fm-light') && !html.contains('fm-dark')) {
            return;
        }
        fields.set('d', html.contains('fm-modern') ? 'atelier' : (html.contains('fm-enhanced') ? 'enhanced' : 'classic'));
        fields.set('th', html.contains('fm-dark') ? 'dark' : 'light');
        fields.set('tm', stored === 'lighttheme' || stored === 'darktheme' ? 'chosen' : 'auto');
        fields.set('dv', width <= 760 ? 'phone' : (width <= 1024 ? 'tablet' : 'desktop'));
    }

    function report() {
        if (!onScreen()) {
            return;
        }
        clearTimeout(timer);
        document.removeEventListener('visibilitychange', waitWhileOnScreen);
        GESTURES.forEach(function (name) {
            window.removeEventListener(name, report, LISTENING);
        });

        var fields = new URLSearchParams();
        var query = new URLSearchParams(location.search);
        fields.set('t', token);
        fields.set('r', referrerHost());
        Object.keys(CAMPAIGN_FIELDS).forEach(function (field) {
            fields.set(field, query.get(CAMPAIGN_FIELDS[field]) || '');
        });
        look(fields);
        navigator.sendBeacon('/seen/', fields);
    }

    function waitWhileOnScreen() {
        clearTimeout(timer);
        if (onScreen()) {
            timer = setTimeout(report, ON_SCREEN_MS);
        }
    }

    document.addEventListener('visibilitychange', waitWhileOnScreen);
    GESTURES.forEach(function (name) {
        window.addEventListener(name, report, LISTENING);
    });
    waitWhileOnScreen();
})();
