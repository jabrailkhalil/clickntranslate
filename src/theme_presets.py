"""Color theme presets shared by the main window, dialogs and capture overlays.

The two original entries keep their historical names because they are stored
in every existing configuration file. Additional presets use stable ASCII
keys; their visible names come from the localized settings catalogs.
"""

LEGACY_DARK = "Темная"
LEGACY_LIGHT = "Светлая"
DEFAULT_THEME = LEGACY_DARK

# Dark-theme ink: a soft off-white instead of pure #ffffff so headings, labels
# and button captions do not glare against the near-black surfaces.
SOFT_WHITE = "#eee7f5"

# One picker row per palette. The concrete keys are also the on-disk values,
# so all six original presets keep their appearance across an upgrade.
FAMILIES = (
    ("theme_classic", LEGACY_DARK, LEGACY_LIGHT),
    ("theme_ocean", "midnight", "frost"),
    ("theme_amber", "ember", "sand"),
    ("theme_forest", "forest", "winter_forest"),
)
PRESETS = {
    key: {"dark": key == night, "pair": day if key == night else night,
          "label_key": label}
    for label, night, day in FAMILIES for key in (night, day)
}
PRESET_ORDER = tuple(PRESETS)


def theme_choices(theme):
    """Offer the same brightness in all families, in a stable order."""
    dark = is_dark_theme(theme)
    return tuple(night if dark else day for _, night, day in FAMILIES)


LEGACY_MAIN_THEMES = {
    LEGACY_DARK: {
        "background": "#121212",
        "text_color": SOFT_WHITE,
        "button_background": "#1e1e1e",
        "button_border": "#550000",
        "button_hover": "#333333",
        "item_hover_background": "#333333",
        "item_hover_color": SOFT_WHITE,
        "item_selected_background": "#444444",
        "item_selected_color": SOFT_WHITE,
    },
    LEGACY_LIGHT: {
        "background": "#f0edf3",
        "text_color": "#241f2a",
        "button_background": "#e7e1eb",
        "button_border": "#bcb2c7",
        "button_hover": "#dcd4e2",
        "item_hover_background": "#ddd5e3",
        "item_hover_color": "#241f2a",
        "item_selected_background": "#cec3d8",
        "item_selected_color": "#241f2a",
    },
}

