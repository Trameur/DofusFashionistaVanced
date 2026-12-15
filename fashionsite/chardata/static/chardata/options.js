function optionsBooleanToYesNo(bool_param) {
    return (bool_param) ? 'yes' : 'no';
}

function optionsBooleanGelanoToYesNo(bool_param) {
    if (bool_param === 'gelano') {
        return 'gelano'
    }
    return (bool_param) ? 'yes' : 'no';
}

function optionsBooleanTrophiesToYesNo(bool_param) {
    if (bool_param === 'lightset') {
        return 'lightset'
    }
    if (bool_param === 'cawwot') {
        return 'cawwot'
    }
    return (bool_param) ? 'yes' : 'no';
}

function exoCount(value) {
    if (value === true) {
        return 1;
    }
    if (typeof value !== 'number' || value < 0) {
        return 0;
    }
    return Math.floor(value);
}

function showTurnDistance() {
    var ranged = $('input:radio[name=turn_reach]:checked').val() === 'ranged';
    $('.turn-distance').toggleClass('turn-distance-off', !ranged)
        .find('input').prop('disabled', !ranged);
}

function optionsInit(options) {
    $('input[type=number][name$=_exo]').each(function() {
        $(this).val(exoCount(options[this.name]));
    });

    $('input[type=number][name=dracorunes]').val(exoCount(options.dracorunes));
    $('input[type=number][name=transcendence]').val(exoCount(options.transcendence));

    var $apExoRadios = $('input:radio[name=ap_exo]');
    $apExoRadios.filter('[value=' + optionsBooleanToYesNo(options['ap_exo']) + ']')
        .prop('checked', true);
        
    $('input:radio[name=exo_placement]')
        .filter('[value=' + (options.exo_placement === 'global' ? 'global' : 'piece') + ']')
        .prop('checked', true);

    var $rangeExoRadios = $('input:radio[name=range_exo]');
    $rangeExoRadios.filter('[value=' + optionsBooleanToYesNo(options['range_exo']) + ']')
        .prop('checked', true);

    $('input:radio[name=turn_reach]').filter('[value=' + (options.turn_reach || 'mixed') + ']')
        .prop('checked', true);
    $('input[type=number][name=turn_distance]').val(options.turn_distance || 2);
    showTurnDistance();
    $('input:radio[name=turn_reach]').off('change.turnDistance')
        .on('change.turnDistance', showTurnDistance);

    var $mpExoRadios = $('input:radio[name=mp_exo]');
    $mpExoRadios.filter('[value=' + optionsBooleanGelanoToYesNo(options['mp_exo']) + ']')
        .prop('checked', true);
        
    var $rhineetleCheckbox = $('input:checkbox[name=rhineetle]');
    $rhineetleCheckbox.prop('checked', options.rhineetle);
    
    var $dragoturkeyCheckbox = $('input:checkbox[name=dragoturkey]');
    $dragoturkeyCheckbox.prop('checked', options.dragoturkey);
    
    var $seemyoolCheckbox = $('input:checkbox[name=seemyool]');
    $seemyoolCheckbox.prop('checked', options.seemyool);
    
    var $dofusRadios = $('input:radio[name=dofus]');
    var $dofusChoice = $dofusRadios.filter('[value=' + optionsBooleanTrophiesToYesNo(options['dofus']) + ']');
    if (!$dofusChoice.length && options['dofus'] === 'lightset') {
        $dofusChoice = $dofusRadios.filter('[value=yes]');
    }
    $dofusChoice.prop('checked', true);
        
    var $ochreCheckbox = $('input:checkbox[name=ochre]');
    $ochreCheckbox.prop('checked', options.dofuses.ochre);
    
    var $vulbisCheckbox = $('input:checkbox[name=vulbis]');
    $vulbisCheckbox.prop('checked', options.dofuses.vulbis);
    
    var $dolmanaxCheckbox = $('input:checkbox[name=dolmanax]');
    $dolmanaxCheckbox.prop('checked', options.dofuses.dolmanax);
    
    var $iceCheckbox = $('input:checkbox[name=ice]');
    $iceCheckbox.prop('checked', options.dofuses.ice);
    
    var $crimsonCheckbox = $('input:checkbox[name=crimson]');
    $crimsonCheckbox.prop('checked', options.dofuses.crimson);
    
    var $emeraldCheckbox = $('input:checkbox[name=emerald]');
    $emeraldCheckbox.prop('checked', options.dofuses.emerald);
    
    var $cawwotCheckbox = $('input:checkbox[name=cawwot]');
    $cawwotCheckbox.prop('checked', options.dofuses.cawwot);
    
    var $dokokoCheckbox = $('input:checkbox[name=dokoko]');
    $dokokoCheckbox.prop('checked', options.dofuses.dokoko);
    
    var $ivoryCheckbox = $('input:checkbox[name=ivory]');
    $ivoryCheckbox.prop('checked', options.dofuses.ivory);
    
    var $watchersCheckbox = $('input:checkbox[name=watchers]');
    $watchersCheckbox.prop('checked', options.dofuses.watchers);
    
    var $cloudyCheckbox = $('input:checkbox[name=cloudy]');
    $cloudyCheckbox.prop('checked', options.dofuses.cloudy);
    
    var $turquoiseCheckbox = $('input:checkbox[name=turquoise]');
    $turquoiseCheckbox.prop('checked', options.dofuses.turquoise);
    
    var $dotrichCheckbox = $('input:checkbox[name=dotrich]');
    $dotrichCheckbox.prop('checked', options.dofuses.dotrich);
    
    var $kaliptusCheckbox = $('input:checkbox[name=kaliptus]');
    $kaliptusCheckbox.prop('checked', options.dofuses.kaliptus);
    
    var $grofusCheckbox = $('input:checkbox[name=grofus]');
    $grofusCheckbox.prop('checked', options.dofuses.grofus);
    
    var $abyssalCheckbox = $('input:checkbox[name=abyssal]');
    $abyssalCheckbox.prop('checked', options.dofuses.abyssal);
    
    var $lavasmithCheckbox = $('input:checkbox[name=lavasmith]');
    $lavasmithCheckbox.prop('checked', options.dofuses.lavasmith);

    var $blackspottedCheckbox = $('input:checkbox[name=blackspotted]');
    $blackspottedCheckbox.prop('checked', options.dofuses.blackspotted);
    
    var $ebonyCheckbox = $('input:checkbox[name=ebony]');
    $ebonyCheckbox.prop('checked', options.dofuses.ebony);

    var $silverCheckbox = $('input:checkbox[name=silver]');
    $silverCheckbox.prop('checked', options.dofuses.silver);

    var $sparklingsilverCheckbox = $('input:checkbox[name=sparklingsilver]');
    $sparklingsilverCheckbox.prop('checked', options.dofuses.sparklingsilver);

    var $cocoaCheckbox = $('input:checkbox[name=cocoa]');
    $cocoaCheckbox.prop('checked', options.dofuses.cocoa);

    var $domakuroCheckbox = $('input:checkbox[name=domakuro]');
    $domakuroCheckbox.prop('checked', options.dofuses.domakuro);

    var $dorigamiCheckbox = $('input:checkbox[name=dorigami]');
    $dorigamiCheckbox.prop('checked', options.dofuses.dorigami);

    var $nightmareCheckbox = $('input:checkbox[name=nightmare]');
    $nightmareCheckbox.prop('checked', options.dofuses.nightmare);

    var $sylvanCheckbox = $('input:checkbox[name=sylvan]');
    $sylvanCheckbox.prop('checked', options.dofuses.sylvan);

    var $prysmaraditeCheckbox = $('input:checkbox[name=prysmaradite]');
    $prysmaraditeCheckbox.prop('checked', options.prysmaradite);

    var $trophiesCheckbox = $('input:checkbox[name=trophies]');
    $trophiesCheckbox.prop('checked', options.trophies);

    var $temporixCheckbox = $('input:checkbox[name=temporix]');
    $temporixCheckbox.prop('checked', options.temporix);

    if (options.inventory_mode !== undefined) {
        $('input:radio[name=inventory_mode]').each(function() {
            $(this).prop('checked', this.value === options.inventory_mode);
        });
        var $folderSelect = $('select[name=inventory_folder]');
        if (options.inventory_folder === null || options.inventory_folder === undefined) {
            $folderSelect.prop('selectedIndex', 0);
        } else {
            $folderSelect.val(String(options.inventory_folder));
            if ($folderSelect.prop('selectedIndex') < 0) {
                $folderSelect.prop('selectedIndex', 0);
            }
        }
    }

    disableUnusableDofus(options.dofusnotforchar);
}

function disableUnusableDofus(unusable){
    for (var key in unusable){
        var classStr = ".".concat(key);
        $(classStr).prop('disabled',true);
        $(classStr).prop('checked',false);
        $(classStr).css({ 'opacity' : 0.7 });
        $(classStr).attr('title', gettext('You need to be a higher level to equip this Dofus'));
    }
}

