function hashPassword(password) {
    return CryptoJS.SHA256('dofusfashionista' + password).toString();
}

function login(username, password, then) {
    var hash = hashPassword(password);
    $.post("/local_login/",
           {username: username, password: hash},
           function (data) {
                if (data === 'ok') {
                    if (then) {
                        location.replace(then);
                    } else {
                        location.reload();
                    }
                } else if (data === 'invalid') {
                    $("#incorrect-password-error").text(gettext("The username and password entered do not match."));
                } else if (data === 'confirm-email') {
                    $("#incorrect-password-error").text(gettext("Confirm your email to log in."));
                } else if (data === 'too-many') {
                    $("#incorrect-password-error").text(gettext("Too many attempts. Wait a few minutes and try again."));
                } else {
                    $("#incorrect-password-error").text(gettext("Error while logging in."));
                }
           }).fail(function() {
                $("#incorrect-password-error").text(gettext("Error while logging in."));
           });
}

function changePassword(username, password, newPassword){
    $("#change-succesful").empty();
    $("#wrong-password-error").empty();
    if (newPassword.length < minPasswordLength()) {
        $("#password-error").text(shortPasswordMessage());
        return;
    }
    if (newPassword !== $("#password-confirm").val()) {
        $("#password-error").text(gettext("The passwords don't match. Please try again."));
        return;
    }
    $("#password-error").empty();
    var hashPass = hashPassword(password);
    var hashNewPass = hashPassword(newPassword);
    $.post("/change_password/",
           {username: username, password: hashPass, newPassword: hashNewPass},
           function (data) {
                if (data === 'ok') {
                    $("#change-succesful").text(gettext("Your password has been changed."));
                    $("#wrong-password-error").empty();
                    $("#login-password").val("");
                    $("#password").val("");
                    $("#password-confirm").val("");
                } else if (data === 'too-many') {
                    $("#wrong-password-error").text(gettext("Too many attempts. Wait a few minutes and try again."));
                    $("#change-succesful").empty();
                } else {
                    $("#wrong-password-error").text(gettext("Your password did not match our records."));
                    $("#change-succesful").empty();
                }
           }).fail(function() {
                $("#wrong-password-error").text(gettext("The changes could not be saved. Try again."));
                $("#change-succesful").empty();
           });
}

function minPasswordLength() {
    return parseInt($("#password").data("min-length"), 10) || 0;
}

function shortPasswordMessage() {
    return interpolate(gettext("Your password must have at least %(count)s characters."),
                       {count: minPasswordLength()}, true);
}

function validate_username() {
    var username = $("#register-username").val();
    $.post("/check_username/",
           {username: username},
           function (data) {
                if (data === 'username-error') {
                    $("#username-taken-error").text(gettext("This username is already in use."));
                    $("#login-register").attr('disabled','disabled');
                } else if (data === 'too-many') {
                    $("#username-taken-error").text(gettext("Too many attempts. Wait a few minutes and try again."));
                } else {
                    $("#username-taken-error").empty();
                    $("#login-register").removeAttr('disabled');
                }
           });
}

function validate_password() {
    var pw = $("#password");
    var pwCon = $("#password-confirm");
    if (pw.val() === pwCon.val() || pw.val() === "" || pwCon.val() ==="") {
        $("#password-error").empty();
        $("#login-register").removeAttr('disabled');
    } else {
        $("#password-error").text(gettext("The passwords don't match. Please try again."));
        $("#login-register").attr('disabled','disabled');
    }
}

function validateEmail(email) {
    var re = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    return re.test(email);
}

function registrationIsValid() {
    var username = $("#register-username").val();
    var password = $("#password").val();
    var email = $("#email").val();
    
    var failed = false;
    if (username === "" || $("#username-taken-error").text() != "") {
        failed = true;
        $("#username-taken-error").text(gettext("You need to enter a valid username."));
    } else {
        $("#username-taken-error").empty();
    }
    if (password === "") {
        failed = true;
        $("#password-error").text(gettext("You need to enter a password."));
    } else if (password.length < minPasswordLength()) {
        failed = true;
        $("#password-error").text(shortPasswordMessage());
    } else if (password !== $("#password-confirm").val()) {
        failed = true;
        $("#password-error").text(gettext("The passwords don't match. Please try again."));
    } else {
        $("#password-error").empty();
    }
    if (!validateEmail(email)) {
        failed = true;
        $("#email-error").text(gettext("You need to enter a valid email."));
    } else {
        $("#email-error").empty();
    }
    
    if (!failed) {
        $("#password-actual").val(hashPassword(password));
    }
    return !failed;
}

function registerSubmit(e) {
    if (!registrationIsValid()) {
        e.preventDefault();
    }
}

