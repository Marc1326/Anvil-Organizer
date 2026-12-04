"""Game-Panel: Cover, Programme-Menue, Verknuepfung und Darstellung."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QHeaderView, QMessageBox, QSizePolicy
from PySide6.QtGui import QPixmap, QIcon, QColor, QPainter, QFont
from PySide6.QtCore import Qt, QSize, QSettings

from anvil.widgets.proton_tools_dialog import load_proton_tools, ProtonToolsDialog
from anvil.core.tool_paths import resolve_tool_entry
from anvil.core.desktop_shortcut import create_game_shortcut
from anvil.core.translator import tr
from anvil.styles.dark_theme import theme_color
from anvil.styles.header_arrow_style import apply_header_arrow_style
from anvil.widgets._game_panel.helpers import (
    _cover_size,
    _game_btn_style,
    PANEL_MIN_WIDTH,
)


class _ExecutablesMixin:
        # Downloads are populated via set_downloads_path() from MainWindow

    # ── Internal helpers ──────────────────────────────────────────────

    def _update_game_button_icon(self, game_name: str) -> None:
        """Set the game button to the cached banner or a placeholder."""
        self._last_game_name = game_name
        size = _cover_size()

        # 1. Eigenes Instanz-Bild hat Vorrang
        if self._instance_cover_image and self._instance_dir:
            cover_path = self._instance_dir / self._instance_cover_image
            if cover_path.is_file():
                loaded = QPixmap(str(cover_path))
                if not loaded.isNull():
                    scaled = loaded.scaled(
                        size,
                        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    x = max(0, (scaled.width() - size.width()) // 2)
                    y = max(0, (scaled.height() - size.height()) // 2)
                    scaled = scaled.copy(x, y, size.width(), size.height())
                    self._game_btn.setIcon(QIcon(scaled))
                    self._game_btn.setIconSize(size)
                    return

        # 2. Spiel-Banner aus Icon-Manager — Cover-Farbe verdrängt das
        #    echte Artwork NICHT, sie gilt nur als Fallback (Chips nutzen
        #    die Farbe weiterhin)
        banner = None
        if self._icon_manager and self._current_short_name:
            banner = self._icon_manager.get_game_banner(self._current_short_name)
            if banner is None:
                banner = self._icon_manager.get_game_icon(self._current_short_name)

        if banner is not None:
            if size.width() != size.height():
                # Hochkant-Cover: füllend skalieren und mittig beschneiden,
                # damit quadratische Bilder nicht verzerrt werden
                scaled = banner.scaled(
                    size,
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
                x = max(0, (scaled.width() - size.width()) // 2)
                y = max(0, (scaled.height() - size.height()) // 2)
                scaled = scaled.copy(x, y, size.width(), size.height())
            else:
                scaled = banner.scaled(
                    size,
                    Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            self._game_btn.setIcon(QIcon(scaled))
            self._game_btn.setIconSize(size)
        elif self._instance_cover_color:
            # 3. Cover-Farbe mit Initialen (nur wenn kein Artwork existiert)
            pix = QPixmap(size)
            pix.fill(QColor(self._instance_cover_color))
            if game_name:
                p = QPainter(pix)
                p.setPen(QColor("#FFFFFF"))
                f = QFont()
                f.setPixelSize(28)
                f.setBold(True)
                p.setFont(f)
                p.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter,
                           game_name[:2].upper())
                p.end()
            self._game_btn.setIcon(QIcon(pix))
            self._game_btn.setIconSize(size)
        else:
            # 4. Platzhalter: graue Fläche mit Spielname
            pix = QPixmap(size)
            pix.fill(QColor(theme_color("panel2", "#242424")))
            if game_name:
                p = QPainter(pix)
                p.setPen(QColor(theme_color("txt3", "#808080")))
                f = QFont()
                f.setPixelSize(14)
                p.setFont(f)
                p.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, game_name)
                p.end()
            self._game_btn.setIcon(QIcon(pix))
            self._game_btn.setIconSize(size)

    def _rebuild_executables_menu(self, game_plugin) -> None:
        """Rebuild the executable menu in the game button."""
        self._exe_menu.clear()
        self._executables.clear()
        self._selected_exe_index = 0

        # 1. <Bearbeiten...> — öffnet den Editor für eigene Programme (pro Instanz)
        edit_action = self._exe_menu.addAction(tr("game_panel.edit_executables"))
        edit_action.setEnabled(self._instance_path is not None)
        edit_action.triggered.connect(lambda checked=False: self._on_edit_executables())
        self._exe_menu.addSeparator()

        # Cover Art (game_wide.jpg) für Spiel-Einträge, Red Bird (game.png) für REDmod/REDprelauncher
        cover_icon = self._get_small_game_icon()
        redmod_icon = self._get_small_redmod_icon()

        if game_plugin is not None:
            game_name = game_plugin.GameName if hasattr(game_plugin, "GameName") else ""

            for exe in game_plugin.executables():
                name = exe.get("name", "")
                binary = exe.get("binary", "")
                if not name:
                    continue
                idx = len(self._executables)
                # REDprelauncher / REDmod → Red Bird (game.png), Spiel → Cover Art
                if "prelauncher" in binary.lower() or "redmod" in binary.lower():
                    icon = redmod_icon
                else:
                    icon = cover_icon
                action = self._exe_menu.addAction(icon, name)
                action.triggered.connect(lambda checked, i=idx: self._on_exe_selected(i))
                self._executables.append({"name": name, "binary": binary})

            # Eigene Programme (pro Instanz, aus proton_tools.json)
            custom_tools = (
                load_proton_tools(self._instance_path) if self._instance_path else []
            )
            if custom_tools:
                self._exe_menu.addSeparator()
                title = self._exe_menu.addAction(tr("game_panel.custom_executables"))
                title.setEnabled(False)
                tool_icon = self.style().standardIcon(
                    self.style().StandardPixmap.SP_FileIcon
                )
                for tool in custom_tools:
                    name = tool.get("name") or "?"
                    idx = len(self._executables)
                    action = self._exe_menu.addAction(tool_icon, name)
                    action.triggered.connect(
                        lambda checked, i=idx: self._on_exe_selected(i)
                    )
                    self._executables.append({
                        "name": name,
                        "binary": "",
                        "custom": True,
                        "exe_path": tool.get("exe_path", ""),
                        "args": list(tool.get("args", [])),
                        "working_dir": tool.get("working_dir", ""),
                        "proton": tool.get("proton", True),
                    })

            # REDmod menu entries (active when NeedsRedmodDeploy is set)
            needs_redmod = getattr(game_plugin, "NeedsRedmodDeploy", False)
            if game_name and needs_redmod:
                self._exe_menu.addSeparator()

                # "skip REDmod deploy" — checkable toggle
                skip_action = self._exe_menu.addAction(
                    cover_icon,
                    tr("game_panel.skip_redmod", name=game_name),
                )
                skip_action.setCheckable(True)
                settings = QSettings("AnvilOrganizer", "Anvil")
                instance_key = str(self._instance_path) if self._instance_path else ""
                skip_action.setChecked(
                    settings.value(f"redmod_skip/{instance_key}", False, type=bool)
                )
                skip_action.toggled.connect(
                    lambda checked: self._on_skip_redmod_toggled(checked)
                )

                # "Manually deploy REDmod" — triggers deploy without game launch
                deploy_action = self._exe_menu.addAction(
                    tr("game_panel.deploy_redmod"),
                )
                deploy_action.triggered.connect(
                    lambda checked=False: self._on_manual_redmod_deploy()
                )

            # Explore Virtual Folder
            self._exe_menu.addSeparator()
            explore_action = self._exe_menu.addAction(
                self.style().standardIcon(self.style().StandardPixmap.SP_DirIcon),
                tr("game_panel.explore_virtual"),
            )
            explore_action.triggered.connect(self._on_explore_virtual_folder)

        # Select first executable by default
        if self._executables:
            self._selected_exe_index = 0
        self._update_start_tooltip()
        self._update_exe_hint()

    @staticmethod
    def _exe_identity(exe: dict):
        """Stable key to restore the selection after a menu rebuild.

        Bewusst ohne Index — so folgt die Auswahl einem Eintrag auch über ein
        Umsortieren hinweg. Zwei deckungsgleiche Einträge (gleicher Name + Pfad)
        sind nicht unterscheidbar; dann gewinnt das erste Vorkommen.
        """
        if exe.get("custom"):
            return ("custom", exe.get("exe_path", ""), exe.get("name", ""))
        return ("plugin", exe.get("binary", ""))

    def _on_exe_menu_about_to_show(self) -> None:
        """Rebuild the menu on open so custom programs stay current; keep selection."""
        prev = None
        if 0 <= self._selected_exe_index < len(self._executables):
            prev = self._exe_identity(self._executables[self._selected_exe_index])
        self._rebuild_executables_menu(self._current_plugin)
        if prev is not None:
            for i, exe in enumerate(self._executables):
                if self._exe_identity(exe) == prev:
                    self._selected_exe_index = i
                    break
        self._update_start_tooltip()
        self._update_exe_hint()

    def _tool_path_args(self) -> dict:
        """Alles, was zum Umrechnen eines Mod-Pfads auf das Spiel noetig ist."""
        plugin = self._current_plugin
        return {
            "instance_path": self._instance_path,
            "mods_path": self._mods_path,
            "game_path": self._current_game_path,
            "data_path": getattr(plugin, "GameDataPath", "") if plugin else "",
            "nest_under_mod_name": (
                getattr(plugin, "GameNestModsUnderName", False) if plugin else False
            ),
            "multi_folder_routes": (
                getattr(plugin, "GameMultiFolderRoutes", {}) if plugin else {}
            ),
        }

    def resolve_tool_path(self, exe_path: str, working_dir: str) -> tuple[str, str]:
        """Einen Werkzeug-Pfad aus ``.mods/`` auf den ausgerollten Ort umbiegen."""
        return resolve_tool_entry(exe_path, working_dir, **self._tool_path_args())

    def _on_edit_executables(self) -> None:
        """Open the editor for the instance's custom programs."""
        if not self._instance_path:
            return
        dlg = ProtonToolsDialog(self, **self._tool_path_args())
        dlg.exec()
        # Das Menü lädt die geänderte Liste beim nächsten Öffnen via aboutToShow.

    def _on_create_shortcut(self) -> None:
        """Erzeugt eine .desktop-Verknüpfung für das aktuelle Spiel (#24)."""
        if self._instance_path is None or self._current_plugin is None:
            QMessageBox.warning(self, tr("tooltip.link"), tr("shortcut.no_game"))
            return
        instance_name = self._instance_path.name
        display_name = self._game_label.text() or instance_name
        icon = self._save_shortcut_icon()
        path = create_game_shortcut(instance_name, display_name, icon)
        if path:
            QMessageBox.information(
                self, tr("tooltip.link"), tr("shortcut.created", path=str(path))
            )
        else:
            QMessageBox.warning(self, tr("tooltip.link"), tr("shortcut.failed"))

    def _save_shortcut_icon(self) -> str:
        """Speichert das Spiel-Icon als PNG für die Verknüpfung; sonst App-Icon."""
        if self._icon_manager and self._current_short_name:
            pix = self._icon_manager.get_game_icon(self._current_short_name)
            if pix is None:
                pix = self._icon_manager.get_game_banner(self._current_short_name)
            if pix is not None and not pix.isNull():
                icon_dir = Path.home() / ".local" / "share" / "icons" / "anvil"
                try:
                    icon_dir.mkdir(parents=True, exist_ok=True)
                    icon_path = icon_dir / f"{self._current_short_name}.png"
                    if pix.save(str(icon_path), "PNG"):
                        return str(icon_path)
                except OSError:
                    pass
        return "anvil-organizer"

    def start_selected(self) -> None:
        """Startet das aktuell gewählte Executable (z. B. von einer Verknüpfung aus)."""
        self._on_start_clicked()

    def _get_small_game_icon(self) -> QIcon:
        """Return small (24x24) game banner icon (cover art), or placeholder."""
        if self._icon_manager and self._current_short_name:
            pix = self._icon_manager.get_game_banner(self._current_short_name)
            if pix is None:
                pix = self._icon_manager.get_game_icon(self._current_short_name)
            if pix is not None:
                return QIcon(pix.scaled(
                    QSize(24, 24),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                ))
        return self._placeholder_icon()

    def _get_small_redmod_icon(self) -> QIcon:
        """Return small (24x24) REDmod icon (red bird), or placeholder."""
        if self._icon_manager and self._current_short_name:
            pix = self._icon_manager.get_executable_icon(
                self._current_short_name, "redMod.exe"
            )
            if pix is not None:
                return QIcon(pix.scaled(
                    QSize(24, 24),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                ))
        return self._placeholder_icon()

    @staticmethod
    def _placeholder_icon() -> QIcon:
        """Small grey placeholder icon."""
        pix = QPixmap(24, 24)
        pix.fill(QColor(theme_color("panel2", "#3D3D3D")))
        return QIcon(pix)

    def _apply_panel_width(self) -> None:
        """Per Splitter breiter ziehbar, aber nie schmaler als
        PANEL_MIN_WIDTH — sonst werden die deutschen Button-Texte (Neu laden /
        Dateimanager öffnen) abgeschnitten."""
        self.setMinimumWidth(PANEL_MIN_WIDTH)
        self.setMaximumWidth(16777215)  # QWIDGETSIZE_MAX

    def _apply_start_btn_mode(self) -> None:
        """Voll breiter „Starten"-Button mit Text + ▾-Exe-Button."""
        ziel = getattr(self, "_start_target", "")
        if ziel:
            from anvil.widgets.coupling_menu import elide
            self._start_btn.setText(
                tr("game_panel.start_coupled", name=elide(ziel, self._start_btn)))
        else:
            self._start_btn.setText(tr("game_panel.start"))
        self._start_btn.setMinimumWidth(0)
        self._start_btn.setSizePolicy(QSizePolicy.Policy.Expanding,
                                      QSizePolicy.Policy.Fixed)
        self._top_layout.setAlignment(self._start_row, Qt.Alignment())
        self._exe_btn.setVisible(True)
        # Das Cover ist reines Bild — Exe-Menü nur am ▾-Button
        self._game_btn.setMenu(None)

    def _update_exe_hint(self) -> None:
        """Gewählte Exe unter dem Start-Button anzeigen."""
        name = ""
        if 0 <= self._selected_exe_index < len(self._executables):
            name = self._executables[self._selected_exe_index].get("name", "")
        self._exe_hint.setText(name)
        self._exe_hint.setVisible(bool(name))

    def set_start_target(self, name: str) -> None:
        """Default gekoppelt: der Knopf sagt, welches Profil wirklich startet."""
        if name == self._start_target:
            return
        self._start_target = name
        self._apply_start_btn_mode()
        self._update_start_tooltip()

    def _update_start_tooltip(self) -> None:
        """Gewähltes Programm -- und in gekoppeltem Default das Profil dazu."""
        teile = []
        if 0 <= self._selected_exe_index < len(self._executables):
            teile.append(tr("game_panel.start_with_name",
                            name=self._executables[self._selected_exe_index]["name"]))
        ziel = getattr(self, "_start_target", "")
        if ziel:
            teile.append(tr("profile.coupled_tooltip", name=ziel))
        self._start_btn.setToolTip("\n".join(teile) or tr("game_panel.start"))

    def start_text(self) -> str:
        return self._start_btn.text()

    def apply_theme_metrics(self) -> None:
        """Cover-Button-Optik an das aktive Theme anpassen (Live-Wechsel)."""
        self._game_btn.setStyleSheet(_game_btn_style())
        cover = _cover_size()
        self._game_btn.setFixedSize(cover)
        self._game_btn.setIconSize(cover)
        self._apply_start_btn_mode()
        self._apply_panel_width()
        self._update_game_button_icon(self._last_game_name)
        self._update_exe_hint()
        self._apply_tab_view_modes()

    def _apply_tab_view_modes(self) -> None:
        """Downloads/Spielstände zweispaltig wie im Handoff — Name
        gestreckt, Wert-Spalte fix, Meta-Spalten versteckt (Infos im Tooltip)."""
        apply_header_arrow_style(self._sort_headers())
        dl_header = self._dl_table.horizontalHeader()
        saves_header = self._saves_tree.header()
        # Das Theme verwaltet die Spalten — Breiten weder speichern noch restoren
        self._ph_downloads.enabled = False
        self._ph_saves.enabled = False
        dl_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        dl_header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self._dl_table.setColumnWidth(2, 115)
        self._dl_table.setColumnHidden(1, True)
        self._dl_table.setColumnHidden(3, True)
        self._dl_table.verticalHeader().setDefaultSectionSize(32)
        saves_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        saves_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self._saves_tree.setColumnWidth(1, 118)
        self._saves_tree.setColumnHidden(2, True)
        self._fit_sort_titles()
