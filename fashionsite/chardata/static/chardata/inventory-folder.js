// Opens and closes the rename form of an inventory folder.
(function () {
    'use strict';
    var tools = document.getElementById('inv-folder-tools');
    var opener = document.getElementById('inv-folder-rename');
    var form = document.getElementById('inv-folder-rename-form');
    var input = document.getElementById('inv-folder-new-name');

    function show(open) {
        tools.classList.toggle('inv-renaming', open);
        opener.setAttribute('aria-expanded', String(open));
        input.value = input.defaultValue;
        (open ? input : opener).focus({preventScroll: true});
        if (open) {
            input.select();
        }
    }

    opener.addEventListener('click', function () { show(true); });
    document.getElementById('inv-folder-rename-cancel')
        .addEventListener('click', function () { show(false); });
    form.addEventListener('keydown', function (event) {
        if (event.key === 'Escape' && !event.isComposing) {
            show(false);
        }
    });
})();
