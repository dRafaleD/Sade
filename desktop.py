"""Windows desktop interface for Sade's read-only local audits."""

import json
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from audit_baseline import FILTER_MISMATCH, INCOMPLETE_REPORT, INVALID_REPORT, READ_ERROR
from audit_baseline import compare_baseline, read_baseline
from sharing_desktop import SharingWindow


BACKGROUND = "#0c100f"
PANEL = "#141b18"
BORDER = "#26352e"
FOREGROUND = "#edf7ef"
MUTED = "#acbcb1"
ACCENT = "#9cf45b"
DANGER = "#ffad9f"

TURKISH = {
    "Photo privacy": "Fotoğraf gizliliği",
    "Sharing tools": "Paylaşım araçları",
    "Select a photo": "Fotoğraf seçin",
    "JPEG and PNG photos": "JPEG ve PNG fotoğrafları",
    "Create a separate clean copy?": "Ayrı bir temiz kopya oluşturulsun mu?",
    "Save clean copy": "Temiz kopyayı kaydet",
    "Local footprint": "Yerel dijital ayak izi",
    "Browser caches": "Tarayıcı önbellekleri",
    "Temporary file age (days)": "Geçici dosya yaşı (gün)",
    "Minimum file size (KiB)": "En düşük dosya boyutu (KiB)",
    "Run analysis": "Analizi başlat",
    "Compare with previous audit": "Önceki analizle karşılaştır",
    "Changes": "Değişiklikler",
    "File count change": "Dosya sayısı farkı",
    "Byte change": "Bayt farkı",
    "Total": "Toplam",
    "Comparison unavailable: the current audit has inaccessible locations.": "Karşılaştırma yapılamadı. Bu analizde erişilemeyen konumlar var.",
    "Comparison complete.": "Karşılaştırma tamamlandı.",
    FILTER_MISMATCH: "Önceki rapor farklı filtrelerle alınmış. Aynı filtreleri kullanın.",
    INCOMPLETE_REPORT: "Önceki raporda erişilemeyen konumlar var. Tam bir analiz raporu kullanın.",
    INVALID_REPORT: "Önceki rapor geçerli bir Sade audit JSON raporu olmalıdır.",
    READ_ERROR: "Önceki rapor dosyası okunamadı.",
    "Export audit JSON": "Analizi JSON olarak kaydet",
    "Category": "Kategori",
    "Files": "Dosya",
    "Size (bytes)": "Boyut (bayt)",
    "Modified age": "Son değiştirilme yaşı",
    "File preview": "Dosya önizlemesi",
    "Path relative to AppData/Local": "AppData/Local klasörüne göre yol",
    "Select browsers and run an analysis.": "Tarayıcıları seçip analizi başlatın.",
    "Running analysis...": "Analiz çalışıyor...",
    "Enter an age of at least {days} days and a nonnegative size.": "En az {days} gün ve sıfır veya daha büyük bir boyut girin.",
    "Select at least one browser.": "En az bir tarayıcı seçin.",
    "{count:,} eligible files · {size:,} bytes · {failed:,} inaccessible locations": "{count:,} uygun dosya · {size:,} bayt · {failed:,} erişilemeyen konum",
    "Showing {visible:,} of {total:,} files, largest first.": "{total:,} dosyanın en büyük {visible:,} tanesi gösteriliyor.",
    "Analysis failed.": "Analiz tamamlanamadı.",
    "Report saved.": "Rapor kaydedildi.",
    "Could not save the report.": "Rapor kaydedilemedi.",
    "Could not open the desktop window.": "Masaüstü penceresi açılamadı.",
    "JSON report": "JSON raporu",
}


