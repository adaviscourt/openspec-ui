"""Theme-following: nothing hard-coded, nothing unreadable, on any theme.

The app ships no palette of its own — every colour comes from the active
Textual theme. These tests walk each screen under a truecolor light theme, a
truecolor dark theme and an ANSI theme, and assert that:

* no text is rendered in a colour too close to what it sits on, and
* no truecolor literal reaches the screen while an ANSI theme is active, which
  is the signature of a hard-coded colour bypassing the theme.
"""

from __future__ import annotations

import pytest
from textual.command import CommandPalette

from conftest import FakeClient, screen_lines, settle

THEMES = ["textual-dark", "textual-light", "ansi-dark"]

#: Below this ratio a foreground is not readable against its background.
MIN_CONTRAST = 1.35


def _luminance(triplet) -> float:
    def channel(value: int) -> float:
        c = value / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(v) for v in (triplet.red, triplet.green, triplet.blue))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(fg, bg) -> float:
    a, b = _luminance(fg), _luminance(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def audit(app, label: str) -> list[str]:
    """Return readability and hard-coded-colour problems on the current screen.

    Textual's built-in command palette is skipped: it is framework chrome we
    neither compose nor style, and its border half-blocks and search glyph are
    deliberately low-contrast decoration.
    """
    if isinstance(app.screen, CommandPalette):
        return []

    problems: list[str] = []
    for strip in app.screen._compositor.render_strips():
        for segment in strip._segments:
            text = segment.text.strip()
            if not text or segment.style is None:
                continue
            fg, bg = segment.style.color, segment.style.bgcolor
            if fg is None or bg is None:
                continue
            fg_true = not fg.is_default and fg.triplet is not None
            bg_true = not bg.is_default and bg.triplet is not None
            if fg_true and bg_true:
                ratio = contrast(fg.triplet, bg.triplet)
                if ratio < MIN_CONTRAST:
                    problems.append(f"{label}: {text!r} contrast {ratio:.2f}")
            elif not fg.is_default and not bg.is_default and fg == bg:
                problems.append(f"{label}: {text!r} foreground equals background")

            # Under an ANSI theme every themed colour arrives as a palette
            # entry, so a truecolor triplet can only be a literal of ours.
            if app.native_ansi_color:
                for color in (fg, bg):
                    if color is not None and not color.is_default and color.triplet:
                        problems.append(f"{label}: hard-coded colour {color.name}")
    return problems


async def walk_screens(app, pilot, label: str) -> list[str]:
    """Visit every screen in turn, auditing each."""
    problems: list[str] = []

    async def visit(name: str) -> None:
        await settle(app, pilot)
        problems.extend(audit(app, f"{label}/{name}"))

    await visit("dashboard")

    await pilot.press("k")
    await visit("kanban")

    await pilot.press("d")
    await settle(app, pilot)
    await pilot.press("enter")
    await visit("change detail")

    await pilot.press("d")
    await settle(app, pilot)
    await pilot.press("n")
    await visit("new-change modal")
    await pilot.press("escape")
    await settle(app, pilot)

    app.open_spec("core-engine")
    await visit("spec detail")
    await pilot.press("escape")
    await settle(app, pilot)

    await pilot.press("slash")
    await pilot.pause()
    for char in "reb":
        await pilot.press(char)
    await visit("filter active")

    return problems


@pytest.mark.parametrize("theme", THEMES)
async def test_screens_are_readable_under_theme(make_app, tmp_path, theme):
    tasks = tmp_path / "tasks.md"
    tasks.write_text("## 1. Section\n- [x] 1.1 done\n- [ ] 1.2 pending\n")
    client = FakeClient(artifacts={"tasks": [tasks]})
    app = make_app(client)
    async with app.run_test(size=(100, 30)) as pilot:
        app.theme = theme
        await settle(app, pilot)
        problems = await walk_screens(app, pilot, theme)
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("theme", THEMES)
async def test_theme_switch_does_not_break_rendering(make_app, theme):
    """Switching theme mid-session must repaint, not blank the screen."""
    app = make_app()
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(app, pilot)
        app.theme = theme
        await settle(app, pilot)
        body = [line for line in screen_lines(app)[2:-2] if line.strip()]
        assert body, f"screen rendered empty under {theme}"
        assert not audit(app, theme)


async def test_no_theme_preference_is_persisted(make_app):
    """Theme is session-only — a fresh app starts on the default."""
    app = make_app()
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(app, pilot)
        default = app.theme
        app.theme = "nord"
        await pilot.pause()
        assert app.theme == "nord"

    fresh = make_app()
    async with fresh.run_test(size=(100, 30)) as pilot:
        await settle(fresh, pilot)
        assert fresh.theme == default


def test_stylesheet_has_no_colour_literals():
    """Colour belongs to the theme; the stylesheet may only name tokens."""
    import re

    from openspec_ui.app import OpenSpecUIApp

    from conftest import REPO_ROOT

    css = (REPO_ROOT / "openspec_ui" / OpenSpecUIApp.CSS_PATH).read_text()
    # Strip comments and id selectors before looking for hex values.
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r"^\s*#[\w-]+", "", css, flags=re.M)
    literals = re.findall(r"#[0-9a-fA-F]{3,8}\b", css)
    assert not literals, f"hard-coded colours in stylesheet: {literals}"
