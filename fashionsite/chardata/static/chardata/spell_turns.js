(function () {
    'use strict';

    var MOST_ANSWERS = 16;
    var MOST_REFUSALS = 8;

    /* Asks again while the answer waits or the host is busy; abort() drops the answer. */
    window.askForTurn = function (options, done, giveUp) {
        var answers = 0;
        var refusals = 0;
        var dropped = false;
        var request = null;
        var timer = null;

        function ask() {
            request = $.ajax(options).done(function (answer) {
                if (dropped) {
                    return;
                }
                if (answer && answer.left_out) {
                    giveUp();
                    return;
                }
                if (!answer || !answer.waiting) {
                    done(answer);
                    return;
                }
                answers += 1;
                if (answers < MOST_ANSWERS) {
                    ask();
                } else {
                    giveUp();
                }
            }).fail(function (refused) {
                if (dropped) {
                    return;
                }
                refusals += 1;
                if (refused.status !== 429 || !(refused.responseJSON || {}).again || refusals > MOST_REFUSALS) {
                    giveUp();
                    return;
                }
                timer = setTimeout(ask, 1000 * (Number(refused.getResponseHeader('Retry-After')) || 5));
            });
        }

        ask();
        return {abort: function () {
            dropped = true;
            clearTimeout(timer);
            request.abort();
        }};
    };

    /* The sentence lies over the panel's notes, or over the casts it waits for, and keeps their place. */
    window.showTurnUnfinished = function (panel, sentence) {
        panel.toggleClass('is-unfinished', !!sentence);
        panel.find('.best-combo-unfinished').remove();
        if (sentence) {
            panel.removeAttr('aria-busy')
                .children(panel.hasClass('is-waiting') ? '.best-combo-casts' : '.best-combo-note')
                .append($(panel.hasClass('is-waiting') ? '<li>' : '<span>').addClass('best-combo-unfinished')
                    .append($('<span role="alert">').text(sentence)));
        }
    };

    /* What stands under the panels never rises when an answer is shorter than the place kept for it. */
    window.fillTurnInPlace = function (id, write) {
        var below = document.getElementById('spell-buttons');
        var top = below ? below.getBoundingClientRect().top : 0;
        var height = document.getElementById(id).offsetHeight;
        write();
        var panel = document.getElementById(id);
        if (panel && top > 0 && top < window.innerHeight && below.getBoundingClientRect().top < top) {
            panel.style.minHeight = parseFloat(getComputedStyle(panel).height) + height - panel.offsetHeight + 'px';
        }
    };
})();