class AuditWindow:
    def __init__(self, root, scan, language, groups, age_labels, defaults, min_age, *, translate=None):
        self.root = root
        self.scan = scan
        self.language = language
        self.translations = TURKISH if language == "tr" else {}
        self.translate = translate
        self.group_labels = groups
        self.age_labels = age_labels
        self.minimum_age = min_age
        self.results = queue.Queue()
        self.report = None

        root.title(f"Sade | {self.tr('Local footprint')}")
        root.geometry("860x600")
        root.minsize(700, 520)
        root.configure(background=BACKGROUND)
        self.configure_styles()

        body = ttk.Frame(root, padding=24)
        body.pack(fill="both", expand=True)
        header = ttk.Frame(body)
        header.pack(fill="x", pady=(0, 18))
        ttk.Label(header, text="SADE", style="Brand.TLabel").pack(side="left")
        ttk.Label(header, text=self.tr("Local footprint"), style="Muted.TLabel").pack(side="left", padx=14)
        ttk.Button(header, text=self.tr("Photo privacy"), command=self.photo_privacy).pack(side="right")
        ttk.Button(header, text=self.tr("Sharing tools"), command=self.open_sharing).pack(side="right", padx=8)

        filters = ttk.Frame(body, style="Panel.TFrame", padding=12)
        filters.pack(fill="x", pady=(0, 12))
        ttk.Label(filters, text=self.tr("Browser caches"), style="Panel.TLabel").grid(row=0, column=0, sticky="w")
        browsers = ttk.Frame(filters, style="Panel.TFrame")
        browsers.grid(row=0, column=1, sticky="w", padx=(16, 0))
        self.browsers = {}
        for name, label in groups.items():
            if name == "temp":
                continue
            selection = tk.BooleanVar(root, value=name in defaults)
            self.browsers[name] = selection
            ttk.Checkbutton(browsers, text=label, variable=selection).pack(side="left", padx=(0, 10))

        self.minimum = tk.StringVar(root, value=str(min_age))
        self.size = tk.StringVar(root, value="0")
        for row, label, variable in (
            (1, "Temporary file age (days)", self.minimum),
            (2, "Minimum file size (KiB)", self.size),
        ):
            ttk.Label(filters, text=self.tr(label), style="Panel.TLabel").grid(row=row, column=0, sticky="w", pady=(8, 0))
            ttk.Entry(filters, textvariable=variable, width=10).grid(row=row, column=1, sticky="w", padx=(16, 0), pady=(8, 0))

        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(0, 12))
        self.start = ttk.Button(actions, text=self.tr("Run analysis"), command=self.start_scan, style="Accent.TButton")
        self.start.pack(side="left")
        self.save = ttk.Button(actions, text=self.tr("Export audit JSON"), command=self.export, state="disabled")
        self.save.pack(side="left", padx=8)
        self.compare = ttk.Button(actions, text=self.tr("Compare with previous audit"),
                                  command=self.compare_report, state="disabled")
        self.compare.pack(side="left")

        tabs = ttk.Notebook(body)
        tabs.pack(fill="both", expand=True)
        self.tabs = tabs
        self.category_table = self.table(tabs, "Category", (("category", "Category", 270), ("count", "Files", 95), ("size", "Size (bytes)", 145)))
        self.age_table = self.table(tabs, "Modified age", (("age", "Modified age", 270), ("count", "Files", 95), ("size", "Size (bytes)", 145)))
        self.file_table = self.table(tabs, "File preview", (("path", "Path relative to AppData/Local", 470), ("size", "Size (bytes)", 145)))
        self.change_table = self.table(tabs, "Changes", (
            ("category", "Category", 270), ("count", "File count change", 130), ("size", "Byte change", 145),
        ))
        self.preview_note = ttk.Label(tabs.nametowidget(self.file_table.winfo_parent()), style="Panel.TLabel")
        self.preview_note.grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.status = ttk.Label(body, text=self.tr("Select browsers and run an analysis."), style="Muted.TLabel")
        self.status.pack(anchor="w", pady=(10, 0))

    def tr(self, message, **values):
        localized = self.translations.get(message)
        if localized is None and self.translate is not None:
            return self.translate(message, **values)
        localized = message if localized is None else localized
        return localized.format(**values) if values else localized

    def configure_styles(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".", background=BACKGROUND, foreground=FOREGROUND, bordercolor=BORDER, font=("Segoe UI", 10))
        style.configure("Panel.TFrame", background=PANEL)
        style.configure("Panel.TLabel", background=PANEL, foreground=MUTED)
        style.configure("Muted.TLabel", foreground=MUTED)
        style.configure("Error.TLabel", foreground=DANGER)
        style.configure("Brand.TLabel", foreground=ACCENT, font=("Segoe UI Semibold", 24))
        style.configure("TCheckbutton", background=PANEL, indicatorcolor=BACKGROUND, focuscolor=PANEL)
        style.map("TCheckbutton", indicatorcolor=[("selected", ACCENT)], background=[("active", PANEL)])
        style.configure("TEntry", fieldbackground=BACKGROUND, foreground=FOREGROUND)
        style.configure("TButton", background=PANEL, padding=(12, 6))
        style.map("TButton", background=[("active", BORDER)], foreground=[("disabled", MUTED)])
        style.configure("Accent.TButton", background=ACCENT, foreground=BACKGROUND)
        style.map("Accent.TButton", background=[("disabled", BORDER), ("active", "#bdf88f")])
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL, rowheight=26)
        style.configure("Treeview.Heading", background=BORDER, relief="flat")
        style.map("Treeview", background=[("selected", BORDER)], foreground=[("selected", ACCENT)])
        style.configure("TNotebook", padding=0)
        style.configure("TNotebook.Tab", background=PANEL, padding=(12, 6))
        style.map("TNotebook.Tab", background=[("selected", BORDER)], foreground=[("selected", ACCENT)])

    def table(self, tabs, label, columns):
        frame = ttk.Frame(tabs, padding=8, style="Panel.TFrame")
        tabs.add(frame, text=self.tr(label))
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        tree = ttk.Treeview(frame, columns=[key for key, _, _ in columns], show="headings")
        for key, heading, width in columns:
            tree.heading(key, text=self.tr(heading))
            tree.column(key, width=width, stretch=key not in {"count", "size"},
                        anchor="e" if key in {"count", "size"} else "w")
        scroll = ttk.Scrollbar(frame, command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        return tree

    def show_status(self, message, *, error=False, **values):
        self.status.configure(text=self.tr(message, **values), style="Error.TLabel" if error else "Muted.TLabel")

    def start_scan(self):
        browsers = tuple(name for name, choice in self.browsers.items() if choice.get())
        if not browsers:
            self.show_status("Select at least one browser.", error=True)
            return
        try:
            age, size = int(self.minimum.get()), int(self.size.get())
            if age < self.minimum_age or size < 0:
                raise ValueError
        except ValueError:
            self.show_status("Enter an age of at least {days} days and a nonnegative size.", error=True, days=self.minimum_age)
            return

        self.report = None
        self.start.state(["disabled"])
        self.save.state(["disabled"])
        self.compare.state(["disabled"])
        for table in (self.category_table, self.age_table, self.file_table, self.change_table):
            table.delete(*table.get_children())
        self.preview_note.configure(text="")
        self.show_status("Running analysis...")

        threading.Thread(target=self.scan_worker, args=(browsers, age, size or None), daemon=True).start()
        self.root.after(40, self.check_result)

    def scan_worker(self, browsers, age, size):
        try:
            result = self.scan(browsers, age, size)
        except Exception:
            result = None
        self.results.put(result)

    def check_result(self):
        try:
            result = self.results.get_nowait()
        except queue.Empty:
            self.root.after(40, self.check_result)
            return
        self.start.state(["!disabled"])
        if result is None:
            self.show_status("Analysis failed.", error=True)
            return
        self.report, files = result
        groups = self.report["groups"]
        for group, values in sorted(groups.items(), key=lambda row: (-row[1]["bytes"], row[0])):
            self.category_table.insert("", "end", values=(self.group_labels[group], f"{values['count']:,}", f"{values['bytes']:,}"))
        for age, values in self.report["age_by_last_modified"].items():
            if values["count"]:
                self.age_table.insert("", "end", values=(self.age_labels[age], f"{values['count']:,}", f"{values['bytes']:,}"))
        for path, size in files:
            self.file_table.insert("", "end", values=(path, f"{size:,}"))
        count = self.report["eligible_count"]
        self.preview_note.configure(text=self.tr("Showing {visible:,} of {total:,} files, largest first.", visible=len(files), total=count))
        self.save.state(["!disabled"])
        self.compare.state(["!disabled"])
        self.show_status("{count:,} eligible files · {size:,} bytes · {failed:,} inaccessible locations",
                         count=count, size=self.report["eligible_bytes"], failed=self.report["inaccessible_count"])

    def open_sharing(self):
        SharingWindow(self.root, self.language, self.tr)

    def photo_privacy(self):
        title = self.tr("Photo privacy")
        try:
            from photo_privacy import FORMATS, inspect_photo, write_clean_copy
        except ImportError:
            self.show_status("Photo tools require Pillow. Install it with: py -3 -m pip install Pillow", error=True)
            return

        selected = filedialog.askopenfilename(
            parent=self.root, title=self.tr("Select a photo"),
            filetypes=[(self.tr("JPEG and PNG photos"), "*.jpg *.jpeg *.png")],
        )
        if not selected:
            return
        source = Path(selected)
        try:
            image_format, width, height, categories = inspect_photo(source)
        except ValueError as exc:
            self.show_status(str(exc), error=True)
            return
        details = self.tr("Image: {format}, {width} x {height} pixels",
                          format=image_format, width=width, height=height)
        if categories:
            metadata = self.tr("Detected metadata: {categories}",
                               categories=", ".join(self.tr(item) for item in categories))
        else:
            metadata = self.tr("No supported metadata categories detected.")
        prompt = "\n\n".join((details, metadata, self.tr("Create a separate clean copy?")))
        if not messagebox.askyesno(title, prompt, parent=self.root):
            return

        suffix = ".jpg" if image_format == "JPEG" else ".png"
        destination = filedialog.asksaveasfilename(
            parent=self.root, title=self.tr("Save clean copy"), defaultextension=suffix,
            initialfile=f"{source.stem}-clean{suffix}",
            filetypes=[(image_format, " ".join(f"*{ext}" for ext in sorted(FORMATS[image_format])))],
        )
        if not destination:
            return
        try:
            write_clean_copy(source, Path(destination))
        except ValueError as exc:
            self.show_status(str(exc), error=True)
        else:
            self.show_status("Clean copy created.")

    def compare_report(self):
        if self.report is None:
            return
        if self.report["inaccessible_count"]:
            self.show_status("Comparison unavailable: the current audit has inaccessible locations.", error=True)
            return
        path = filedialog.askopenfilename(
            parent=self.root, title=self.tr("Compare with previous audit"),
            filetypes=[(self.tr("JSON report"), "*.json")],
        )
        if not path:
            return
        try:
            baseline = read_baseline(Path(path), self.report["filters"])
        except ValueError as exc:
            self.show_status(str(exc), error=True)
            return
        comparison = compare_baseline(baseline, self.report["groups"], incomplete=False)
        self.change_table.delete(*self.change_table.get_children())
        rows = [(self.tr("Total"), comparison)]
        rows.extend((self.group_labels[key], change) for key, change in comparison["groups"].items())
        for label, change in rows:
            self.change_table.insert("", "end", values=(label, f"{change['count_delta']:+,}", f"{change['bytes_delta']:+,}"))
        self.tabs.select(self.change_table.winfo_parent())
        self.show_status("Comparison complete.")

    def export(self):
        if self.report is None:
            return
        path = filedialog.asksaveasfilename(
            parent=self.root, title=self.tr("Export audit JSON"), defaultextension=".json",
            initialfile="sade-audit.json", filetypes=[(self.tr("JSON report"), "*.json")],
        )
        if not path:
            return
        try:
            Path(path).write_text(json.dumps(self.report, indent=2), encoding="utf-8")
        except OSError:
            self.show_status("Could not save the report.", error=True)
        else:
            self.show_status("Report saved.")


def launch(scan, language, groups, age_labels, defaults, min_age, *, translate=None) -> int:
    try:
        root = tk.Tk()
    except tk.TclError:
        message = "Could not open the desktop window."
        print(TURKISH[message] if language == "tr" else message, file=sys.stderr)
        return 1
    AuditWindow(root, scan, language, groups, age_labels, defaults, min_age, translate=translate)
    root.mainloop()
    return 0
