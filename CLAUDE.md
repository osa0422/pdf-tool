# CLAUDE.md - PDF Tool v1.1

## 概要
Windows 向け PDF 操作デスクトップアプリ。結合・分割・軽量化の 3 機能。

## ファイル構成
```
pdf-tool/
├── main.py            # アプリ本体（GUI + ロジック 単一ファイル）
├── requirements.txt   # 依存ライブラリ
├── build.bat          # ワンクリック exe ビルド
├── run.bat            # Python から直接起動
├── README.md
└── CLAUDE.md
```

## 技術スタック
- GUI: CustomTkinter + tkinterdnd2（D&D）
- PDF 処理: PyMuPDF (fitz)
- スレッド: threading（UI フリーズ防止）

## v1.1 修正内容
- 結合: ez_save() に変更、保存後のファイル存在確認を追加
- 軽量化: xref重複排除で高速化、画像をJPEG再圧縮(品質55)で実効的にサイズ削減
- 分割: ダウンロードフォルダ内にフォルダ作成→その中に分割PDF保存
- UI: ボタン1.2倍、説明文1.5倍、丸ゴシック(BIZ UDPGothic)、実行ボタン赤背景

## 開発コマンド
```bash
python -m venv venv && venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## exe ビルド
```bash
pyinstaller --noconfirm --onefile --windowed --collect-all customtkinter --collect-all tkinterdnd2 --name "PDF_Tool" --clean main.py
```