_CUSTOM = {
    "midnight": {
        "background": "#0d1422",
        "text_color": "#e8eefc",
        "button_background": "#17233a",
        "button_border": "#36517a",
        "button_hover": "#223454",
        "item_hover_background": "#1b2b45",
        "item_hover_color": "#f2f6ff",
        "item_selected_background": "#28426c",
        "item_selected_color": SOFT_WHITE,
        "classic": {
            "background": "#0d1422",
            "surface": "#0f1829",
            "card": "#152036",
            "field": "#152036",
            "field_alt": "#182640",
            "text": "#e8eefc",
            "muted": "#91a6c8",
            "border": "#2c4163",
            "soft_border": "#2c4163",
            "header": "#101b30",
            "header_border": "#293d5c",
            "accent": "#4f7fce",
            "accent_hover": "#6494e0",
            "accent_text": "#9dc1ff",
            "selected": "#203657",
            "hover": "#1b2c48",
            "danger": "#f0a0ab",
            "danger_hover": "#452a36",
            "scroll": "#537fbe",
        },
        "button": {
            "surface": "#17243b",
            "hover": "#223554",
            "pressed": "#2c446a",
            "text": "#e8eefc",
            "border": "#3c567d",
            "accent": "#4f7fce",
            "accent_hover": "#6494e0",
            "accent_pressed": "#3e68ae",
            "focus": "#9dc1ff",
            "danger": "#f0a0ab",
            "danger_hover": "#452a36",
            "danger_pressed": "#583441",
            "disabled": "#7184a2",
            "disabled_surface": "#182235",
            "disabled_border": "#34455f",
        },
    },
    "frost": {
        "background": "#edf4fc",
        "text_color": "#172437",
        "button_background": "#dce9f8",
        "button_border": "#93b4da",
        "button_hover": "#c9dcf2",
        "item_hover_background": "#d3e3f5",
        "item_hover_color": "#172437",
        "item_selected_background": "#bcd3ec",
        "item_selected_color": "#172437",
        "classic": {
            "background": "#edf4fc",
            "surface": "#eaf2fb",
            "card": "#e0ebf7",
            "field": "#e0ebf7",
            "field_alt": "#d7e5f4",
            "text": "#172437",
            "muted": "#5c718d",
            "border": "#b5cde7",
            "soft_border": "#b5cde7",
            "header": "#dae8f7",
            "header_border": "#aec7e2",
            "accent": "#4776bd",
            "accent_hover": "#3b66a7",
            "accent_text": "#2f5da5",
            "selected": "#cbdcf0",
            "hover": "#d4e4f4",
            "danger": "#9d3548",
            "danger_hover": "#e7d9dd",
            "scroll": "#6f94c7",
        },
        "button": {
            "surface": "#f4f9ff",
            "hover": "#e2eefb",
            "pressed": "#d2e3f5",
            "text": "#1a2b43",
            "border": "#aac4e1",
            "accent": "#4776bd",
            "accent_hover": "#3b66a7",
            "accent_pressed": "#32578f",
            "focus": "#75a2e0",
            "danger": "#9d3548",
            "danger_hover": "#e7d9dd",
            "danger_pressed": "#dfc5cc",
            "disabled": "#8597ae",
            "disabled_surface": "#e4edf7",
            "disabled_border": "#c2d5ea",
        },
    },
    "ember": {
        "background": "#191310",
        "text_color": "#f7ede4",
        "button_background": "#2a1f19",
        "button_border": "#6b4734",
        "button_hover": "#3a2a20",
        "item_hover_background": "#30231b",
        "item_hover_color": "#fff5ec",
        "item_selected_background": "#493224",
        "item_selected_color": SOFT_WHITE,
        "classic": {
            "background": "#191310",
            "surface": "#1c1511",
            "card": "#241b15",
            "field": "#241b15",
            "field_alt": "#2b2019",
            "text": "#f7ede4",
            "muted": "#b39c8a",
            "border": "#4d392d",
            "soft_border": "#4d392d",
            "header": "#211813",
            "header_border": "#423127",
            "accent": "#b96d41",
            "accent_hover": "#cd7f50",
            "accent_text": "#f2bd96",
            "selected": "#3c2a20",
            "hover": "#30231b",
            "danger": "#eaa3a3",
            "danger_hover": "#57302f",
            "scroll": "#a86b49",
        },
        "button": {
            "surface": "#2a201a",
            "hover": "#3a2b22",
            "pressed": "#49362a",
            "text": "#f5e9df",
            "border": "#5f4738",
            "accent": "#b96d41",
            "accent_hover": "#cd7f50",
            "accent_pressed": "#9d5a35",
            "focus": "#f2bd96",
            "danger": "#eaa3a3",
            "danger_hover": "#57302f",
            "danger_pressed": "#6b3b38",
            "disabled": "#8c7a6d",
            "disabled_surface": "#2b231e",
            "disabled_border": "#493b31",
        },
    },
    "sand": {
        "background": "#f5f0e6",
        "text_color": "#2c231b",
        "button_background": "#eadfce",
        "button_border": "#c2ae94",
        "button_hover": "#ddcfb9",
        "item_hover_background": "#e3d6c3",
        "item_hover_color": "#2c231b",
        "item_selected_background": "#d8c7ae",
        "item_selected_color": "#2c231b",
        "classic": {
            "background": "#f5f0e6",
            "surface": "#f4efe5",
            "card": "#ece4d7",
            "field": "#ece4d7",
            "field_alt": "#e5dbcb",
            "text": "#2c231b",
            "muted": "#7f6f5f",
            "border": "#d3c3ae",
            "soft_border": "#d3c3ae",
            "header": "#ebe2d3",
            "header_border": "#ccbba3",
            "accent": "#9a5c35",
            "accent_hover": "#864e2c",
            "accent_text": "#8b502d",
            "selected": "#e1d2bd",
            "hover": "#e6dac9",
            "danger": "#9d3548",
            "danger_hover": "#ecd9d8",
            "scroll": "#b08a6a",
        },
        "button": {
            "surface": "#f8f3eb",
            "hover": "#ebe0d1",
            "pressed": "#ded0bc",
            "text": "#362a20",
            "border": "#cab8a0",
            "accent": "#975832",
            "accent_hover": "#864e2c",
            "accent_pressed": "#754326",
            "focus": "#c68b62",
            "danger": "#9d3548",
            "danger_hover": "#ecd9d8",
            "danger_pressed": "#e2c3c3",
            "disabled": "#998a7a",
            "disabled_surface": "#ebe3d7",
            "disabled_border": "#d7c9b8",
        },
    },
    "forest": {
        "background": "#0f1b18",
        "text_color": "#e2f1e9",
        "button_background": "#1b322a",
        "button_border": "#456459",
        "button_hover": "#264239",
        "item_hover_background": "#203b32",
        "item_hover_color": "#f0fbf6",
        "item_selected_background": "#2b4d40",
        "item_selected_color": "#f0fbf6",
        "classic": {
            "background": "#0f1b18", "surface": "#13241e", "card": "#182d26",
            "field": "#162a23", "field_alt": "#1d332b", "text": "#e2f1e9",
            "muted": "#9ebcb0", "border": "#39584c", "soft_border": "#2e4a3e",
            "header": "#13261f", "header_border": "#2a483b", "accent": "#29765b",
            "accent_hover": "#308365", "accent_text": "#87dcb2",
            "selected": "#254b3b", "hover": "#213d32", "danger": "#ffada8",
            "danger_hover": "#472b2a", "scroll": "#538d72",
        },
        "button": {
            "surface": "#1b322a", "hover": "#264239", "pressed": "#345646",
            "text": "#e2f1e9", "border": "#456459", "accent": "#29765b",
            "accent_hover": "#308365", "accent_pressed": "#205e49", "focus": "#87dcb2",
            "danger": "#ffada8", "danger_hover": "#472b2a", "danger_pressed": "#603233",
            "disabled": "#849c92", "disabled_surface": "#172820", "disabled_border": "#32483f",
        },
    },
    "winter_forest": {
        "background": "#f6fbf9",
        "text_color": "#17352d",
        "button_background": "#e1eee9",
        "button_border": "#aac8bd",
        "button_hover": "#daeee5",
        "item_hover_background": "#e2f1eb",
        "item_hover_color": "#17352d",
        "item_selected_background": "#c7e6d9",
        "item_selected_color": "#153128",
        "classic": {
            "background": "#f6fbf9", "surface": "#eef7f3", "card": "#e8f4ee",
            "field": "#ffffff", "field_alt": "#ebf5f0", "text": "#17352d",
            "muted": "#526e63", "border": "#accbbe", "soft_border": "#c7ded4",
            "header": "#deeee7", "header_border": "#b9d7c9", "accent": "#247256",
            "accent_hover": "#1c6249", "accent_text": "#135d43",
            "selected": "#cae9dc", "hover": "#e0f2e9", "danger": "#a53646",
            "danger_hover": "#ffe5e5", "scroll": "#6d9e8d",
        },
        "button": {
            "surface": "#edf7f2", "hover": "#daeee5", "pressed": "#c1e3d4",
            "text": "#17352d", "border": "#a7c7ba", "accent": "#247256",
            "accent_hover": "#1c6249", "accent_pressed": "#174e3c", "focus": "#1e7858",
            "danger": "#a53646", "danger_hover": "#ffe5e5", "danger_pressed": "#f7ced0",
            "disabled": "#748e83", "disabled_surface": "#edf3ef", "disabled_border": "#ccdcd4",
        },
    },
}


