"""Masse und Stylesheets der Profil-Leiste."""

from anvil.core.resource_path import get_anvil_base
from anvil.styles.dark_theme import theme_color, theme_corners


ICON_DIR = str(get_anvil_base() / "styles" / "icons" / "files")

# Mindestbreite der Inline-Eingabefelder. 140 schnitt den längsten
# Platzhalter (es) ab.
INLINE_INPUT_WIDTH = 200


# Styles als Funktionen, damit sie die aktuelle Palette lesen.
def _button_style() -> str:
    return theme_corners(f"""
    QToolButton {{
        background: {theme_color('panel2', '#2a2a2a')};
        border: 1px solid {theme_color('line', '#3D3D3D')};
        border-radius: 7px;
        color: {theme_color('txt2', '#D3D3D3')};
        font-size: 16px;
        font-weight: bold;
        padding: 2px 6px;
    }}
    QToolButton:hover {{
        border-color: {theme_color('accent', '#33b3a8')};
        color: {theme_color('txt', '#D3D3D3')};
    }}
    QToolButton::menu-indicator {{
        subcontrol-position: right center;
        width: 12px;
    }}
""")


def _tab_style_normal() -> str:
    return theme_corners(f"""
    QPushButton#profileTab {{
        background: transparent;
        color: {theme_color('txt2', '#888888')};
        border: none;
        border-radius: 6px;
        padding: 6px 16px;
        font-size: 13px;
        font-weight: normal;
    }}
    QPushButton#profileTab:hover {{
        background: {theme_color('hov', 'rgba(255, 255, 255, 0.05)')};
        color: {theme_color('txt', '#D3D3D3')};
    }}
""")


def _tab_style_selected() -> str:
    return theme_corners(f"""
    QPushButton#profileTab {{
        background: {theme_color('accent', '#006868')};
        color: {theme_color('accent_text', '#FFFFFF')};
        border: none;
        border-radius: 6px;
        padding: 6px 16px;
        font-size: 13px;
        font-weight: 600;
    }}
""")


def _tab_style_default_selected() -> str:
    return theme_corners(f"""
    QPushButton#profileTab {{
        background: {theme_color('accent_pressed', '#004d4d')};
        color: {theme_color('accent_text', '#FFFFFF')};
        border: none;
        border-radius: 6px;
        padding: 6px 16px;
        font-size: 13px;
        font-weight: 600;
    }}
""")


def _add_button_style() -> str:
    return theme_corners(f"""
    #profileAddButton {{
        background: transparent;
        color: {theme_color('txt3', '#888888')};
        border: none;
        border-radius: 6px;
        font-size: 17px;
        font-weight: 700;
    }}
    #profileAddButton:hover {{
        background: {theme_color('hov', 'rgba(255,255,255,0.05)')};
        color: {theme_color('txt', '#E8E8E8')};
    }}
""")


def _tab_container_style() -> str:
    return theme_corners(
        f"QFrame {{ background: {theme_color('panel2', '#141414')}; "
        f"border-radius: 8px; }}")


def _inline_input_style() -> str:
    return theme_corners(f"""
            QLineEdit#profileInlineInput {{
                background: {theme_color('panel2', '#141414')};
                border: 1px solid {theme_color('accent', '#006868')};
                border-radius: 6px;
                color: {theme_color('txt', '#D3D3D3')};
                padding: 6px 12px;
                font-size: 13px;
            }}
        """)
