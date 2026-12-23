"""Hauptfenster: Speicherorte suchen und umziehen."""

from __future__ import annotations

from pathlib import Path

import shutil
import threading
import time

from PySide6.QtWidgets import QMessageBox, QFileDialog, QInputDialog
from PySide6.QtCore import QThread, QTimer
from anvil.core.ui_helpers import _center_on_parent
from anvil.widgets.toast import Toast
from anvil.core.base_dir import anvil_base_paths
from anvil.core.instance_paths import (
    resolve_instance_paths,
    unavailable_configured_storage,
)
from anvil.core.modindex import ModIndex
from anvil.core import child_instance as CI
from anvil.core.translator import tr


COMPONENT_KEYS = {
    "mods": "path_mods_directory",
    "downloads": "path_downloads_directory",
    "profiles": "path_profiles_directory",
    "overwrite": "path_overwrite_directory",
    "backups": "path_backups_directory",
    "cache": "path_cache_directory",
    "frameworks": "path_frameworks_directory",
}


class _StorageMixin:
    def _on_locate_storage(self) -> None:
        name = self.instance_manager.current_instance()
        if not name:
            QMessageBox.warning(self, tr("storage.title"), tr("storage.error_no_instances"))
            return
        data = self.instance_manager.load_instance(name)
        instance = self.instance_manager.instances_path() / name
        paths = resolve_instance_paths(instance, data)
        unavailable = unavailable_configured_storage(paths, data)
        if not unavailable:
            QMessageBox.information(
                self,
                tr("storage.title"),
                tr("storage.locate_none_missing"),
            )
            return
        if CI.is_child(data):
            # Mod-, Download- und Framework-Ordner sucht man in der Haupt-Instanz
            unavailable = [st for st in unavailable if st.component not in CI.SHARED_COMPONENTS]
            if not unavailable:
                QMessageBox.information(self, tr("storage.title"), tr("child_instance.path_from_main"))
                return
        components = [status.component for status in unavailable]
        labels = [tr(f"storage.component_{component}") for component in components]
        label, accepted = QInputDialog.getItem(
            self,
            tr("storage.locate"),
            tr("storage.locate_choose_component"),
            labels,
            0,
            False,
        )
        if not accepted:
            return
        component = components[labels.index(label)]
        candidate = QFileDialog.getExistingDirectory(
            self,
            tr("storage.locate"),
            str(instance),
        )
        if not candidate:
            return
        from anvil.core.storage_markers import verify_location_marker

        try:
            instance_id = self.instance_manager.ensure_instance_id(name)
            verify_location_marker(Path(candidate), instance_id, component)
            key = COMPONENT_KEYS[component]
            old_values = self.instance_manager.update_instance_paths_atomic(
                name,
                {key: candidate},
            )
            if not self.switch_instance(name):
                self.instance_manager.update_instance_paths_atomic(name, old_values)
                self.switch_instance(name)
                raise RuntimeError(tr("storage.error_load_instance", name=name))
        except Exception as exc:
            QMessageBox.warning(self, tr("storage.title"), str(exc))
            return
        Toast(self, tr("storage.locate_success", path=candidate))

    def _on_storage_migration(self) -> None:
        thread = getattr(self, "_storage_thread", None)
        if thread is not None and thread.isRunning():
            Toast(self, tr("storage.already_running"))
            return
        from anvil.dialogs.storage_migration_dialog import StorageMigrationDialog

        dialog = StorageMigrationDialog(
            self,
            manager=self.instance_manager,
            current_instance=self.instance_manager.current_instance(),
        )
        self._storage_dialog = dialog
        dialog.migration_requested.connect(self._begin_storage_migration)
        dialog.cancel_requested.connect(self._cancel_storage_migration)
        _center_on_parent(dialog)
        dialog.exec()
        if getattr(self, "_storage_dialog", None) is dialog:
            self._storage_dialog = None

    def _schedule_base_directory_migration(self, request) -> None:
        if self._game_running or self._game_panel.is_game_running():
            self._storage_fail(tr("storage.error_game_running"))
            return
        source = anvil_base_paths().base
        target = request.target_base / source.name
        if target.exists():
            self._storage_fail(tr("base_dir.error_target_exists", path=str(target)))
            return
        answer = QMessageBox.question(
            self,
            tr("base_dir.migration_title"),
            tr(
                "base_dir.migration_confirm",
                source=str(source),
                target=str(target),
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            dialog = getattr(self, "_storage_dialog", None)
            if dialog is not None:
                dialog._running = False
                dialog._show_page(dialog.PAGE_REVIEW)
            return

        for data in self.instance_manager.list_instances():
            name = str(data["name"])
            if CI.is_child(data):
                continue    # teilt die Ordner der Haupt-Instanz, die kommt selbst dran
            if not self.switch_instance(name):
                self._storage_fail(tr("storage.error_load_instance", name=name))
                return
            if self._game_panel.is_game_running():
                self._storage_fail(tr("storage.error_game_running"))
                return
            purge_result = self._game_panel.silent_purge()
            if purge_result is not None and not getattr(purge_result, "success", False):
                errors = getattr(purge_result, "errors", [])
                self._storage_fail("\n".join(str(error) for error in errors))
                return

        from anvil.core.base_migration import schedule_base_migration
        from anvil.core.storage_migration import VerificationLevel

        try:
            schedule_base_migration(
                source=source,
                target=target,
                verification=(
                    VerificationLevel.FULL
                    if request.verification == "full"
                    else VerificationLevel.FAST
                ),
            )
        except Exception as exc:
            self._storage_fail(str(exc))
            return
        dialog = getattr(self, "_storage_dialog", None)
        if dialog is not None:
            dialog.accept()
        QTimer.singleShot(0, self._restart_app)

    def _begin_storage_migration(self, request) -> None:
        if request.base_directory:
            self._schedule_base_directory_migration(request)
            return
        if self._game_running or self._game_panel.is_game_running():
            self._storage_fail(tr("storage.error_game_running"))
            return
        for name in request.instances:
            data = self.instance_manager.load_instance(name)
            if not data:
                self._storage_fail(tr("storage.error_instance_missing", name=name))
                return
            if data.get("game_short_name") == "baldursgate3":
                self._storage_fail(tr("storage.error_bg3_excluded", name=name))
                return

        self._storage_request = request
        self._storage_queue = list(request.instances)
        self._storage_original_instance = self.instance_manager.current_instance()
        self._storage_cancel_event = threading.Event()
        self._storage_started_at = time.monotonic()
        self._storage_completed_instances = 0
        self._storage_failed = False
        self._start_next_storage_instance()

    def _start_next_storage_instance(self) -> None:
        if self._storage_failed:
            return
        if not self._storage_queue:
            original = self._storage_original_instance
            if original and self.instance_manager.current_instance() != original:
                self.switch_instance(original)
            dialog = getattr(self, "_storage_dialog", None)
            if dialog is not None:
                dialog.show_result(
                    success=True,
                    message=tr(
                        "storage.complete_message",
                        count=self._storage_completed_instances,
                    ),
                )
            return

        from anvil.core.storage_migration import (
            InstanceStorageMigration,
            VerificationLevel,
        )
        from anvil.dialogs.storage_migration_dialog import StorageMigrationWorker

        name = self._storage_queue.pop(0)
        # Neben-Instanz: Mod-, Download- und Framework-Ordner gehören der Haupt-Instanz
        geteilt = (CI.SHARED_COMPONENTS
                   if CI.is_child(self.instance_manager.load_instance(name)) else ())
        if not set(self._storage_request.components) - set(geteilt):
            self._log_panel.add_log("info", tr("child_instance.storage_skipped", name=name))
            QTimer.singleShot(0, self._start_next_storage_instance)
            return
        self._storage_active_instance = name
        if not self.switch_instance(name):
            self._storage_fail(tr("storage.error_load_instance", name=name))
            return
        if self._game_panel.is_game_running():
            self._storage_fail(tr("storage.error_game_running"))
            return
        purge_result = self._game_panel.silent_purge()
        if purge_result is not None and not getattr(purge_result, "success", False):
            errors = getattr(purge_result, "errors", [])
            self._storage_fail("\n".join(str(error) for error in errors))
            return

        folder_names = {
            "mods": "Mods",
            "downloads": "Downloads",
            "profiles": "Profiles",
            "overwrite": "Overwrite",
            "backups": "Backups",
            "cache": "Cache",
            "frameworks": "Frameworks",
        }
        base = self._storage_request.target_base / name
        components = {
            component: base / folder_names[component]
            for component in self._storage_request.components
            if component not in geteilt
        }
        journal_directory = (
            self.instance_manager.instances_path().parent
            / ".migration-journals"
            / "active"
            / name
        )
        instance_path = self.instance_manager.instances_path() / name

        def reindex(mods_path: Path) -> None:
            index = ModIndex(instance_path, mods_path=mods_path)
            index.rebuild()

        migration = InstanceStorageMigration(
            manager=self.instance_manager,
            instance_name=name,
            components=components,
            journal_directory=journal_directory,
            reindex=reindex,
            verification=(
                VerificationLevel.FULL
                if self._storage_request.verification == "full"
                else VerificationLevel.FAST
            ),
            cancel_requested=self._storage_cancel_event.is_set,
            defer_completion=True,
        )
        thread = QThread(self)
        worker = StorageMigrationWorker(migration)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_storage_progress)
        worker.finished.connect(self._on_storage_worker_finished)
        worker.failed.connect(self._on_storage_worker_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(self._on_storage_thread_finished)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        self._storage_thread = thread
        self._storage_worker = worker
        self._storage_pending_next = False
        thread.start()

    def _on_storage_progress(self, component: str, progress) -> None:
        dialog = getattr(self, "_storage_dialog", None)
        if dialog is None:
            return
        current = progress.bytes_copied + progress.current_file_bytes
        total = max(1, progress.total_bytes)
        fraction = min(1.0, current / total)
        elapsed = max(0.001, time.monotonic() - self._storage_started_at)
        speed = current / elapsed
        remaining = max(0, total - current)
        eta = remaining / speed if speed > 0 else 0
        current_file = str(progress.current_path) if progress.current_path else "—"
        dialog.update_progress(
            fraction=fraction,
            component=tr(f"storage.component_{component}"),
            current_file=current_file,
            counts=tr(
                "storage.progress_counts",
                files=progress.files_copied,
                bytes=current,
                total=progress.total_bytes,
            ),
            timing=tr(
                "storage.progress_timing",
                speed=f"{speed / (1024 * 1024):.1f} MiB/s",
                elapsed=f"{elapsed:.1f}s",
                eta=f"{eta:.1f}s",
            ),
        )

    def _on_storage_worker_finished(self, migration) -> None:
        name = self._storage_active_instance
        deploy_ok = self.switch_instance(name)
        try:
            migration.complete_after_redeploy(deploy_ok)
        except Exception as exc:
            self.switch_instance(name)
            self._storage_fail(str(exc))
            return

        active_journal = migration.journal_directory
        if active_journal.is_dir():
            history = (
                active_journal.parent.parent
                / "history"
                / f"{name}-{time.time_ns()}"
            )
            history.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(active_journal), str(history))
        self._storage_completed_instances += 1
        self._storage_pending_next = True

    def _on_storage_worker_failed(self, message: str) -> None:
        self.switch_instance(self._storage_active_instance)
        self._storage_fail(message)

    def _on_storage_thread_finished(self) -> None:
        self._storage_thread = None
        self._storage_worker = None
        if getattr(self, "_storage_pending_next", False) and not self._storage_failed:
            QTimer.singleShot(0, self._start_next_storage_instance)

    def _cancel_storage_migration(self) -> None:
        event = getattr(self, "_storage_cancel_event", None)
        if event is not None:
            event.set()

    def _storage_fail(self, message: str) -> None:
        self._storage_failed = True
        if hasattr(self, "_storage_queue"):
            self._storage_queue.clear()
        dialog = getattr(self, "_storage_dialog", None)
        if dialog is not None:
            dialog.show_result(success=False, message=message)