def normalize_theme(value, default=DEFAULT_THEME):
    """Return a known preset key; unknown values keep the safe dark default."""
    aliases = {
        "dark": LEGACY_DARK,
        "light": LEGACY_LIGHT,
        "тёмная": LEGACY_DARK,
        "светлая": LEGACY_LIGHT,
    }
    if isinstance(value, str):
        candidate = value.strip()
        if candidate in PRESETS:
            return candidate
        lowered = candidate.lower()
        if lowered in aliases:
            return aliases[lowered]
    return default if default in PRESETS else DEFAULT_THEME


def is_dark_theme(theme):
    """True for dark presets, including the historical dark/light names."""
    if isinstance(theme, str):
        key = theme.strip()
        preset = PRESETS.get(key)
        if preset is not None:
            return bool(preset["dark"])
        lowered = key.lower()
        if any(marker in lowered for marker in ("свет", "light", "white", "frost", "sand")):
            return False
        if any(marker in lowered for marker in ("тем", "dark", "midnight", "ember")):
            return True
    return True


def paired_theme(theme):
    """The light/dark counterpart used by the title-bar theme button."""
    key = normalize_theme(theme)
    return PRESETS[key]["pair"]


def active_theme():
    """The custom preset currently applied to the application, if any.

    Historical tests set the application property to bare ``dark``/``light``;
    those aliases deliberately resolve to the original themes so their exact
    reference colours stay valid.
    """
    try:
        from PyQt5 import QtWidgets
        app = QtWidgets.QApplication.instance()
    except Exception:
        return None
    if app is None:
        return None
    value = app.property("ui_theme")
    if isinstance(value, str) and value in _CUSTOM:
        return value
    return None


