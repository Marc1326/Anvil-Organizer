"""Werkzeugleiste — Knöpfe links.

Gewohnter Aufbau (classic): dazu Profile und Einstellungen, rechts
„Mod installieren" und der Mod-Zähler.
Aufbau mit Kästen: ☰, Instanz-Auswahl, Hell/Dunkel, Glocke und ? setzt das
Hauptfenster dazu, der Mod-Zähler steht im Kopf der Mod-Liste.
"""

import os

from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QToolBar, QToolButton, QWidget, QSizePolicy, QMenu
from PySide6.QtCore import QSize, Qt

from anvil.widgets.instance_manager_dialog import InstanceManagerDialog
from anvil.core.translator import tr
from anvil.core.resource_path import get_anvil_base

_ICONS_DIR = get_anvil_base() / "styles" / "icons"
_BAR_ICON = QSize(26, 18)


def _icon(name: str) -> QIcon:
    # Die monochromen Icons werden auf die Theme-Textfarbe gefärbt —
    # sonst sind sie im Hell-Modus unsichtbar (Icon-Ansicht).
    from anvil.styles.dark_theme import themed_icon
    return themed_icon(_ICONS_DIR / name)


def bar_icon(name: str) -> QIcon:
    """Symbol der oberen Leiste (Aufbau mit Kästen) in der Farbe von ☰."""
    from anvil.styles.dark_theme import theme_color, themed_icon
    pix = themed_icon(_ICONS_DIR / name, theme_color("r_menu", "")
                      or theme_color("accent", "")).pixmap(96, 96)
    if pix.isNull():
        return QIcon()
    # Rand links und rechts, sonst klebt das Symbol an der Schrift
    out = QPixmap(pix.width() * _BAR_ICON.width() // _BAR_ICON.height(), pix.height())
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.drawPixmap((out.width() - pix.width()) // 2, 0, pix)
    p.end()
    return QIcon(out)


def set_bar_icon(btn: QToolButton, name: str) -> None:
    btn.setProperty("barIcon", name)
    btn.setIcon(bar_icon(name))


def refresh_bar_icons(bar: QToolBar) -> None:
    """Nach einem Designwechsel: Symbole in der neuen Farbe."""
    for btn in bar.findChildren(QToolButton):
        if name := btn.property("barIcon"):
            btn.setIcon(bar_icon(name))


def create_toolbar(parent=None, classic: bool = True):
    bar = QToolBar(parent)
    bar.setObjectName("mainToolBar")
    bar.setMovable(False)
    # Icon size (classic) and button style are set by MainWindow._restore_view_settings()
    if not classic:
        bar.setIconSize(_BAR_ICON)

    def _set_icon(btn: QToolButton, classic_name: str, box_name: str = "") -> None:
        if classic:
            btn.setIcon(_icon(classic_name))
        else:
            set_bar_icon(btn, box_name or classic_name)

    def _add_btn(icon_name: str, tooltip: str, box_icon: str = "") -> QToolButton:
        btn = QToolButton(bar)
        _set_icon(btn, icon_name, box_icon)
        btn.setToolTip(tooltip)
        btn.setText(tooltip)
        bar.addWidget(btn)
        return btn

    def _open_instance_manager():
        win = bar.window()
        dlg = InstanceManagerDialog(
            win,
            getattr(win, "instance_manager", None),
            getattr(win, "plugin_loader", None),
            getattr(win, "icon_manager", None),
        )
        dlg.exec()
        if dlg.switched_to and hasattr(win, "switch_instance"):
            win.switch_instance(dlg.switched_to)

    def _call_win(method_name):
        win = bar.window()
        if win and hasattr(win, method_name):
            getattr(win, method_name)()

    # Links: Buttons in Vorlage-Reihenfolge
    instances_btn = _add_btn(
        "instances.svg", tr("toolbar.instances"), "bar/instances.svg")
    instances_btn.clicked.connect(_open_instance_manager)

    # Vorlage: Instanzen · Ordner · Profile · Plugins ·
    #          Aktualisieren · Sicherung · Einstellungen
    # (Aufbau mit Kästen: Profile, Einstellungen und Mod installieren
    # sitzen im Fenster)
    folder_btn = _add_btn(
        "archives.svg", tr("toolbar.folders") + " ▾", "bar/folder.svg")
    folder_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    folder_menu = QMenu(bar)
    folder_menu.addAction(tr("toolbar.open_game_folder"), lambda: _call_win("_open_game_folder"))
    folder_menu.addAction(tr("toolbar.open_mygames_folder"), lambda: _call_win("_open_mygames_folder"))
    folder_menu.addAction(tr("toolbar.open_saves_folder"), lambda: _call_win("_open_saves_folder"))
    folder_menu.addAction(tr("toolbar.open_ini_folder"), lambda: _call_win("_open_ini_folder"))
    folder_menu.addAction(tr("toolbar.open_instance_folder"), lambda: _call_win("_open_instance_folder"))
    folder_menu.addAction(tr("toolbar.open_mods_folder"), lambda: _call_win("_open_mods_folder"))
    folder_menu.addAction(tr("toolbar.open_profile_folder"), lambda: _call_win("_open_profile_folder"))
    folder_menu.addAction(tr("toolbar.open_downloads_folder"), lambda: _call_win("_open_downloads_folder"))
    folder_menu.addSeparator()
    folder_menu.addAction(tr("toolbar.open_ao_install_folder"), lambda: _call_win("_open_ao_install_folder"))
    folder_menu.addAction(tr("toolbar.open_ao_plugins_folder"), lambda: _call_win("_open_ao_plugins_folder"))
    folder_menu.addAction(tr("toolbar.open_ao_logs_folder"), lambda: _call_win("_open_ao_logs_folder"))
    folder_btn.setMenu(folder_menu)

    if classic:
        profiles_btn = _add_btn("profiles.svg", tr("toolbar.profiles"))
        def _profiles_hint():
            win = bar.window()
            if win is not None:
                from anvil.widgets.toast import Toast
                Toast(win, tr("toast.profiles_hint"))
        profiles_btn.clicked.connect(_profiles_hint)

    plugin_btn = _add_btn(
        "plugin.svg", tr("toolbar.plugins") + " ▾", "bar/plugin.svg")
    plugin_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    plugin_menu = QMenu(bar)
    plugin_menu.addAction(tr("menu.create_plugin"), lambda: _call_win("_on_create_plugin"))
    plugin_menu.addAction(tr("menu.edit_plugin"), lambda: _call_win("_on_edit_plugin"))
    plugin_btn.setMenu(plugin_menu)

    refresh_btn = _add_btn(
        "refresh.svg", tr("toolbar.refresh"), "bar/refresh.svg")
    def _on_refresh():
        win = bar.window()
        if win and hasattr(win, "_on_menu_refresh"):
            win._on_menu_refresh()

    refresh_btn.clicked.connect(_on_refresh)

    # Vorlage: Sicherung ▾ (Erstellen / Wiederherstellen)
    backup_btn = _add_btn(
        "backup.svg", tr("toolbar.backup_menu") + " ▾", "bar/backup.svg")
    backup_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    backup_menu = QMenu(bar)
    backup_menu.addAction(
        tr("tooltip.create_backup"), lambda: _call_win("_create_backup"))
    backup_menu.addAction(
        tr("tooltip.restore_backup"), lambda: _call_win("_restore_backup"))
    backup_menu.addSeparator()
    backup_menu.addAction(
        tr("storage.action"), lambda: _call_win("_on_storage_migration"))
    backup_btn.setMenu(backup_menu)

    if classic:
        settings_btn = _add_btn(
            "settings.svg", tr("menu.settings").rstrip(".\u2026"))

        def _on_settings():
            win = bar.window()
            if win and hasattr(win, "_on_menu_settings"):
                win._on_menu_settings()

        settings_btn.clicked.connect(_on_settings)

    # Proton Tools — externes Tool im Proton-Prefix starten (nur Steam)
    proton_btn = QToolButton(bar)
    _set_icon(proton_btn, "proton.svg")
    proton_btn.setToolTip("Proton Tools")
    proton_btn.setText("Proton Tools")
    proton_action = bar.addWidget(proton_btn)
    proton_action.setVisible(False)

    def _on_proton_clicked(checked=False):
        win = bar.window()
        if win and hasattr(win, "_rebuild_proton_menu"):
            menu = QMenu(proton_btn)
            win._rebuild_proton_menu(menu)
            menu.exec(proton_btn.mapToGlobal(proton_btn.rect().bottomLeft()))

    proton_btn.clicked.connect(_on_proton_clicked)

    bar.proton_btn = proton_btn
    bar.proton_action = proton_action

    deploy_sep = bar.addSeparator()
    deploy_sep.setVisible(False)

    # Deploy-Button (BG3-spezifisch, standardmäßig unsichtbar)
    deploy_btn = QToolButton(bar)
    _set_icon(deploy_btn, "check.svg")
    deploy_btn.setToolTip(tr("toolbar.deploy"))
    deploy_btn.setText(tr("toolbar.deploy"))
    deploy_action = bar.addWidget(deploy_btn)
    deploy_action.setVisible(False)

    def _on_deploy():
        win = bar.window()
        if win and hasattr(win, "_on_bg3_deploy"):
            win._on_bg3_deploy()

    deploy_btn.clicked.connect(_on_deploy)
    bar.deploy_btn = deploy_btn      # For styling
    bar.deploy_action = deploy_action  # For visibility
    bar.deploy_sep = deploy_sep        # Separator tied to deploy

    # Script Merger Button (Witcher 3-spezifisch, standardmäßig unsichtbar)
    merger_sep = bar.addSeparator()
    merger_sep.setVisible(False)

    merger_btn = QToolButton(bar)
    _set_icon(merger_btn, "tools.svg")
    merger_btn.setToolTip(tr("toolbar.script_merger"))
    merger_btn.setText(tr("toolbar.script_merger"))
    merger_action = bar.addWidget(merger_btn)
    merger_action.setVisible(False)

    def _on_script_merger():
        win = bar.window()
        if win and hasattr(win, "_on_script_merger_clicked"):
            win._on_script_merger_clicked()

    merger_btn.clicked.connect(_on_script_merger)
    bar.merger_btn = merger_btn
    bar.merger_action = merger_action
    bar.merger_sep = merger_sep

    # Nativer Plugin-Sortierbutton (standardmäßig unsichtbar)
    plugin_sort_sep = bar.addSeparator()
    plugin_sort_sep.setVisible(False)

    plugin_sort_btn = QToolButton(bar)
    _set_icon(plugin_sort_btn, "sort.svg")
    plugin_sort_btn.setToolTip(tr("toolbar.plugin_sort"))
    plugin_sort_btn.setText(tr("toolbar.plugin_sort"))
    plugin_sort_action = bar.addWidget(plugin_sort_btn)
    plugin_sort_action.setVisible(False)

    def _on_plugin_sort():
        win = bar.window()
        if win and hasattr(win, "_on_plugin_sort_clicked"):
            win._on_plugin_sort_clicked()

    plugin_sort_btn.clicked.connect(_on_plugin_sort)
    bar.plugin_sort_btn = plugin_sort_btn
    bar.plugin_sort_action = plugin_sort_action
    bar.plugin_sort_sep = plugin_sort_sep

    # Spacer: rechte Icons bündig rechts
    spacer = QWidget()
    spacer.setObjectName("toolbarSpacer")
    spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    bar.addWidget(spacer)

    # Gestartet als Experiment (z. B. Sandbox): gut sichtbares Schild in der Mitte
    if os.environ.get("ANVIL_EXPERIMENT"):
        from PySide6.QtGui import QFont
        from PySide6.QtWidgets import QLabel
        mark = QLabel(tr("label.experiment"), bar)
        mark.setObjectName("experimentMark")
        font = QFont(mark.font())
        font.setBold(True)
        font.setPointSizeF(font.pointSizeF() * 1.4)
        mark.setFont(font)
        bar.addWidget(mark)
        spacer2 = QWidget()
        spacer2.setObjectName("toolbarSpacer")
        spacer2.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        bar.addWidget(spacer2)

    if classic:
        # „＋ Mod installieren" — prominenter Akzent-Button (immer Text)
        install_btn = QToolButton(bar)
        install_btn.setObjectName("installModBtn")
        install_btn.setText("＋ " + tr("menu.install_mod").rstrip("."))
        install_btn.setToolTip(tr("menu.install_mod"))
        install_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        install_btn.clicked.connect(lambda checked=False: _call_win("_on_install_mod"))
        bar.addWidget(install_btn)
        bar.install_btn = install_btn

        # Vorlage: Mod-Zähler rechts außen ("Aktiv:  x / y")
        from PySide6.QtWidgets import QLabel
        prefix = QLabel(tr("label.active"))
        prefix.setObjectName("toolbarActiveLabel")
        bar.addWidget(prefix)
        value = QLabel("0")
        value.setObjectName("toolbarActiveValue")
        bar.addWidget(value)
        bar.active_label = value

    return bar
