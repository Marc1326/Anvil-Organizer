"""Seiten Einstellungen und Bericht."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication, QCheckBox, QFileDialog, QPlainTextEdit, QPushButton

from anvil.core.crash.model import Result
from anvil.core.translator import tr
from anvil.dialogs._crash_help_window.widgets import Card, Page, duration, hbox_widget, label, link_button, t, when


class SettingsPage(Page):
    def __init__(self, ctx, parent=None):
        super().__init__(tr("crash.page.settings"), tr("crash.page.settings"), parent)
        self._ctx = ctx

    def show_result(self, _result: Result | None = None) -> None:
        self.clear()
        prov = self._ctx.provider
        values = prov.settings()

        logs = Card(tr("crash.settings.logs_title"))
        box = QCheckBox(tr("crash.settings.logs_check"))
        box.setChecked(values["auto_archive"])
        box.toggled.connect(lambda on: self._save("auto_archive", on))
        logs.add(box)
        logs.add(label(tr("crash.settings.logs_text"), "crashMuted", wrap=True))
        crashes, clean, size = prov.archive_info()
        logs.add(hbox_widget(label(tr("crash.settings.logs_info", crashes=crashes, clean=clean,
                                      mb=round(size / 1024 / 1024, 1)), "crashMuted"),
                             link_button(tr("crash.settings.open_folder"), prov.open_archive_folder)))
        self.content.addWidget(logs)

        vram = Card(tr("crash.settings.vram_title"))
        box2 = QCheckBox(tr("crash.settings.vram_check"))
        box2.setChecked(values["vram"])
        box2.toggled.connect(lambda on: self._save("vram", on))
        vram.add(box2)
        vram.add(label(tr("crash.settings.vram_text"), "crashMuted", wrap=True))
        self.content.addWidget(vram)

        look = Card(tr("crash.settings.look_title"))
        look.add(label(tr("crash.settings.look_text"), "crashMuted", wrap=True))
        self.content.addWidget(look)

    def _save(self, key: str, value: bool) -> None:
        values = self._ctx.provider.settings()
        values[key] = value
        self._ctx.provider.save_settings(values)


def build_report(result: Result | None, rows: list[dict], header: dict) -> str:
    """Alles in einer Textdatei, z. B. fuer einen Mod-Autor."""
    if result is None:
        return ""
    out = [tr("crash.report.heading"), "=" * 60]
    for key, val in header.items():
        out.append(f"{key}: {val}")
    out.append("")
    crashes = [s for s in result.sessions if s.crashed]
    latest = result.latest_crash()
    if latest is not None:
        s = next(x for x in result.sessions if x.stamp == latest.stamp)
        out += [tr("crash.report.latest"), "-" * 60, f"{when(s.start)} · {duration(s.duration)}",
                t(latest.verdict)]
        if latest.suspects:
            out.append(tr("crash.diag.suspects", mods=", ".join(latest.suspects)))
        if s.report:
            r = s.report
            out.append(f"REDEngine: {r.expression} {r.message}".strip())
            if r.fault_module:
                out.append(f"Minidump: {r.fault_module}+0x{r.fault_offset:X}")
            if r.stack_modules:
                out.append("Stack: " + ", ".join(r.stack_modules[:12]))
        if s.acr and not s.acr.snapshot:
            out.append(f"ACR: {s.acr.verdict} {s.acr.fault_module}+0x{s.acr.fault_offset:X} {s.acr.fault_symbol}")
        out.append("")
        if latest.evidence:
            out.append(tr("crash.diag.evidence"))
        for ev in latest.evidence:
            tm = "" if ev.t_minus is None else f"T-{ev.t_minus}s"
            noise = f" [{tr('crash.diag.noise')}]" if ev.noise else ""
            out.append(f"  {tm:>7} {ev.source}{noise}: {ev.text}")
        out.append("")
    out += [tr("crash.report.sessions"), "-" * 60]
    for s in reversed(result.sessions[-40:]):
        d = result.diagnoses.get(s.stamp)
        what = t(d.verdict) if d else tr("crash.kind.clean")
        out.append(f"{when(s.start)}  {duration(s.duration):>12}  {what}")
    out += ["", tr("crash.report.health"), "-" * 60]
    for f in result.health:
        out.append(f"[{tr(f'crash.level.{f.level}')}] {t(f.title)} – {t(f.body)}")
    flagged = [r for r in rows if result.mod_flags.get(r["name"])]
    if flagged:
        out += ["", tr("crash.report.mods"), "-" * 60]
        for r in flagged:
            flags = ", ".join(tr(f"crash.flag.{f}") for f in sorted(result.mod_flags[r["name"]]))
            out.append(f"{r['label']} {r['version']}: {flags}")
    out += ["", tr("crash.report.counts", crashes=len(crashes), total=len(result.sessions))]
    return "\n".join(out) + "\n"


class ReportPage(Page):
    def __init__(self, ctx, parent=None):
        super().__init__(tr("crash.page.report"), tr("crash.report.title"), parent)
        self._ctx = ctx
        self.text = QPlainTextEdit()
        self.text.setObjectName("crashReportText")
        self.text.setReadOnly(True)
        self.text.setMinimumHeight(460)
        save = QPushButton(tr("crash.report.save"))
        save.clicked.connect(lambda _c=False: self._save())
        copy = QPushButton(tr("crash.report.copy"))
        copy.clicked.connect(lambda _c=False: QApplication.clipboard().setText(self.text.toPlainText()))
        self.outer.insertWidget(2, label(tr("crash.report.hint"), "crashMuted", wrap=True))
        self.outer.insertWidget(3, hbox_widget(save, copy))
        self.outer.insertWidget(4, self.text, 1)

    def show_result(self, result: Result | None, rows: list[dict], header: dict) -> None:
        self.text.setPlainText(build_report(result, rows, header))

    def _save(self) -> None:
        path, _f = QFileDialog.getSaveFileName(self, tr("crash.report.save"),
                                               str(Path.home() / tr("crash.report.file_name")),
                                               tr("crash.report.file_filter"))
        if not path:
            return
        try:
            Path(path).write_text(self.text.toPlainText(), encoding="utf-8")
        except OSError as exc:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, tr("crash.report.save"), str(exc))
