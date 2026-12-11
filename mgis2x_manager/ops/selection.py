"""Layer selection that survives filtering and sorting."""
from __future__ import annotations


class Selection:
    """A set of selected layer indices plus the last two clicked indices.

    ``anchor`` and ``last`` support range selection: :meth:`select_range`
    selects everything between them in the order currently shown.
    """

    def __init__(self):
        self._sel = set()
        self.anchor = None
        self.last = None

    def __contains__(self, index) -> bool:
        return index in self._sel

    def __len__(self) -> int:
        return len(self._sel)

    @property
    def indices(self) -> frozenset:
        return frozenset(self._sel)

    def toggle(self, index: int, on=None) -> None:
        on = (index not in self._sel) if on is None else bool(on)
        if on:
            self._sel.add(index)
        else:
            self._sel.discard(index)
        self.anchor, self.last = self.last, index

    def set_many(self, indices, on: bool = True) -> None:
        if on:
            self._sel.update(indices)
        else:
            self._sel.difference_update(indices)

    def replace(self, indices) -> None:
        self._sel = set(indices)

    def clear(self) -> None:
        self._sel.clear()
        self.anchor = self.last = None

    def select_range(self, order: list) -> int:
        """Select every index between ``anchor`` and ``last`` in ``order``.

        Returns how many were added (0 when either end is not in ``order``).
        """
        if self.anchor is None or self.last is None:
            return 0
        try:
            a, b = order.index(self.anchor), order.index(self.last)
        except ValueError:
            return 0
        lo, hi = min(a, b), max(a, b)
        new = set(order[lo:hi + 1]) - self._sel
        self._sel.update(new)
        return len(new)

    def hidden_count(self, visible) -> int:
        """Selected indices not in ``visible``."""
        return len(self._sel - set(visible))
