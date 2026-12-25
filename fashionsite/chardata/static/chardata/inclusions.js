
$.ajaxSetup({
  data: {csrfmiddlewaretoken: '{{ csrf_token }}' },
});   

function inclusionsUpdateLine(item_id, slot) {
    var field = $("#item-id-" + slot).val(item_id);
    // apiBase ('' on dofus3, '/retro' etc.) keeps the lookup on the current
    // game version; without it the line shows the dofus3 item's name/level/image.
    $.post(apiBase + "/getitemdetails/",
           {item: item_id},
           function(data) {
               if (field.val() !== String(item_id)) return;
               $("#" + slot + "-name").text(data.name);
               $("#item-level-" + slot).text(gettext("Lvl.") + " " + data.level);
               $("#item-picture-" + slot).attr("src", data.file);
               $("#button-remove-" + slot).show();
               $("#button-add-" + slot).hide();
               $("#td-" + slot).attr('align', 'left');
           });
}

function removeItem(slot, images){
    $("#item-level-" + slot).text("");
    $("#item-picture-" + slot).attr("src", images[slot]);
    $("#button-remove-" + slot).hide();
    $("#item-id-"+slot).val("");
    $("#item-id-"+slot).change();
    $("#button-add-" + slot).show();
    $("#" + slot + "-name").text("");
    $("#td-" + slot).attr('align', 'center');
}

function inclusionsInit(inclusionsData, slotImages) {
    $.each(inclusionsData, function(slot, equip) {
        $("#item-picture-" + slot).attr("src", slotImages[slot]);
        $("#button-remove-" + slot).hide();
        $("#button-add-" + slot).show();
        $("#td-" + slot).attr('align', 'center');
        $("#button-remove-" + slot).click(function(){
            removeItem(slot, slotImages);
        });
        if (equip != '') {
            inclusionsUpdateLine(equip, slot);
        }
    });
}

