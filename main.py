"""
PDF Tool v1.1 - シンプル＆高機能 PDF 操作デスクトップアプリ
==========================================================
機能: 結合 / 分割 / 軽量化
出力先: ユーザーの「ダウンロード」フォルダ
"""

from __future__ import annotations

import os
import re
import sys
import threading
import tkinter as tk
import tkinter.filedialog
import tkinter.messagebox
from pathlib import Path
from datetime import datetime
from typing import List, Optional, Tuple

import customtkinter as ctk

# --- tkinterdnd2（なくてもクリック選択で動作する） ---
try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    DND_AVAILABLE = True
except ImportError:
    DND_AVAILABLE = False

# --- PyMuPDF ---
import fitz


# ================================================================
#  ユーティリティ
# ================================================================

def get_download_folder() -> Path:
    """ダウンロードフォルダを返す"""
    home = Path.home()
    for name in ("Downloads", "ダウンロード"):
        dl = home / name
        if dl.exists():
            return dl
    return home


def unique_path(base_dir: Path, stem: str, suffix: str = ".pdf") -> Path:
    """同名ファイルが存在する場合に連番を付与"""
    candidate = base_dir / f"{stem}{suffix}"
    if not candidate.exists():
        return candidate
    i = 1
    while True:
        candidate = base_dir / f"{stem}_{i}{suffix}"
        if not candidate.exists():
            return candidate
        i += 1


def format_size(size_bytes: int) -> str:
    """バイト数を KB / MB で表示"""
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.0f} KB"
    return f"{size_bytes / (1024 * 1024):.1f} MB"


def parse_drop_data(data: str) -> List[str]:
    """D&D データから PDF パスを抽出（Windows の {} 囲みに対応）"""
    files: List[str] = []
    if "{" in data:
        files = re.findall(r"\{([^}]+)\}", data)
        remaining = re.sub(r"\{[^}]+\}", "", data).strip()
        if remaining:
            files.extend(remaining.split())
    else:
        files = data.split()
    return [f for f in files if f.lower().endswith(".pdf") and os.path.isfile(f)]


# ================================================================
#  PDF 処理ロジック
# ================================================================

def merge_pdfs(files: List[str], progress_cb=None) -> str:
    """複数 PDF を 1 つに結合して、保存先ファイルパスを返す"""
    if len(files) < 2:
        raise ValueError("結合するには 2 つ以上の PDF を追加してください。")

    # 出力先を先に決定
    first_stem = Path(files[0]).stem
    out_path = unique_path(get_download_folder(), f"{first_stem}_merged")

    out_doc = fitz.open()
    total = len(files)

    for i, filepath in enumerate(files):
        try:
            src = fitz.open(filepath)
            out_doc.insert_pdf(src)
            src.close()
        except Exception as e:
            raise ValueError(f"ファイルを開けません: {Path(filepath).name}\n{e}")
        if progress_cb:
            progress_cb((i + 1) / total * 0.9)

    # 保存
    out_doc.ez_save(str(out_path))
    out_doc.close()

    if progress_cb:
        progress_cb(1.0)

    # 保存されたか確認
    if not out_path.exists() or out_path.stat().st_size == 0:
        raise ValueError("結合ファイルの保存に失敗しました。")

    return str(out_path)


def split_pdf(file: str, progress_cb=None) -> Tuple[str, int]:
    """1 つの PDF を 1 ページずつ分割。(フォルダパス, ページ数) を返す"""
    src = fitz.open(file)
    total = src.page_count
    if total < 1:
        raise ValueError("PDF にページがありません。")

    base_stem = Path(file).stem
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = get_download_folder() / f"{base_stem}_split_{ts}"
    out_dir.mkdir(parents=True, exist_ok=True)

    for i in range(total):
        page_doc = fitz.open()
        page_doc.insert_pdf(src, from_page=i, to_page=i)
        page_path = out_dir / f"{base_stem}_page{i + 1:04d}.pdf"
        page_doc.ez_save(str(page_path))
        page_doc.close()
        if progress_cb:
            progress_cb((i + 1) / total)

    src.close()
    return str(out_dir), total


