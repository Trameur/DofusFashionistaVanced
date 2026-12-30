function wmSectionsKey(previewMode) {
    return previewMode ? 'fm_setup_sections' : 'fm_wm_sections';
}

function wmOpenSections(previewMode) {
    var stored = null;
    try {
        stored = JSON.parse(window.localStorage.getItem(wmSectionsKey(previewMode)) || 'null');
    } catch (e) {
    }
    var wide = !previewMode && (window.matchMedia ? window.matchMedia('(min-width: 901px)').matches : true);
    var sections = document.querySelectorAll('.wm-section');
    for (var i = 0; i < sections.length; i++) {
        var known = stored && stored[sections[i].getAttribute('data-section')];
        if (typeof known === 'boolean') {
            sections[i].open = known;
        } else if (!stored && wide) {
            sections[i].open = true;
        }
    }
}

function wmBlockSummary(counts) {
    var parts = [];
    if (counts.minimums) {
        parts.push(interpolate(ngettext('%s minimum', '%s minimums', counts.minimums), [counts.minimums]));
    }
    if (counts.maximums) {
        parts.push(interpolate(ngettext('%s maximum', '%s maximums', counts.maximums), [counts.maximums]));
    }
    if (counts.weights) {
        parts.push(interpolate(ngettext('%s weight edited', '%s weights edited', counts.weights), [counts.weights]));
    }
    return parts.join(', ');
}

