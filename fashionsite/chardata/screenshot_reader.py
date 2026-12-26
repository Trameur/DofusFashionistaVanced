# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Share Tesseract language options between inventory and build import."""

# Each option pairs a site language with its Tesseract model.
OCR_LANGUAGES = [('en', 'eng'), ('fr', 'fra'), ('es', 'spa'),
                 ('pt', 'por'), ('de', 'deu')]


def language_options(language):
    """Return language options with the current language selected."""
    return [{'code': code, 'tesseract': tesseract,
             'selected': code == language}
            for code, tesseract in OCR_LANGUAGES]
