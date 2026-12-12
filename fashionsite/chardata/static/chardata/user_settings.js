(function() {
    var form = document.getElementById('user-settings');
    var section = document.getElementById('setup-more');
    var source = document.getElementById('setup-more-table');
    if (!form || !section || !source) {
        return;
    }
    var table = JSON.parse(source.textContent);

    function write(values) {
        Object.keys(values).forEach(function(name) {
            var value = values[name];
            section.querySelectorAll('[name="' + name + '"]').forEach(function(field) {
                if (field.type === 'radio') {
                    field.checked = field.value === value;
                } else if (field.type === 'checkbox') {
                    field.checked = value !== null && value !== undefined;
                } else {
                    field.value = value === null || value === undefined ? '' : value;
                }
            });
        });
    }

    section.addEventListener('click', function(event) {
        var button = event.target.closest('[data-check]');
        if (!button) {
            return;
        }
        var on = button.getAttribute('data-check') === 'true';
        section.querySelectorAll('.setup-more-grid input[type="checkbox"]').forEach(function(box) {
            if (!box.disabled) {
                box.checked = on;
            }
        });
    });

    document.getElementById('user-settings-reset').addEventListener('click', function() {
        write(table.site);
        form.querySelectorAll('[data-site-checked]').forEach(function(box) {
            box.checked = box.getAttribute('data-site-checked') === 'true';
        });
    });
})();