def _custom_for_dark(dark, theme=None):
    key = active_theme() if theme is None else theme
    if key not in _CUSTOM:
        return None
    if bool(_CUSTOM[key].get("classic", {})) and is_dark_theme(key) != bool(dark):
        return None
    return _CUSTOM[key]


def custom_classic_palette(dark, theme=None):
    entry = _custom_for_dark(dark, theme)
    return dict(entry["classic"]) if entry is not None else None


def custom_button_palette(dark, theme=None):
    entry = _custom_for_dark(dark, theme)
    return dict(entry["button"]) if entry is not None else None


def main_theme_for(theme):
    key = normalize_theme(theme)
    if key in LEGACY_MAIN_THEMES:
        return dict(LEGACY_MAIN_THEMES[key])
    entry = _CUSTOM[key]
    return {name: entry[name] for name in (
        "background", "text_color", "button_background", "button_border",
        "button_hover", "item_hover_background", "item_hover_color",
        "item_selected_background", "item_selected_color",
    )}


def all_main_themes():
    """Every stored preset; ``main.THEMES`` is built from this mapping."""
    return {key: main_theme_for(key) for key in PRESET_ORDER}


def chrome_tokens(theme):
    """Secondary surface colours that complement the shared classic palette.

    Legacy values are returned verbatim so existing pixel-level tests and
    screenshots remain unchanged. Custom presets derive each token from their
    own palette instead of falling back to purple-on-grey chrome.
    """
    dark = is_dark_theme(theme)
    if dark:
        legacy = {
            "shadow_surface": "#302938",
            "shadow_border": "#8c739f",
            "engine_panel_divider": "#494550",
            "engine_panel_text": "#b9adc8",
            "input_border": "#3a3547",
            "input_border_focus": "#a985d2",
            "heading": "#c4a3e8",
            "combo_popup_bg": "#20212a",
            "combo_field": "#25212c",
            "combo_field_border": "#62566e",
            "combo_hover": "#312938",
            "combo_focus": "#c5ace3",
            "combo_border_hover": "#6f598d",
            "combo_accent": "#9A7FC1",
            "combo_selection": "#5f4a88",
            "composer_bg": "#1d1922",
            "composer_border": "#62566e",
            "work_surface": "#121116",
            "work_edge": "#62566e",
            "work_divider": "#433a4c",
            "input_text": SOFT_WHITE,
            "muted_text": "#b5acbf",
            "hotkey_caption": "#b9b1c2",
            "hotkey_accent": "#c5b3df",
            "hotkey_divider": "#312b39",
            "hotkey_hover": "#282230",
            "hotkey_pressed": "#382c45",
            "hotkey_focus": "#b99adb",
            "settings_disabled_text": "#756B80",
            "report_hover": "#211b29",
            "assistant_section": "#a88bcc",
            "assistant_note": "#aaa0b8",
            "assistant_preview_bg": "#19171d",
            "assistant_preview_border": "#403749",
            "spin_bg": "#211d28",
            "spin_border": "#584963",
            "game_heading": "#A97BDD",
            "dialog_window": "#161319",
            "dialog_base": "#201c25",
            "dialog_text": SOFT_WHITE,
            "settings_text": SOFT_WHITE,
            "font_preview_bg": "#17181d",
            "font_preview_text": SOFT_WHITE,
            "font_preview_border": "#3d3948",
            "help_bg": "#18171c",
            "overlay_bg": "#121016",
            "table_header_bg": "#24212e",
            "table_even_bg": "#17181d",
            "table_odd_bg": "#20212a",
            "table_muted": "#aeb2bf",
            "missing_card_bg": "#111111",
            "missing_card_border": "#34313f",
            "missing_card_text": SOFT_WHITE,
            "missing_card_muted": "#b7b0c2",
            "popup_border": "#584963",
            "tooltip_bg": "#303030",
            "tooltip_text": SOFT_WHITE,
            "tooltip_border": "#505050",
            "feedback_button": "#211f28",
            "feedback_button_hover": "#322d3d",
            "error_bg": "#121212",
            "error_text": SOFT_WHITE,
            "error_button": "#1e1e1e",
            "error_button_hover": "#333333",
        }
    else:
        legacy = {
            "shadow_surface": "#e2d8ec",
            "shadow_border": "#927aa8",
            "engine_panel_divider": "#d9d2e0",
            "engine_panel_text": "#71657d",
            "input_border": "#cfc8df",
            "input_border_focus": "#8f7ab8",
            "heading": "#674586",
            "combo_popup_bg": "#f1edf4",
            "combo_field": "#f0ebf5",
            "combo_field_border": "#a999bb",
            "combo_hover": "#e7ddee",
            "combo_focus": "#79569b",
            "combo_border_hover": "#ad97cb",
            "combo_accent": "#8063a8",
            "combo_selection": "#cfc1df",
            "composer_bg": "#ffffff",
            "composer_border": "#927cab",
            "work_surface": "#f8f5fb",
            "work_edge": "#a999bb",
            "work_divider": "#d7cde3",
            "input_text": "#27222d",
            "muted_text": "#655b70",
            "hotkey_caption": "#62566e",
            "hotkey_accent": "#74558f",
            "hotkey_divider": "#d9d0e1",
            "hotkey_hover": "#e4dcea",
            "hotkey_pressed": "#d7c8e3",
            "hotkey_focus": "#8057a5",
            "settings_disabled_text": "#7c7087",
            "report_hover": "#ded6e5",
            "assistant_section": "#a88bcc",
            "assistant_note": "#71667d",
            "assistant_preview_bg": "#f8f6fb",
            "assistant_preview_border": "#ded5e8",
            "spin_bg": "#f2edf6",
            "spin_border": "#bcaacb",
            "game_heading": "#A97BDD",
            "dialog_window": "#eee9f2",
            "dialog_base": "#faf8fc",
            "dialog_text": "#302837",
            "settings_text": "#202124",
            "font_preview_bg": "#e9e4ed",
            "font_preview_text": "#202124",
            "font_preview_border": "#d7cde7",
            "help_bg": "#faf8fc",
            "overlay_bg": "#f5f3f7",
            "table_header_bg": "#f0eef7",
            "table_even_bg": "#ffffff",
            "table_odd_bg": "#f7f6fb",
            "table_muted": "#777777",
            "missing_card_bg": "#f0ecf3",
            "missing_card_border": "#d8d2e2",
            "missing_card_text": "#202124",
            "missing_card_muted": "#675f72",
            "popup_border": "#897397",
            "tooltip_bg": "#f7f7f7",
            "tooltip_text": "#252525",
            "tooltip_border": "#c9c9c9",
            "feedback_button": "#e8e3ec",
            "feedback_button_hover": "#dcd4e3",
            "error_bg": "#f0edf3",
            "error_text": "#241f2a",
            "error_button": "#e5dfe9",
            "error_button_hover": "#d8d0df",
        }
    key = normalize_theme(theme)
    if key not in _CUSTOM:
        return legacy
    entry = _CUSTOM[key]
    c, b = entry["classic"], entry["button"]
    legacy.update({
        "shadow_surface": c["selected"],
        "shadow_border": c["accent"],
        "engine_panel_divider": c["border"],
        "engine_panel_text": c["muted"],
        "input_border": c["border"],
        "input_border_focus": c["accent"],
        "heading": c["accent_text"],
        "combo_popup_bg": c["field"],
        "combo_field": c["field"],
        "combo_field_border": c["border"],
        "combo_hover": c["hover"],
        "combo_focus": c["accent_text"],
        "combo_border_hover": c["accent_hover"],
        "combo_accent": c["accent_text"],
        "combo_selection": c["selected"],
        "composer_bg": c["card"],
        "composer_border": c["border"],
        "settings_text": entry["text_color"],
        "help_bg": c["field"],
        "overlay_bg": c["background"],
        "table_header_bg": c["header"],
        "table_even_bg": c["field"],
        "table_odd_bg": c["card"],
        "table_muted": c["muted"],
        "missing_card_bg": c["background"],
        "missing_card_border": c["border"],
        "missing_card_text": c["text"],
        "missing_card_muted": c["muted"],
        "font_preview_bg": c["field"],
        "font_preview_text": entry["text_color"],
        "font_preview_border": c["border"],
        "work_surface": c["background"],
        "work_edge": c["border"],
        "work_divider": c["border"],
        "input_text": c["text"],
        "muted_text": c["muted"],
        "hotkey_caption": c["muted"],
        "hotkey_accent": c["accent_text"],
        "hotkey_divider": c["border"],
        "hotkey_hover": c["hover"],
        "hotkey_pressed": c["selected"],
        "hotkey_focus": c["accent_text"],
        "settings_disabled_text": c["muted"],
        "report_hover": c["hover"],
        "assistant_section": c["accent_text"],
        "assistant_note": c["muted"],
        "assistant_preview_bg": c["background"],
        "assistant_preview_border": c["border"],
        "spin_bg": c["field"],
        "spin_border": c["border"],
        "game_heading": c["accent_text"],
        "dialog_window": c["background"],
        "dialog_base": c["field"],
        "dialog_text": c["text"],
        "popup_border": b["border"],
        "tooltip_bg": c["hover"] if dark else c["field"],
        "tooltip_text": c["text"],
        "tooltip_border": c["border"],
        "feedback_button": b["surface"],
        "feedback_button_hover": b["hover"],
        "error_bg": c["background"],
        "error_text": c["text"],
        "error_button": b["surface"],
        "error_button_hover": b["hover"],
    })
    return legacy


def active_chrome_tokens(theme=None):
    return chrome_tokens(active_theme() if theme is None else theme)
