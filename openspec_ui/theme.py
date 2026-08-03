"""Stage presentation: the single source of truth for what a stage looks like.

Every place a pipeline stage is drawn — the kanban column heading, a card's
accent border, the dashboard's stage badge — reads its colour and glyph from
`STAGE_STYLE` here. Defining it once is what makes "the same stage is the same
colour everywhere" mechanically true rather than a convention three call sites
have to remember.

Colours are semantic Textual tokens, never literals, so the mapping survives a
theme switch and reads correctly on light, dark, and ANSI themes.

Only tokens that resolve to a concrete colour are used here. Textual's `$text`,
`$text-muted` and `$text-disabled` are `auto` values that pick their colour from
the background they are drawn on; that works in a stylesheet, but inside
`Content.from_markup` — which is how DataTable cells are coloured — there is no
backdrop to resolve against and `auto` collapses to black, which is invisible on
any dark theme. `$foreground-muted`, `$foreground-disabled`, `$text-accent` and
`$text-success` are concrete and theme-aware, so they behave in both places.
"""

from __future__ import annotations

from dataclasses import dataclass

from textual.content import Content

from openspec_ui.client import Change, ChangeStage

__all__ = [
    "StageStyle",
    "STAGE_STYLE",
    "stage_style",
    "stage_markup",
    "progress_bar",
    "PROGRESS_WIDTH",
]

#: Default width of a progress bar, in cells.
PROGRESS_WIDTH = 16


@dataclass(frozen=True)
class StageStyle:
    """How one pipeline stage is drawn."""

    #: Textual theme token used for this stage's text (no leading `$`).
    token: str
    #: Glyph prefixed to the stage in badges and column headings.
    glyph: str
    #: CSS class applied to widgets representing this stage.
    css_class: str


STAGE_STYLE: dict[str, StageStyle] = {
    ChangeStage.DRAFT: StageStyle(
        token="foreground-muted", glyph="○", css_class="stage-draft"
    ),
    ChangeStage.IN_PROGRESS: StageStyle(
        token="text-accent", glyph="◆", css_class="stage-active"
    ),
    ChangeStage.COMPLETED: StageStyle(
        token="text-success", glyph="●", css_class="stage-completed"
    ),
    ChangeStage.ARCHIVED: StageStyle(
        token="foreground-disabled", glyph="·", css_class="stage-archived"
    ),
}

#: Fallback for an unrecognised stage, so a future CLI stage never crashes a render.
_FALLBACK = StageStyle(token="foreground-muted", glyph="·", css_class="stage-draft")


def stage_style(stage: str) -> StageStyle:
    """Return the presentation for `stage`, falling back rather than raising."""
    return STAGE_STYLE.get(stage, _FALLBACK)


def stage_markup(stage: str) -> str:
    """Render a stage as console markup: its glyph and name in its stage colour."""
    style = stage_style(stage)
    return f"[${style.token}]{style.glyph} {stage}[/]"


def progress_bar(change: Change, width: int = PROGRESS_WIDTH) -> Content:
    """A block-glyph progress bar tinted with the change's stage colour.

    The track uses $foreground-muted for the reason given above: an `auto`
    token has no backdrop to resolve against inside Content markup and would
    collapse to black.
    """
    token = stage_style(change.stage).token
    if change.total_tasks <= 0:
        return Content.from_markup(f"[$foreground-muted]{'─' * width}[/]")
    filled = round((change.completed_tasks / change.total_tasks) * width)
    return Content.from_markup(
        f"[${token}]{'█' * filled}[/][$foreground-muted]{'░' * (width - filled)}[/]"
    )
