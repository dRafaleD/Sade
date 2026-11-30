"""Desktop tools for preparing links and checking files before sharing."""

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from sharing_tools import clean_link, expected_digest, sha256_file


TURKISH = {
    "Sharing tools": "Paylaşım araçları",
    "Link cleanup": "Bağlantı temizleme",
    "File checksum": "Dosya özeti",
    "Original link": "Özgün bağlantı",
    "Clean link": "Temizle",
    "Copy link": "Bağlantıyı kopyala",
    "Copy SHA-256": "SHA-256 özetini kopyala",
    "{count} tracking parameters removed.": "{count} takip parametresi kaldırıldı.",
    "Choose a file": "Dosya seçin",
    "Expected SHA-256 (optional)": "Beklenen SHA-256 (isteğe bağlı)",
    "Calculate": "Hesapla",
    "Calculating SHA-256...": "SHA-256 hesaplanıyor...",
    "SHA-256 calculated.": "SHA-256 hesaplandı.",
    "Copied.": "Kopyalandı.",
    "Clipboard unavailable.": "Panoya erişilemedi.",
}


class SharingWindow:
    def __init__(self, parent, language, translate):
        self.window = tk.Toplevel(parent)
        self.window.title("Sade | " + self.label(language, "Sharing tools", translate))
        self.window.geometry("650x390")
        self.window.minsize(530, 350)
        self.window.configure(background="#0c100f")
        self.language = language
        self.translate = translate
        self.source = None
        self.results = queue.Queue()

        tabs = ttk.Notebook(self.window)
        tabs.pack(fill="both", expand=True, padx=16, pady=16)
        link_page = ttk.Frame(tabs, padding=16)
        hash_page = ttk.Frame(tabs, padding=16)
        tabs.add(link_page, text=self.tr("Link cleanup"))
        tabs.add(hash_page, text=self.tr("File checksum"))

        self.original_link = self.field(link_page, "Original link")
        self.cleaned_link = tk.StringVar(self.window)
        ttk.Entry(link_page, textvariable=self.cleaned_link, state="readonly").pack(fill="x", pady=(0, 8))
        self.link_status = ttk.Label(link_page, style="Muted.TLabel", wraplength=490)
        self.actions(link_page, "Clean link", self.clean, "Copy link",
                     lambda: self.copy(self.cleaned_link, self.link_status))
        self.link_status.pack(anchor="w", pady=(10, 0))

        self.choose_button = ttk.Button(hash_page, text=self.tr("Choose a file"), command=self.choose_file)
        self.choose_button.pack(anchor="w")
        self.filename = ttk.Label(hash_page, style="Muted.TLabel", wraplength=490)
        self.filename.pack(anchor="w", pady=(4, 8))
        self.expected = self.field(hash_page, "Expected SHA-256 (optional)")
        self.digest = tk.StringVar(self.window)
        ttk.Entry(hash_page, textvariable=self.digest, state="readonly").pack(fill="x", pady=(0, 8))
        self.hash_status = ttk.Label(hash_page, style="Muted.TLabel", wraplength=490)
        self.calculate_button = self.actions(hash_page, "Calculate", self.calculate, "Copy SHA-256",
                                             lambda: self.copy(self.digest, self.hash_status))
        self.calculate_button.state(["disabled"])
        self.hash_status.pack(anchor="w", pady=(10, 0))

    @staticmethod
    def label(language, message, translate, **values):
        if language == "tr" and message in TURKISH:
            return TURKISH[message].format(**values)
        return translate(message, **values)

    def tr(self, message, **values):
        return self.label(self.language, message, self.translate, **values)

    def field(self, parent, label):
        value = tk.StringVar(self.window)
        ttk.Label(parent, text=self.tr(label)).pack(anchor="w")
        entry = ttk.Entry(parent, textvariable=value)
        entry.pack(fill="x", pady=(2, 10))
        return value

    def actions(self, parent, action, callback, copy_label, copy_callback):
        row = ttk.Frame(parent)
        row.pack(fill="x")
        run = ttk.Button(row, text=self.tr(action), command=callback, style="Accent.TButton")
        run.pack(side="left")
        ttk.Button(row, text=self.tr(copy_label), command=copy_callback).pack(side="left", padx=8)
        return run

    def copy(self, value, status):
        text = value.get()
        if not text:
            return
        try:
            self.window.clipboard_clear()
            self.window.clipboard_append(text)
        except tk.TclError:
            status.configure(text=self.tr("Clipboard unavailable."))
        else:
            status.configure(text=self.tr("Copied."))

    def clean(self):
        self.cleaned_link.set("")
        try:
            result = clean_link(self.original_link.get().strip())
        except ValueError as exc:
            self.link_status.configure(text=self.tr(str(exc)))
            return
        self.cleaned_link.set(result.url)
        message = self.tr("Recognized signature. Link left unchanged.") if result.signed else self.tr(
            "{count} tracking parameters removed.", count=result.removed,
        )
        self.link_status.configure(text=message)

    def choose_file(self):
        chosen = filedialog.askopenfilename(parent=self.window, title=self.tr("Choose a file"))
        if chosen:
            self.source = Path(chosen)
            self.filename.configure(text=self.source.name)
            self.digest.set("")
            self.hash_status.configure(text="")
            self.calculate_button.state(["!disabled"])

    def calculate(self):
        if self.source is None:
            return
        self.digest.set("")
        value = self.expected.get().strip()
        try:
            expected = expected_digest(value) if value else None
        except ValueError as exc:
            self.hash_status.configure(text=self.tr(str(exc)))
            return
        self.calculate_button.state(["disabled"])
        self.choose_button.state(["disabled"])
        self.hash_status.configure(text=self.tr("Calculating SHA-256..."))
        threading.Thread(target=self.calculate_file, args=(self.source, expected), daemon=True).start()
        self.window.after(40, self.check_result)

    def calculate_file(self, path, expected):
        try:
            digest = sha256_file(path)
        except ValueError as exc:
            self.results.put(("", str(exc)))
            return
        if expected is None:
            message = "SHA-256 calculated."
        else:
            message = "SHA-256 matches." if digest == expected else "SHA-256 does not match."
        self.results.put((digest, message))

    def check_result(self):
        try:
            digest, message = self.results.get_nowait()
        except queue.Empty:
            self.window.after(40, self.check_result)
            return
        self.digest.set(digest)
        self.hash_status.configure(text=self.tr(message))
        self.calculate_button.state(["!disabled"])
        self.choose_button.state(["!disabled"])
