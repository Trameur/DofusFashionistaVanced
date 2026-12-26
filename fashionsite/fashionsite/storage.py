from django.contrib.staticfiles.storage import (
    HashedFilesMixin,
    ManifestStaticFilesStorage,
)


class LenientManifestStaticFilesStorage(ManifestStaticFilesStorage):
    """Use unhashed URLs for missing static assets."""
    manifest_strict = False

    def url(self, name, force=False):
        try:
            return super().url(name, force=force)
        except ValueError:
            return super(HashedFilesMixin, self).url(name)
