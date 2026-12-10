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
    var NO_GESTURE_MS = 25000;
    var GESTURES = ['pointerdown', 'pointermove', 'keydown', 'scroll', 'touchstart'];
    var LISTENING = {capture: true, passive: true};
    var CAMPAIGN_FIELDS = {us: 'utm_source', um: 'utm_medium', uc: 'utm_campaign'};
    var timer = null;
    var due = false;
    var sent = false;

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

    // A headless browser has no window frame, or draws WebGL in software
    function automated() {
        try {
            if (window.outerWidth === 0 || window.outerHeight === 0) {
                return '1';
            }
            var gl = document.createElement('canvas').getContext('webgl');
            var info = gl && gl.getExtension('WEBGL_debug_renderer_info');
            var renderer = info ? String(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)) : '';
            var lose = gl && gl.getExtension('WEBGL_lose_context');
            if (lose) {
                lose.loseContext();
            }
            return /SwiftShader|llvmpipe|softpipe|Software/i.test(renderer) ? '1' : '0';
        } catch (e) {
            return '0';
        }
    }

    function report(event) {
        if (sent) {
            return;
        }
        sent = true;
        clearTimeout(timer);
        document.removeEventListener('visibilitychange', waitWhileOnScreen);
        window.removeEventListener('pagehide', leave);
        GESTURES.forEach(function (name) {
            window.removeEventListener(name, gesture, LISTENING);
        });

        var fields = new URLSearchParams();
        var query = new URLSearchParams(location.search);
        fields.set('t', token);
        fields.set('r', referrerHost());
        Object.keys(CAMPAIGN_FIELDS).forEach(function (field) {
            fields.set(field, query.get(CAMPAIGN_FIELDS[field]) || '');
        });
        look(fields);
        fields.set('g', event && event.isTrusted ? '1' : '0');
        fields.set('a', automated());
        navigator.sendBeacon('/seen/', fields);
    }

    function gesture(event) {
        if (onScreen() && event.isTrusted) {
            report(event);
        }
    }

    // A page on screen long enough waits for a gesture, and is reported without one when left
    function leave() {
        if (due) {
            report(null);
        }
    }

    function waitWhileOnScreen() {
        clearTimeout(timer);
        if (!onScreen()) {
            leave();
        } else if (due) {
            timer = setTimeout(leave, NO_GESTURE_MS);
        } else {
            timer = setTimeout(function () {
                due = true;
                timer = setTimeout(leave, NO_GESTURE_MS);
            }, ON_SCREEN_MS);
        }
    }

    document.addEventListener('visibilitychange', waitWhileOnScreen);
    window.addEventListener('pagehide', leave);
    GESTURES.forEach(function (name) {
        window.addEventListener(name, gesture, LISTENING);
    });
    waitWhileOnScreen();
})();
