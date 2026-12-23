function toggleDiv(div_id) {
    var el = document.getElementById(div_id);
    if ( el.style.display == 'none' ) {	
        el.style.display = 'block';
    } else {
        el.style.display = 'none';
    }
}

function blanket_size(popUpDivVar, top, blanketName) {
    if (typeof window.innerWidth != 'undefined') {
        viewportheight = window.innerHeight;
    } else {
        viewportheight = document.documentElement.clientHeight;
    }
    if ((viewportheight > document.body.parentNode.scrollHeight) && (viewportheight > document.body.parentNode.clientHeight)) {
        blanket_height = viewportheight;
    } else {
        if (document.body.parentNode.clientHeight > document.body.parentNode.scrollHeight) {
            blanket_height = document.body.parentNode.clientHeight;
        } else {
            blanket_height = document.body.parentNode.scrollHeight;
        }
    }
    var popUpDiv = document.getElementById(popUpDivVar);
    if (950 + top > blanket_height) { //size of popup
        blanket_height = 950 + top;
    }
    var blanket = document.getElementById(blanketName);
    blanket.style.height = blanket_height + 'px';
}

// The blanket has to cover the whole page, but a popup is centred on what the
// visitor can actually see.
function window_pos(top, blanketName) {
    var root = document.body.parentNode;
    var viewportwidth = root.clientWidth || window.innerWidth;
    var blanket = document.getElementById(blanketName);
    blanket.style.width = Math.max(viewportwidth, root.scrollWidth) + 'px';
    return viewportwidth;
}

function popup(top, window, blanket) {
    window_pos(top, blanket);
    toggleDiv(window);	
    blanket_size(window, top, blanket);
    toggleDiv(blanket);	
}

// The keyboard enters a popup with it, stays inside, and goes back where it was.
function keepKeyboardIn(box, closer) {
    var from = null;
    var shown = false;
    function stops() {
        return [].filter.call(box.querySelectorAll('a[href], button, input, select, textarea, [tabindex]'), function(el) {
            return !el.disabled && el.tabIndex >= 0 && el.getClientRects().length;
        });
    }
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.tabIndex = -1;
    box.style.outline = 'none';
    new MutationObserver(function() {
        var active = document.activeElement;
        var now = box.getClientRects().length > 0;
        if (now === shown) {
            return;
        }
        shown = now;
        if (now) {
            from = active;
            box.focus({preventScroll: true});
        } else if (from && from.isConnected && (!active || active === document.body || box.contains(active))) {
            from.focus({preventScroll: true});
        }
    }).observe(box, {attributes: true, attributeFilter: ['style']});
    box.addEventListener('keydown', function(e) {
        if (e.key === 'Escape' && !e.defaultPrevented) {
            e.preventDefault();
            e.stopPropagation();
            closer.click();
        } else if (e.key === 'Tab') {
            var all = stops();
            var edge = e.shiftKey ? all[0] : all[all.length - 1];
            var active = document.activeElement;
            if (!all.length || active === edge || (e.shiftKey && active === box)) {
                e.preventDefault();
                (all[e.shiftKey ? all.length - 1 : 0] || box).focus();
            }
        }
    });
}

document.addEventListener('DOMContentLoaded', function() {
    [['popUpDiv', '#popUpDiv .cancel-popup, #blanket', '.removing-div'],
     ['changelog-modal', '.changelog-close'],
     ['report_modal', '.report-modal-backdrop', '.report-modal-title']].forEach(function(popup) {
        var box = document.getElementById(popup[0]);
        if (!box) {
            return;
        }
        var title = popup[2] && box.querySelector(popup[2]);
        if (title) {
            title.id = title.id || popup[0] + '-title';
            box.setAttribute('aria-labelledby', title.id);
        }
        keepKeyboardIn(box, box.querySelector('.cancel-popup') || document.querySelector(popup[1]));
    });
});