def compress_pdf(file: str, progress_cb=None) -> Tuple[str, int, int, float]:
    """
    PDF を軽量化。画像を xref 単位で重複なく JPEG 再圧縮する。
    (出力パス, 元サイズ, 新サイズ, 削減率%) を返す
    """
    original_size = os.path.getsize(file)

    src = fitz.open(file)
    total = src.page_count

    # --------------------------------------------------
    # 全ページから画像 xref を収集（重複排除）
    # --------------------------------------------------
    xref_set: set = set()
    for i in range(total):
        for img_info in src[i].get_images(full=True):
            xref_set.add(img_info[0])
        if progress_cb:
            progress_cb((i + 1) / total * 0.1)  # 10% まで

    xref_list = list(xref_set)
    xref_total = len(xref_list)

    # --------------------------------------------------
    # 各画像を 1 回だけ JPEG 再圧縮して差し替え
    # --------------------------------------------------
    for idx, xref in enumerate(xref_list):
        try:
            base_image = src.extract_image(xref)
            if not base_image or not base_image.get("image"):
                continue

            width = base_image.get("width", 0)
            height = base_image.get("height", 0)

            # 小さい画像はスキップ（アイコン・ロゴ等）
            if width < 50 or height < 50:
                continue

            # 既に JPEG で小さいならスキップ
            img_bytes = base_image["image"]
            ext = base_image.get("ext", "")
            if ext == "jpeg" and len(img_bytes) < 50000:
                continue

            # Pixmap 作成 → RGB 変換 → JPEG 再圧縮
            pix = fitz.Pixmap(img_bytes)

            if pix.alpha:
                pix2 = fitz.Pixmap(fitz.csRGB, pix, False)
                pix = pix2
            elif pix.n != 3:
                pix2 = fitz.Pixmap(fitz.csRGB, pix)
                pix = pix2

            jpeg_bytes = pix.tobytes(output="jpeg", jpg_quality=55)

            # 元より大きくなったらスキップ
            if len(jpeg_bytes) >= len(img_bytes):
                continue

            # xref のストリームと辞書を更新
            src.update_stream(xref, jpeg_bytes)
            src.xref_set_key(xref, "Filter", "/DCTDecode")
            src.xref_set_key(xref, "ColorSpace", "/DeviceRGB")
            src.xref_set_key(xref, "BitsPerComponent", "8")
            src.xref_set_key(xref, "Width", str(pix.width))
            src.xref_set_key(xref, "Height", str(pix.height))
            src.xref_set_key(xref, "Length", str(len(jpeg_bytes)))
            try:
                src.xref_set_key(xref, "DecodeParms", "null")
            except Exception:
                pass

        except Exception:
            continue

        if progress_cb and xref_total > 0:
            progress_cb(0.1 + (idx + 1) / xref_total * 0.7)  # 10%〜80%

    # --------------------------------------------------
    # 保存（ガベージ回収 + 圧縮）
    # --------------------------------------------------
    stem = Path(file).stem + "_compressed"
    out_path = unique_path(get_download_folder(), stem)

    src.save(
        str(out_path),
        garbage=4,
        deflate=True,
        clean=True,
    )
    src.close()

    new_size = os.path.getsize(str(out_path))
    ratio = (1 - new_size / original_size) * 100 if original_size > 0 else 0

    if progress_cb:
        progress_cb(1.0)

    return str(out_path), original_size, new_size, ratio


# ================================================================
#  カラーパレット＆定数
# ================================================================

C_BG          = "#0d1117"
C_SURFACE     = "#161b22"
C_SURFACE_ALT = "#1c2333"
C_BORDER      = "#30363d"
C_BORDER_HI   = "#58a6ff"
C_ACCENT      = "#1f6feb"
C_ACCENT_HI   = "#388bfd"
C_RED         = "#f85149"
C_GREEN       = "#3fb950"
C_ORANGE      = "#d29922"
C_TEXT        = "#e6edf3"
C_TEXT_DIM    = "#8b949e"
C_TEXT_MUTED  = "#484f58"

FONT_FAMILY    = "Segoe UI"
FONT_ROUND     = "BIZ UDPGothic"
FONT_ROUND_ALT = "Yu Gothic UI"

FONT_TITLE     = (FONT_FAMILY, 22, "bold")
FONT_HEADING   = (FONT_FAMILY, 14, "bold")
FONT_BODY      = (FONT_FAMILY, 12)
FONT_SMALL     = (FONT_FAMILY, 10)
FONT_DESC      = (FONT_FAMILY, 15)
FONT_BUTTON_LG = (FONT_FAMILY, 18, "bold")

MODE_MERGE    = "結合"
MODE_SPLIT    = "分割"
MODE_COMPRESS = "軽量化"

WIN_W, WIN_H = 600, 560


# ================================================================
#  GUI アプリケーション
# ================================================================

