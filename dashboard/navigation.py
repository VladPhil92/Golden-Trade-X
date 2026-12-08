"""Pure navigation controller for offline UI-03 preparation.

No GUI framework, persistence, external input parser, broker or action channel.
"""
from dataclasses import dataclass, replace
from enum import Enum

from dashboard.presentation import Evidence, Language, ShellState, Theme, View, present

MAX_HISTORY = 12
_VIEWS = tuple(View)


class Direction(Enum):
    NEXT = "next"
    PREVIOUS = "previous"
    BACK = "back"
    FORWARD = "forward"
    HOME = "home"


@dataclass(frozen=True)
class Navigation:
    shell: ShellState = ShellState()
    back: tuple = ()
    forward: tuple = ()

    def __post_init__(self):
        if not isinstance(self.shell, ShellState):
            raise TypeError("Expected ShellState")
        for history in (self.back, self.forward):
            if type(history) is not tuple or len(history) > MAX_HISTORY:
                raise ValueError("Invalid history")
            if any(not isinstance(view, View) for view in history):
                raise ValueError("Invalid history view")

    def select(self, view: View):
        if not isinstance(view, View):
            raise ValueError("Expected View")
        if view is self.shell.view:
            return self
        return replace(self, shell=self.shell.navigate(view),
                       back=(self.back + (self.shell.view,))[-MAX_HISTORY:],
                       forward=())

    def move(self, direction: Direction):
        if not isinstance(direction, Direction):
            raise ValueError("Expected Direction")
        if direction is Direction.HOME:
            return self.select(View.OVERVIEW)
        if direction in (Direction.NEXT, Direction.PREVIOUS):
            delta = 1 if direction is Direction.NEXT else -1
            index = _VIEWS.index(self.shell.view) + delta
            return self.select(_VIEWS[index]) if 0 <= index < len(_VIEWS) else self
        if direction is Direction.BACK:
            if not self.back:
                return self
            return replace(self, shell=self.shell.navigate(self.back[-1]),
                           back=self.back[:-1],
                           forward=(self.forward + (self.shell.view,))[-MAX_HISTORY:])
        if not self.forward:
            return self
        return replace(self, shell=self.shell.navigate(self.forward[-1]),
                       forward=self.forward[:-1],
                       back=(self.back + (self.shell.view,))[-MAX_HISTORY:])

    def with_language(self, language: Language):
        return replace(self, shell=self.shell.with_language(language))

    def with_theme(self, theme: Theme):
        return replace(self, shell=self.shell.with_theme(theme))

    def with_evidence(self, evidence: Evidence):
        return replace(self, shell=self.shell.with_evidence(evidence))

    def reset(self):
        """Return to empty default local presentation; no process controls."""
        return Navigation()


def describe(navigation: Navigation):
    if not isinstance(navigation, Navigation):
        raise TypeError("Expected Navigation")
    report = present(navigation.shell)
    index = _VIEWS.index(navigation.shell.view)
    report["navigation_controls"] = {
        "back": bool(navigation.back),
        "forward": bool(navigation.forward),
        "next": index < len(_VIEWS) - 1,
        "previous": index > 0,
        "home": navigation.shell.view is not View.OVERVIEW,
    }
    return report