function wmInit(postUrl, options) {
    var formMode = !!(options && options.mode === 'form');
    var editMode = !!(options && options.mode === 'edit');
    var previewMode = editMode || !!(options && options.mode === 'preview');
    var changed = (options && options.changed) || function() {};
    var $form = $((options && options.form) || '#main_form');
    var state = JSON.parse(document.getElementById('wm-state').textContent);
    var defaults = JSON.parse(document.getElementById('wm-defaults').textContent);
    var ranges = state.ranges || {};
    var base = state.weights;
    var STORE_KEY = wmSectionsKey(previewMode);

    function media(query) {
        return window.matchMedia ? window.matchMedia(query).matches : true;
    }

    function rowOf(input) {
        return $(input).closest('.wm-row');
    }

    function column(input) {
        return $(input).hasClass('wm-min-input') ? 'min' : 'weight';
    }

    function boxOf(key, col) {
        return $('#' + (col === 'min' ? 'min_' : 'weight_') + key);
    }

    function members($row) {
        var list = ($row.attr('data-members') || '').split(' ');
        return $.grep(list, function(key) { return key !== ''; });
    }

    function widened(key, value) {
        var range = ranges[key] || [0, 100];
        var low = range[0];
        var high = range[1];
        if (value !== '' && !isNaN(value)) {
            value = Number(value);
            low = Math.min(low, Math.floor(value));
            high = Math.max(high, Math.ceil(value * 1.5));
        }
        return [low, high];
    }

    function refreshSlider($row) {
        var $slider = $row.find('.wm-slider');
        if (!$slider.length || !$slider.data('wm-built') || $slider.data('wm-held')) {
            return;
        }
        var key = $row.attr('data-key');
        var value = boxOf(key, 'weight').val();
        var range = widened(key, value);
        $slider.slider('option', 'min', range[0]);
        $slider.slider('option', 'max', range[1]);
        $slider.slider('value', value === '' ? range[0] : Number(value));
    }

    function refreshAggregates() {
        $('.wm-aggregate').each(function() {
            var $row = $(this);
            var key = $row.attr('data-key');
            $.each(['weight', 'min'], function(i, col) {
                var $box = boxOf(key, col);
                if (!$box.length) {
                    return;
                }
                var values = [];
                $.each(members($row), function(j, member) {
                    var $member = boxOf(member, col);
                    if ($member.length) {
                        values.push($member.val());
                    }
                });
                var common = values.length ? values[0] : '';
                $.each(values, function(j, value) {
                    if (value !== common) {
                        common = '';
                    }
                });
                $box.val(common);
            });
        });
        $('.wm-row[data-sum]').each(function() {
            var $row = $(this);
            var total = 0;
            var stored = base[$row.attr('data-key')];
            var edited = stored === undefined || stored === null;
            $.each($row.attr('data-sum').split(' '), function(i, member) {
                var $box = boxOf(member, 'weight');
                var value = Number($box.val());
                total += isNaN(value) ? 0 : value;
                edited = edited || ($box.length > 0 && value !== Number(base[member] || 0));
            });
            boxOf($row.attr('data-key'), 'weight').val(edited ? total : stored);
        });
    }

    function refreshRow($row) {
        var key = $row.attr('data-key');
        var $weight = $row.find('.wm-weight-input, .wm-weight input');
        var $min = $row.find('.wm-min-input');
        var weight = $weight.length ? $weight.val() : '';
        var hasMin = $min.length > 0 && $min.val() !== '';
        var noWeight = weight === '' || Number(weight) === 0;
        $row.toggleClass('wm-has-min', hasMin && !$row.hasClass('wm-aggregate'));
        $row.toggleClass('wm-idle', noWeight && !hasMin);
        refreshSlider($row);
        return key;
    }

    function refreshCounts() {
        $('.wm-section').each(function() {
            var text;
            if ($(this).hasClass('wm-max-section')) {
                var kept = $(this).find('.wm-max-input').filter(function() {
                    return this.value !== '';
                }).length;
                text = kept ? interpolate(ngettext('%s maximum', '%s maximums', kept), [kept]) : '';
            } else {
                var n = $(this).find('.wm-row:not(.wm-aggregate) .wm-min-input').filter(function() {
                    return this.value !== '';
                }).length;
                text = n ? interpolate(ngettext('%s minimum', '%s minimums', n), [n]) : '';
            }
            $(this).find('.wm-count').text(text);
        });
    }

    function refreshAll() {
        refreshAggregates();
        $('.wm-row:not(.wm-max-row)').each(function() { refreshRow($(this)); });
        refreshCounts();
    }

    var $maxRows = $('#wm-max-rows');
    var maxTemplate = document.getElementById('wm-max-template');

    function syncMaximumMode($row) {
        var absoluteOnly = $row.find('.wm-max-stat option:selected').attr('data-absolute-only') === '1';
        var $mode = $row.find('.wm-max-mode');
        var keep = !absoluteOnly || $mode.val() === 'truncate';
        $mode.find('option[value="truncate"]').prop('disabled', !keep).prop('hidden', !keep);
    }

    function addMaximum(entry) {
        if (!maxTemplate || !$maxRows.length) {
            return null;
        }
        var $row = $($.trim(maxTemplate.innerHTML));
        var $stat = $row.find('.wm-max-stat');
        if (entry) {
            $stat.val(entry.key);
            $row.find('.wm-max-mode').val(entry.mode);
            $row.find('.wm-max-input').val(entry.value);
        } else {
            var used = $maxRows.find('.wm-max-stat').map(function() { return this.value; }).get();
            var $free = $stat.find('option').filter(function() {
                return $.inArray(this.value, used) < 0;
            }).first();
            if ($free.length) {
                $stat.val($free.val());
            }
        }
        syncMaximumMode($row);
        $maxRows.append($row);
        return $row;
    }

    function renderMaximums(list) {
        if (!$maxRows.length) {
            return;
        }
        $maxRows.empty();
        $.each(list || [], function(i, entry) { addMaximum(entry); });
    }

    function maximumChanged() {
        refreshCounts();
        if (!formMode && !previewMode) {
            setChangesPendingStateEngine(true);
        }
        changed();
    }

    $maxRows.on('change', '.wm-max-stat', function() {
        var $row = $(this).closest('.wm-max-row');
        if ($(this).find('option:selected').attr('data-absolute-only') === '1') {
            $row.find('.wm-max-mode').val('absolute');
        }
        syncMaximumMode($row);
    });
    $maxRows.on('change', '.wm-max-mode', function() {
        syncMaximumMode($(this).closest('.wm-max-row'));
    });
    $maxRows.on('change input', 'select, input', maximumChanged);
    $maxRows.on('keydown', '.wm-max-input', function(event) {
        if (event.key === 'Enter') {
            event.preventDefault();
            $(this).trigger('change');
        }
    });
    $maxRows.on('click', '.wm-max-remove', function() {
        var $row = $(this).closest('.wm-max-row');
        var $next = $row.next('.wm-max-row').find('.wm-max-input');
        $row.remove();
        ($next.length ? $next : $('#button-add-maximum')).trigger('focus');
        maximumChanged();
    });
    $('#button-add-maximum').on('click', function() {
        var $row = addMaximum(null);
        if ($row) {
            $row.find('.wm-max-input').trigger('focus');
        }
    });

    function refreshCaps(caps) {
        $('.wm-cap').each(function() {
            var cap = caps[rowOf(this).attr('data-key')];
            $(this).text(cap === undefined || cap === null ? '' : '/' + cap);
        });
        $('.wm-min-input').each(function() {
            var cap = caps[rowOf(this).attr('data-key')];
            var value = $(this).val();
            if (cap === undefined || cap === null) {
                $(this).attr('max', -$(this).attr('min'));
            } else {
                $(this).attr('max', cap);
            }
            rowOf(this).toggleClass('wm-cap-hit', cap !== undefined && cap !== null && value !== ''
                                    && Number(value) > Number(cap));
        });
    }

    function applyState(newState, savedWeights) {
        base = savedWeights || newState.weights;
        ranges = newState.ranges || ranges;
        $('.wm-weight-input').each(function() {
            var key = rowOf(this).attr('data-key');
            var value = newState.weights[key];
            $(this).val(value === undefined || value === null ? 0 : value);
        });
        $('.wm-min-input').each(function() {
            var key = rowOf(this).attr('data-key');
            var value = newState.minimums[key];
            $(this).val(value === undefined || value === null ? '' : value);
        });
        $('#weights_reset').val('0');
        renderMaximums(newState.maximums);
        if (previewMode && newState.caps) {
            refreshCaps(newState.caps);
        }
        refreshAll();
    }

    function rememberFocus(input) {
        $(input).data('wm-at-focus', $(input).val());
    }

    function changedSinceFocus(input) {
        return $(input).val() !== $(input).data('wm-at-focus');
    }

    function mixedAndLeftBlank(input) {
        return rowOf(input).hasClass('wm-aggregate') && $(input).val() === ''
            && $(input).data('wm-at-focus') === '';
    }

    function clampToCap($input) {
        var max = $input.attr('max');
        if (max === undefined || $input.val() === '' || Number($input.val()) <= Number(max)) {
            return;
        }
        $input.val(max);
        var $row = rowOf($input);
        $row.addClass('wm-cap-hit');
        setTimeout(function() { $row.removeClass('wm-cap-hit'); }, 1200);
    }

    function afterEdit(input) {
        var $row = rowOf(input);
        var col = column(input);
        if ($row.hasClass('wm-aggregate') && !mixedAndLeftBlank(input)) {
            var value = $(input).val();
            $.each(members($row), function(i, member) {
                var $member = boxOf(member, col);
                $member.val(value);
                if (col === 'min') {
                    clampToCap($member);
                }
            });
        }
        refreshAll();
    }

    function buildSlider($row) {
        var $slider = $row.find('.wm-slider');
        if (!$slider.length || $slider.data('wm-built')) {
            return;
        }
        var key = $row.attr('data-key');
        var $box = boxOf(key, 'weight');
        var range = widened(key, $box.val());
        var onMove = function(event, ui) {
            if (!event.originalEvent) {
                return;
            }
            $box.val(ui.value);
            $box.trigger('change');
        };
        $slider.slider({min: range[0], max: range[1],
                        value: $box.val() === '' ? range[0] : Number($box.val()),
                        start: function() { $slider.data('wm-held', true); },
                        stop: function() { $slider.data('wm-held', false); },
                        slide: onMove, change: onMove});
        $slider.find('.ui-slider-handle').attr('tabindex', '-1');
        $slider.data('wm-built', true);
    }

    function buildSliders($section) {
        if (!$.fn.slider || !media('(min-width: 481px)')) {
            return;
        }
        $section.find('.wm-row').each(function() { buildSlider($(this)); });
    }

    function storeSections() {
        var open = {};
        $('.wm-section').each(function() {
            open[$(this).attr('data-section')] = this.open;
        });
        try {
            window.localStorage.setItem(STORE_KEY, JSON.stringify(open));
        } catch (e) {
        }
    }

    function openHash() {
        var hash = window.location.hash;
        if (!/^#row-[\w-]+$/.test(hash)) {
            return;
        }
        var $row = $(hash);
        if (!$row.length) {
            return;
        }
        var section = $row.closest('.wm-section').get(0);
        if (section && !section.open) {
            section.open = true;
        }
        $row.get(0).scrollIntoView({block: 'center'});
    }

    function visibleInputs(col) {
        return $('.wm-section[open] ' + (col === 'min' ? '.wm-min-input' : '.wm-weight-input'))
            .filter(':visible');
    }

    function selectOnFocus() {
        var input = this;
        rememberFocus(input);
        $(input).data('wm-focused', true);
        setTimeout(function() {
            if (document.activeElement === input) {
                try { input.select(); } catch (e) {}
            }
        }, 0);
    }

    function wholeNumber($input) {
        var number = Number($input.val());
        if (!previewMode || $input.val() === '' || !isFinite(number)) {
            return;
        }
        if (String(Math.round(number)) !== $input.val()) {
            $input.val(Math.round(number));
        }
    }

    function weightChanged() {
        wholeNumber($(this));
        if ($(this).val() === '' && !mixedAndLeftBlank(this)) {
            $(this).val(0);
        }
        afterEdit(this);
    }

    function minimumChanged() {
        wholeNumber($(this));
        clampToCap($(this));
        afterEdit(this);
    }

    function onEnter(event) {
        if (event.key !== 'Enter') {
            return;
        }
        event.preventDefault();
        if (changedSinceFocus(this)) {
            $(this).trigger('change');
            rememberFocus(this);
        }
        if (event.ctrlKey || event.metaKey) {
            if (typeof changesPendingStateEngine !== 'undefined' && changesPendingStateEngine) {
                $('#button-save').trigger('click');
            }
            return;
        }
        var inputs = visibleInputs(column(this));
        var at = inputs.index(this);
        if (at >= 0 && at + 1 < inputs.length) {
            inputs.eq(at + 1).trigger('focus');
        }
    }

    $('.wm-input').on('focus', selectOnFocus).on('mouseup', function() {
        var input = this;
        if ($(input).data('wm-focused')) {
            $(input).data('wm-focused', false);
            setTimeout(function() {
                if (document.activeElement === input) {
                    try { input.select(); } catch (e) {}
                }
            }, 0);
        }
    }).on('blur', function() {
        $(this).data('wm-focused', false);
    });
    $('.wm-weight-input').on('change', weightChanged);
    $('.wm-min-input').on('change', minimumChanged);
    $('.wm-input').on('keydown', onEnter);

    $('.wm-section').on('toggle', function() {
        if (this.open) {
            buildSliders($(this));
        }
    });
    $('.wm-section > summary').on('click', function() {
        setTimeout(storeSections, 0);
    });

    $('#button-reset-weights').on('click', function() {
        if (!confirm($form.attr('data-confirm-reset'))) {
            return;
        }
        base = defaults;
        $.each(defaults, function(key, value) {
            boxOf(key, 'weight').val(value);
        });
        refreshAll();
        $('#weights_reset').val('1');
        if (!formMode) {
            setChangesPendingStateEngine(true);
        }
        changed();
    });

    function clearTheBar() {
        var bar = $('.wm-actions')[0];
        if (!bar) {
            return;
        }
        var fixed = $(bar).css('position') === 'fixed';
        $form[0].style.setProperty('padding-bottom', fixed ? (bar.offsetHeight + 12) + 'px' : '', fixed ? 'important' : '');
    }
    $(window).on('resize', clearTheBar);
    if (window.ResizeObserver && $('.wm-actions').length) {
        new ResizeObserver(clearTheBar).observe($('.wm-actions')[0]);
    }
    clearTheBar();

    wmOpenSections(previewMode);
    if (formMode || previewMode) {
        applyState(state);
    } else {
        setupStateEngine(applyState, postUrl, state, null, applyState);
    }
    $('.wm-section[open]').each(function() { buildSliders($(this)); });
    if (!previewMode) {
        openHash();
    }

    if ($form.attr('data-focus') === 'minimums' && media('(min-width: 901px)') && !window.location.hash) {
        $('#min_ap').trigger('focus');
    }
    return {applyState: applyState, refresh: refreshAll, caps: refreshCaps,
            base: function() { return base; },
            defaults: function(next) { defaults = next; }};
}
