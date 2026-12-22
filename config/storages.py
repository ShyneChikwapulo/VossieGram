"""Where uploads and static files are kept."""


def storages_config(manifest):
    """With manifest, static files get hashed names and compressed copies, which needs collectstatic
    to have run. Built images turn it on; development leaves it off.
    """
    static = (
        'servestatic.storage.CompressedManifestStaticFilesStorage'
        if manifest else 'django.contrib.staticfiles.storage.StaticFilesStorage'
    )
    return {
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': static},
    }
