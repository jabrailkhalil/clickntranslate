# Translation results

## Translating a screen area

In **Settings → Translation → Show result**, choose the full window or the
compact card for a screen area. The card sits over the selection. Drag its
header to move it. Copy, capture the same region again, open the editable
window or press Esc to close. Expanding the card keeps the original text,
translation and engine without sending another request or adding history twice.

To repeat a capture without opening the card, assign **Translate the same area
again** in **Application → Keyboard shortcuts**. On Linux, bind
`clickntranslate --repeat-area` in the desktop's shortcut settings. The
shortcut starts unassigned. Only the rectangle is kept for the session.
Reuse across restarts requires enabling area memory and saving a selection.
If the display or scaling has changed, select the area again.

The compact translation and repeat action were inspired by
[Reda6Dev’s Arabic edition](https://github.com/Reda6Dev/clickntranslate).

## Editable translation window

The result window now keeps the source and translation visible together. It
uses two columns in a wide window and stacks the fields when narrowed. Both
fields accept plain-text editing with independent undo; long lines, including
unbroken words and URLs, wrap inside their own scrollable editor.

Each language selector belongs to its own field. Swap exchanges the languages
and the current texts. Switching languages or providers keeps unsubmitted drafts
local. By default, press Translate or Ctrl+Enter to submit the current text.

**Translate as I type** is off by default. When you enable it in Translation
settings, the selected engine receives source edits after a pause in the
translation window. Online engines and APIs receive this text over the internet.
The delay (`auto_translate_delay_ms`, 0.2–5 s, default 0.6 s) is independent of the
Dynamic translation interval. Offline engines use that delay directly. Online
and API providers wait at least one second between automatic requests. Further
edits restart the timer. Automatic requests leave history and the clipboard
untouched and report missing providers in the status line. Editing the result
or clearing the source cancels the timer.

Press Translate or Ctrl+Enter (Command+Enter on macOS) to send immediately.
Enter inserts a new line. Copy always copies the current output.

Every request captures its source text, language pair and selected engine. An
edit, another language selection, a swap or closing the window cancels that
request and invalidates its response. An old answer cannot overwrite a newer
draft, create a history entry or replace the clipboard. Errors preserve both
fields; lengthy error details are available in the status tooltip without
shrinking the editors. Theme and font notifications that do not change the
text leave the draft and active request intact.

The shared appearance manager still handles global scaling, an independent
scale for this window, themed controls and fitting to the available monitor.
Manual resizing and showing the window again preserve both texts. The main
window's fixed layout and capture overlays are unchanged.

## Integration with the Mac work

Integrated on 2026-09-07 into `codex/macos-1.7.1` from commit
`c55a899a35e20f051b62e0ce75a26491b811f22a`, preserving the earlier native Mac
fixes. Cocoa testing found that stacked editors could exceed their frames at
the default font scale; the outer layout now updates the window's minimum
height when it reflows. Real Google forward/reverse requests and a controlled
LibreTranslate HTTP 503 were exercised in the native window. Drafts and the
selected provider remained intact on error. See [MACOS_QA.md](MACOS_QA.md) for
the current build, native rendering results and remaining system-level checks.

Original handoff instructions:

This change is on `codex/translation-workspace`, based on the prepared Mac
commit `d52a5f0`. It edits the result-window class in `main.py` and its tests;
native Mac integration and build scripts are not modified. The Mac agent can
fetch and cherry-pick the result-window commit onto its working branch after
saving its own changes. Check the merge in `main.py` and run:

```bash
QT_QPA_PLATFORM=offscreen .venv-macos/bin/python -m pytest -q tests/test_translation_workspace.py tests/test_translation_result_ui.py tests/test_window_appearance.py tests/test_shared_button_appearance.py
```

The native acceptance should also exercise typing, swap, Command+Enter, both
themes, resizing and Retina in a real result window. The Windows preview does
not establish native Mac behavior.

## Regression coverage

`tests/test_translation_workspace.py` checks current edited input and engine
selection, a real worker-thread response, reverse translation, independent
undo, empty input, stale responses, closing during a request, long error text,
keyboard input, six UI languages, both themes, resizing, scaling and a small
screen. Existing tests cover the main/selection/area callers, automatic copy,
per-mode language persistence, shared buttons and appearance.

Validation on 2026-09-06:

- Windows full suite: 1,058 passed, 32 skipped, 871 subtests passed.
- Windows focused UI suite after the final focus adjustment and additional
  pending-request appearance test: 79 passed.
- Ubuntu 22.04 / Qt offscreen: 182 passed, 1 skipped across the UI, translation
  chunking and Mac-support suites; all 25 workspace tests passed again after
  the final adjustment.
- Reviewed native Windows rendering and offscreen light/dark previews, including
  narrow windows. Native macOS acceptance is still required.
