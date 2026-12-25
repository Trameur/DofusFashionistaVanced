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

var savesStateEngine = [];

function nextSaveStateEngine() {
    savesStateEngine.shift();
    if (savesStateEngine.length) {
        savesStateEngine[0]();
    }
}

function saveStateEngine(postUrl, sendDataFunction, onDataReceivedFunction) {
    sendDataFunction = sendDataFunction || defaultSendDataFunctionStateEngine;
    var dataToSend = sendDataFunction();
    if (!dataToSend) return;
    var editsSent = editsStateEngine;
    savesStateEngine.push(function() {
        $.post({
            url: postUrl,
            data: dataToSend,
            timeout: 30000,
            success: function(data) {
                initialStateStateEngine = data;
                // An edit made during the save stays on the page, waiting for the next one.
                if (savesStateEngine.length > 1 ||
                        (editsStateEngine !== editsSent && typeof setupWeightsRestore !== 'function')) {
                    return;
                }
                setChangesPendingStateEngine(false);
                if (onDataReceivedFunction) {
                    onDataReceivedFunction(data);
                }
            }
        }).fail(function(answer) {
            alert((answer && answer.responseJSON && answer.responseJSON.message)
                  || gettext("The changes could not be saved. Try again."));
        }).always(nextSaveStateEngine);
    });
    if (savesStateEngine.length === 1) {
        savesStateEngine[0]();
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

