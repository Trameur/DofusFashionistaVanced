var changelogLoaded = false;

function loadChangelog() {
    if (changelogLoaded) {
        return;
    }
    changelogLoaded = true;
    var body = document.getElementById('changelog-body');
    var url = window.CHANGELOG_CONTENT_URL || '/changelog-content/';
    fetch(url)
        .then(function (r) { return r.ok ? r.text() : Promise.reject(r.status); })
        .then(function (html) { body.innerHTML = html; })
        .catch(function () { changelogLoaded = false; });
}

// The link shows a mark while its newest entry is unread; without localStorage it always shows.
var CHANGELOG_SEEN_KEY = 'changelog_seen';

function changelogLatestKey() {
    var link = document.getElementById('changelog-link');
    return link ? (link.getAttribute('data-changelog-latest') || '') : '';
}

function markChangelogIfUnseen() {
    var latest = changelogLatestKey();
    var mark = document.getElementById('changelog-new');
    if (!latest || !mark) {
        return;
    }
    var seen = null;
    try { seen = localStorage.getItem(CHANGELOG_SEEN_KEY); } catch (e) {}
    mark.hidden = (seen === latest);
}

function rememberChangelogSeen() {
    var latest = changelogLatestKey();
    if (latest) {
        try { localStorage.setItem(CHANGELOG_SEEN_KEY, latest); } catch (e) {}
    }
    var mark = document.getElementById('changelog-new');
    if (mark) {
        mark.hidden = true;
    }
}

function openChangelog() {
    loadChangelog();
    rememberChangelogSeen();
    document.getElementById('changelog-overlay').style.display = 'block';
    document.getElementById('changelog-modal').style.display = 'flex';
}
markChangelogIfUnseen();
function closeChangelog() {
    document.getElementById('changelog-overlay').style.display = 'none';
    document.getElementById('changelog-modal').style.display = 'none';
}
document.addEventListener('keydown', function(e) {
    if (e.key === 'Escape') closeChangelog();
});
