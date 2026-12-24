(function() {
    document.querySelectorAll('[data-deck-kind]').forEach(function(kind) {
        var slots = kind.querySelectorAll('.wakfu-deck-slots > li:not(.wakfu-slot-closed)');
        var boxes = Array.prototype.slice.call(kind.querySelectorAll('input[type=checkbox]'));
        var order = boxes.filter(function(box) { return box.checked; });

        function draw() {
            slots.forEach(function(slot, position) {
                slot.textContent = '';
                if (order[position]) {
                    var picture = order[position].parentNode.querySelector('img').cloneNode();
                    picture.title = order[position].parentNode.querySelector('span').textContent.trim();
                    picture.alt = picture.title;
                    slot.appendChild(picture);
                }
            });
            boxes.forEach(function(box) {
                if (!box.parentNode.classList.contains('wakfu-spell-locked')) {
                    box.disabled = !box.checked && order.length >= slots.length;
                }
            });
        }

        boxes.forEach(function(box) {
            box.addEventListener('change', function() {
                order = order.filter(function(one) { return one !== box; });
                if (box.checked) {
                    order.push(box);
                }
                draw();
            });
        });
        draw();
    });
})();