class PDFToolApp:
    def __init__(self):
        if DND_AVAILABLE:
            self.root = TkinterDnD.Tk()
        else:
            self.root = tk.Tk()

        self.root.title("PDF Tool")
        self.root.geometry(f"{WIN_W}x{WIN_H}")
        self.root.minsize(WIN_W, WIN_H)
        self.root.resizable(False, False)
        self.root.configure(bg=C_BG)

        try:
            self.root.iconbitmap(default="")
        except Exception:
            pass

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.current_mode: str = MODE_MERGE
        self.files: List[str] = []
        self.processing: bool = False

        self._build_ui()

    # ─────────────────────────────────────────────
    #  UI 構築
    # ─────────────────────────────────────────────

    def _build_ui(self):
        r = self.root

        # ── ヘッダー ──
        header = tk.Frame(r, bg=C_BG)
        header.pack(fill="x", padx=24, pady=(20, 0))

        tk.Label(
            header, text="PDF Tool", font=FONT_TITLE, fg=C_TEXT, bg=C_BG
        ).pack(side="left")

        tk.Label(
            header, text="v1.1", font=FONT_SMALL, fg=C_TEXT_MUTED, bg=C_BG
        ).pack(side="left", padx=(10, 0), pady=(9, 0))

        # ── モード説明（1.5倍サイズ） ──
        self.mode_desc = tk.Label(
            r, text="", font=FONT_DESC, fg=C_TEXT_DIM, bg=C_BG, anchor="w"
        )
        self.mode_desc.pack(fill="x", padx=26, pady=(4, 0))

        # ── セグメントコントロール ──
        seg_outer = tk.Frame(r, bg=C_SURFACE, highlightbackground=C_BORDER,
                             highlightthickness=1)
        seg_outer.pack(fill="x", padx=24, pady=(14, 0))

        seg_inner = tk.Frame(seg_outer, bg=C_SURFACE)
        seg_inner.pack(fill="x", padx=3, pady=3)

        self.mode_btns = {}
        modes_info = [
            (MODE_MERGE,    "📑"),
            (MODE_SPLIT,    "✂️"),
            (MODE_COMPRESS, "📦"),
        ]
        for mode, icon in modes_info:
            btn = ctk.CTkButton(
                seg_inner,
                text=f"{icon}  {mode}",
                height=43,
                corner_radius=8,
                font=ctk.CTkFont(family=FONT_ROUND, size=16, weight="bold"),
                fg_color="transparent",
                hover_color=C_SURFACE_ALT,
                text_color=C_TEXT,
                command=lambda m=mode: self._set_mode(m),
            )
            btn.pack(side="left", expand=True, fill="x", padx=2)
            self.mode_btns[mode] = btn

        self._update_mode_ui()

        # ── ドロップエリア ──
        self.drop_frame = tk.Frame(
            r, bg=C_SURFACE,
            highlightbackground=C_BORDER, highlightthickness=2,
        )
        self.drop_frame.pack(fill="both", expand=True, padx=24, pady=(14, 0))

        self.empty_container = tk.Frame(self.drop_frame, bg=C_SURFACE)
        self.empty_container.pack(expand=True)

        self.drop_icon = tk.Label(
            self.empty_container, text="📂", font=(FONT_FAMILY, 36),
            fg=C_TEXT_DIM, bg=C_SURFACE,
        )
        self.drop_icon.pack(pady=(0, 4))

        dnd_text = "ここに PDF をドロップ" if DND_AVAILABLE else "クリックして PDF を選択"
        self.drop_label = tk.Label(
            self.empty_container, text=dnd_text,
            font=(FONT_FAMILY, 13), fg=C_TEXT_DIM, bg=C_SURFACE,
        )
        self.drop_label.pack()

        self.drop_sub = tk.Label(
            self.empty_container, text="またはクリックでファイル選択",
            font=FONT_SMALL, fg=C_TEXT_MUTED, bg=C_SURFACE,
        )
        self.drop_sub.pack(pady=(2, 0))

        # ファイルリスト
        self.list_frame = tk.Frame(self.drop_frame, bg=C_SURFACE)

        list_header = tk.Frame(self.list_frame, bg=C_SURFACE)
        list_header.pack(fill="x", padx=10, pady=(8, 4))

        self.file_count_label = tk.Label(
            list_header, text="", font=FONT_SMALL, fg=C_TEXT_DIM, bg=C_SURFACE,
        )
        self.file_count_label.pack(side="left")

        self.listbox = tk.Listbox(
            self.list_frame,
            bg=C_SURFACE, fg=C_TEXT,
            font=(FONT_FAMILY, 10),
            selectbackground=C_ACCENT,
            selectforeground=C_TEXT,
            borderwidth=0, highlightthickness=0,
            activestyle="none", relief="flat",
        )
        self.listbox.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        for widget in [self.drop_frame, self.empty_container,
                       self.drop_icon, self.drop_label, self.drop_sub]:
            widget.bind("<Button-1>", lambda e: self._browse_files())

        if DND_AVAILABLE:
            self.drop_frame.drop_target_register(DND_FILES)
            self.drop_frame.dnd_bind("<<DropEnter>>", self._on_dnd_enter)
            self.drop_frame.dnd_bind("<<DropLeave>>", self._on_dnd_leave)
            self.drop_frame.dnd_bind("<<Drop>>", self._on_drop)

        # ── プログレスバー ──
        self.progress = ctk.CTkProgressBar(
            r, height=5, corner_radius=2,
            fg_color=C_SURFACE, progress_color=C_ACCENT,
        )
        self.progress.pack(fill="x", padx=24, pady=(12, 0))
        self.progress.set(0)

        # ── ステータス ──
        self.status_label = tk.Label(
            r, text="", font=FONT_SMALL, fg=C_TEXT_DIM, bg=C_BG, anchor="w",
        )
        self.status_label.pack(fill="x", padx=26, pady=(4, 0))

        # ── ボタンエリア ──
        btn_frame = tk.Frame(r, bg=C_BG)
        btn_frame.pack(fill="x", padx=24, pady=(10, 0))

        self.clear_btn = ctk.CTkButton(
            btn_frame, text="✕  クリア",
            width=130, height=55, corner_radius=10,
            font=ctk.CTkFont(family=FONT_ROUND, size=16),
            fg_color=C_SURFACE, hover_color=C_SURFACE_ALT,
            border_width=1, border_color=C_BORDER,
            text_color=C_TEXT_DIM,
            command=self._clear_files,
        )
        self.clear_btn.pack(side="left")

        self.run_btn = ctk.CTkButton(
            btn_frame, text="▶  実行する",
            height=55, corner_radius=10,
            font=ctk.CTkFont(family=FONT_ROUND, size=18, weight="bold"),
            fg_color="#d32f2f", hover_color="#b71c1c",
            text_color="#ffffff",
            command=self._execute,
        )
        self.run_btn.pack(side="right", expand=True, fill="x", padx=(10, 0))

        # ── フッター ──
        footer = tk.Frame(r, bg=C_BG)
        footer.pack(fill="x", padx=26, pady=(8, 14))
        tk.Label(
            footer,
            text=f"💾 保存先: {get_download_folder()}",
            font=(FONT_FAMILY, 9), fg=C_TEXT_MUTED, bg=C_BG,
        ).pack(side="left")

    # ─────────────────────────────────────────────
    #  モード切替
    # ─────────────────────────────────────────────

    def _set_mode(self, mode: str):
        self.current_mode = mode
        self._update_mode_ui()
        self._clear_files()

    def _update_mode_ui(self):
        descriptions = {
            MODE_MERGE:    "複数の PDF を 1 つにまとめます。2 つ以上のファイルを追加してください。",
            MODE_SPLIT:    "1 つの PDF を 1 ページずつ分割します。",
            MODE_COMPRESS: "PDF を軽量化します。画像を再圧縮してサイズを削減します。",
        }
        self.mode_desc.configure(text=descriptions[self.current_mode])

        for m, btn in self.mode_btns.items():
            if m == self.current_mode:
                btn.configure(fg_color=C_ACCENT, hover_color=C_ACCENT_HI)
            else:
                btn.configure(fg_color="transparent", hover_color=C_SURFACE_ALT)

    # ─────────────────────────────────────────────
    #  ファイル入力
    # ─────────────────────────────────────────────

    def _browse_files(self):
        if self.processing:
            return
        paths = tk.filedialog.askopenfilenames(
            title="PDF ファイルを選択",
            filetypes=[("PDF ファイル", "*.pdf"), ("すべて", "*.*")],
        )
        if paths:
            for p in paths:
                if p.lower().endswith(".pdf") and p not in self.files:
                    self.files.append(p)
            self._refresh_file_list()

    def _on_dnd_enter(self, event):
        self.drop_frame.configure(highlightbackground=C_BORDER_HI)

    def _on_dnd_leave(self, event):
        self.drop_frame.configure(highlightbackground=C_BORDER)

    def _on_drop(self, event):
        self.drop_frame.configure(highlightbackground=C_BORDER)
        new_files = parse_drop_data(event.data)
        for f in new_files:
            if f not in self.files:
                self.files.append(f)
        self._refresh_file_list()

    def _refresh_file_list(self):
        if not self.files:
            self.list_frame.pack_forget()
            self.empty_container.pack(expand=True)
            self._set_status("")
            return

        self.empty_container.pack_forget()
        self.list_frame.pack(fill="both", expand=True)

        self.listbox.delete(0, tk.END)
        total_size = 0
        for f in self.files:
            name = Path(f).name
            size = os.path.getsize(f)
            total_size += size
            self.listbox.insert(tk.END, f"   📄  {name}   ({format_size(size)})")

        n = len(self.files)
        self.file_count_label.configure(
            text=f"{n} ファイル選択中  ({format_size(total_size)})"
        )
        self._set_status(f"{n} ファイル準備完了")

    def _clear_files(self):
        self.files.clear()
        self.progress.set(0)
        self._set_status("")
        self._refresh_file_list()

    # ─────────────────────────────────────────────
    #  ステータス
    # ─────────────────────────────────────────────

    def _set_status(self, text: str, color: str = C_TEXT_DIM):
        self.status_label.configure(text=text, fg=color)

    def _set_progress_safe(self, value: float):
        self.root.after(0, lambda: self.progress.set(min(value, 1.0)))

    # ─────────────────────────────────────────────
    #  実行
    # ─────────────────────────────────────────────

    def _execute(self):
        if self.processing:
            return
        if not self.files:
            self._set_status("⚠  ファイルを追加してください。", C_ORANGE)
            return

        mode = self.current_mode
        if mode == MODE_MERGE and len(self.files) < 2:
            self._set_status("⚠  結合には 2 つ以上のファイルが必要です。", C_ORANGE)
            return
        if mode in (MODE_SPLIT, MODE_COMPRESS) and len(self.files) != 1:
            self._set_status(f"⚠  {mode}は 1 つのファイルを選択してください。", C_ORANGE)
            return

        self.processing = True
        self.run_btn.configure(state="disabled", text="⏳  処理中…")
        self.clear_btn.configure(state="disabled")
        self.progress.set(0)
        self._set_status("処理を開始しています…")

        thread = threading.Thread(target=self._run_task, daemon=True)
        thread.start()

    def _run_task(self):
        try:
            mode = self.current_mode

            if mode == MODE_MERGE:
                result = merge_pdfs(self.files, self._set_progress_safe)
                out_name = Path(result).name
                out_size = format_size(os.path.getsize(result))
                msg = f"✅  結合完了 → {out_name} ({out_size})"

            elif mode == MODE_SPLIT:
                result, pages = split_pdf(self.files[0], self._set_progress_safe)
                folder = Path(result).name
                msg = f"✅  分割完了 → {folder}/  ({pages} ページ)"

            elif mode == MODE_COMPRESS:
                result, orig, new, ratio = compress_pdf(
                    self.files[0], self._set_progress_safe
                )
                msg = (
                    f"✅  軽量化完了  "
                    f"{format_size(orig)} → {format_size(new)}  "
                    f"(-{ratio:.1f}%)"
                )
            else:
                raise ValueError("不明なモードです。")

            self.root.after(0, lambda: self._on_success(msg))

        except Exception as e:
            self.root.after(0, lambda: self._on_error(str(e)))

    def _on_success(self, msg: str):
        self.processing = False
        self.run_btn.configure(state="normal", text="▶  実行する")
        self.clear_btn.configure(state="normal")
        self.progress.set(1.0)
        self.progress.configure(progress_color=C_GREEN)
        self._set_status(f"{msg}  （ダウンロードフォルダに保存しました）", C_GREEN)
        self.root.after(3000, lambda: self.progress.configure(progress_color=C_ACCENT))

    def _on_error(self, msg: str):
        self.processing = False
        self.run_btn.configure(state="normal", text="▶  実行する")
        self.clear_btn.configure(state="normal")
        self.progress.set(0)
        self._set_status(f"❌  エラー: {msg}", C_RED)

    # ─────────────────────────────────────────────
    #  起動
    # ─────────────────────────────────────────────

    def run(self):
        self.root.mainloop()


# ================================================================
#  エントリーポイント
# ================================================================

if __name__ == "__main__":
    app = PDFToolApp()
    app.run()
