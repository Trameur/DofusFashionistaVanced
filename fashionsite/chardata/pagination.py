# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Choose page numbers to link in long lists."""

PAGINATION_STRIDE = 10

PAGINATION_NEIGHBOURS = 3


def pagination_items(page, stride=PAGINATION_STRIDE,
                     neighbours=PAGINATION_NEIGHBOURS):
    """Return page numbers with None for each ellipsis."""
    total = page.paginator.num_pages
    shown = {1, total, page.number}
    shown.update(n for n in range(page.number - neighbours,
                                  page.number + neighbours + 1)
                 if 1 <= n <= total)
    shown.update(range(stride, total + 1, stride))

    rendered = []
    previous = 0
    for number in sorted(shown):
        if number > previous + 1:
            rendered.append(None)
        rendered.append(number)
        previous = number
    return rendered
