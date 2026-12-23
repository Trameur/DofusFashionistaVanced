(function () {
    'use strict';

    var MOST_ANSWERS = 24;
    var MOST_REFUSALS = 8;
    var place = document.querySelector('.compare-best-turn-note-row[data-turns-url]');
    if (!place) {
        return;
    }
    var best = place.querySelector('.compare-best-note');
    var note = place.querySelector('.compare-fight-note');
    var answers = 0;
    var refusals = 0;
    var settling = null;

    /* The room kept under the note goes once it is out of sight; what is on screen stays where it is. */
    function settle() {
        var room = parseFloat(note.style.paddingBottom) || 0;
        var below = place.nextElementSibling;
        if (!room || !below) {
            window.removeEventListener('scroll', settleSoon);
            return;
        }
        var top = below.getBoundingClientRect().top;
        if (top > 0 && top - room < window.innerHeight) {
            return;
        }
        var root = document.documentElement;
        root.style.overflowAnchor = 'none';
        note.style.paddingBottom = '';
        if (top <= 0) {
            window.scrollBy({top: below.getBoundingClientRect().top - top, behavior: 'instant'});
        }
        requestAnimationFrame(function () {
            root.style.overflowAnchor = '';
        });
        window.removeEventListener('scroll', settleSoon);
    }

    function settleSoon() {
        clearTimeout(settling);
        settling = setTimeout(settle, 150);
    }

    function change(write) {
        var below = place.nextElementSibling;
        var top = below ? below.getBoundingClientRect().top : 0;
        note.style.paddingBottom = '';
        write();
        var risen = below ? top - below.getBoundingClientRect().top : 0;
        if (risen > 0 && top > 0 && top < window.innerHeight) {
            note.style.paddingBottom = risen + 'px';
            window.addEventListener('scroll', settleSoon, {passive: true});
        }
    }

    function fill(answer) {
        change(function () {
            document.querySelectorAll('.compare-fight-row').forEach(function (row) {
                row.remove();
            });
            place.insertAdjacentHTML('beforebegin', answer.rows);
            best.textContent = answer.best_note;
            note.textContent = answer.note;
        });
    }

    function giveUp() {
        change(function () {
            document.querySelectorAll('.compare-fight-row[aria-busy]').forEach(function (row) {
                row.querySelectorAll('[data-waiting]').forEach(function (cell) {
                    cell.textContent = '-';
                });
                row.removeAttribute('aria-busy');
            });
            var room = note.querySelector('.compare-note-room');
            if (room) {
                room.remove();
            }
            note.textContent = (note.textContent + ' ' + place.getAttribute('data-unfinished')).trim();
        });
    }

    function ask() {
        fetch(place.getAttribute('data-turns-url'), {
            credentials: 'same-origin',
            headers: {'X-Page-Language': place.getAttribute('data-language')}
        }).then(function (response) {
            if (response.status === 429) {
                return response.json().then(function (refused) {
                    refusals += 1;
                    if (!refused.again || refusals > MOST_REFUSALS) {
                        return giveUp();
                    }
                    setTimeout(ask, 1000 * (Number(response.headers.get('Retry-After')) || 5));
                });
            }
            if (!response.ok) {
                return giveUp();
            }
            return response.json().then(function (answer) {
                if (!answer.rows) {
                    return giveUp();
                }
                fill(answer);
                answers += 1;
                if (answer.waiting) {
                    if (answers >= MOST_ANSWERS) {
                        return giveUp();
                    }
                    ask();
                }
            });
        }).catch(giveUp);
    }

    ask();
})();
