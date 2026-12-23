var initialStateStateEngine = null;
var changesPendingStateEngine = false;
var editsStateEngine = 0;
function setChangesPendingStateEngine(v) {
    changesPendingStateEngine = v;
    editsStateEngine += v ? 1 : 0;
    $("#button-save").val(changesPendingStateEngine ? gettext("Save") : gettext("Saved"));
    $("#button-save").prop("disabled", !changesPendingStateEngine);
    $("#button-discard-changes").prop("disabled", !changesPendingStateEngine);
}

function defaultSendDataFunctionStateEngine() {
    return $('#main_form').serialize();
}

function tailorStateEngine() {
    loadingAndRunUnchecked();
    window.location = $("a.rerun-button:not(#solution-link)").attr("href") || $("a.rerun-button").attr("href");
}

function saveStateEngine(postUrl, sendDataFunction, onDataReceivedFunction) {
    sendDataFunction = sendDataFunction || defaultSendDataFunctionStateEngine;
    dataToSend = sendDataFunction();
    if (dataToSend) {
        var editsSent = editsStateEngine;
        $.post(postUrl,
               dataToSend,
               function (data) {
                   // An edit made during the save stays on the page, waiting for the next one.
                   if (editsStateEngine !== editsSent && typeof setupWeightsRestore !== 'function') {
                       initialStateStateEngine = data;
                       return;
                   }
                   setChangesPendingStateEngine(false);
                   initialStateStateEngine = data;
                   if (onDataReceivedFunction) {
                       onDataReceivedFunction(initialStateStateEngine);
                   }
               }).fail(function(answer) {
                   alert((answer && answer.responseJSON && answer.responseJSON.message)
                         || gettext("The changes could not be saved. Try again."));
               });
    }
}

function registerChangeableStateEngine(widget) {
    widget.on('change keypress paste textInput input', function() {
        setChangesPendingStateEngine(true);
    });
}

function registerClickableStateEngine(widget) {
    widget.click(function() {
        setChangesPendingStateEngine(true);
    });
}

function setupStateEngine(initFunction, postUrl, initialState, sendDataFunction, onDataReceivedFunction) {
    initialStateStateEngine = initialState;
    initFunction(initialStateStateEngine);
    setChangesPendingStateEngine(false);
    
    registerChangeableStateEngine($(".change-modifies-state"));
    registerClickableStateEngine($(".click-modifies-state"));

    $("#button-discard-changes").click(function(){
        initFunction(initialStateStateEngine);
        setChangesPendingStateEngine(false);
    });
    
    $("#button-save").click(function(){
        saveStateEngine(postUrl, sendDataFunction, onDataReceivedFunction);
    });
    
    $("#button-save-and-tailor").click(function(){
        if (!changesPendingStateEngine) {
            tailorStateEngine();
            return;
        }
        saveStateEngine(postUrl, sendDataFunction, tailorStateEngine);
    });
}

$(window).on('beforeunload', function(){
    if (changesPendingStateEngine) {
        return gettext("You have unsaved changes. They will be discarded if you leave.");
    }
});

