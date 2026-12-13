# GUI 開発ガイド

英語: [../en/development.md](../en/development.md)

この文書は、`Photo Date Restore.app` をソースからビルドする開発者向けです。配布済み `.app` を使うだけなら、Python/Tk/PyInstaller は不要です。利用者向けの操作は [usage.md](usage.md) を参照してください。

## 必要なもの

- Python 3.14 + Tk
- PyInstaller
- ExifTool（実行時の外部依存）

macOS では、`python-tk@3.14` を Homebrew で導入すると、依存として `python@3.14` と `tcl-tk` も導入されます。

```bash
brew install python-tk@3.14
brew install exiftool
```

## GUI の設定とテスト

初回は英語です。画面右上の **Language / 言語** で **日本語** を選ぶと、次回も日本語で起動します。翻訳は `gui/i18n.py` に集約しています。`gui/preferences.py` は同じディレクトリの一時ファイルから `os.replace` で言語だけを保存します。保存先は macOS では `~/Library/Application Support/Photo Date Restore/preferences.json`、その他では `$XDG_CONFIG_HOME/photo-date-restore/preferences.json`（未設定時は `~/.config/photo-date-restore/preferences.json`）です。

テストでは `PhotoDateRestoreApp(root, preference_path=...)` に一時パスを渡し、確認画面をスタブにします。コピーと直接更新の両方でテスト実行と変更の反映を検証し、直接更新には一時フォルダの合成ファイルを使います。JSON の退避（`--move-json`）は CLI 専用です。Tk の画面セッションと ExifTool を用意してください。動画の合成テストには ffmpeg も使います。

`tests/test_gui_in_place.py` で非表示の Tk ウィンドウを作るテストには通常の macOS ログイン済み GUI セッションが必要なので、サンドボックスで Tk 起動時に異常終了する場合は、このファイルを単独で実行すると原因を切り分けられます。

```bash
"$HOME/.venvs/takeout-album-exporter/gui/bin/python" -m pytest -q -p no:cacheprovider
```

## GUI 用環境とビルド

リポジトリのルートで外部 GUI 環境 `$HOME/.venvs/takeout-album-exporter/gui` を用意し、インストール済みのパッケージ情報を更新してからビルドします。

```bash
"$HOME/.venvs/takeout-album-exporter/gui/bin/pip" install -e . --no-deps
"$HOME/.venvs/takeout-album-exporter/gui/bin/python" -c 'from importlib.metadata import version; from photo_date_restore import __version__; print(version("photo-date-restore"), __version__)'
"$HOME/.venvs/takeout-album-exporter/gui/bin/pyinstaller" --noconfirm packaging/photo-date-restore-gui.spec
```

生成物は `dist/Photo Date Restore.app` です。spec は `packaging/photo-date-restore-gui.spec` を使います。

`.app` の About 表示と spec の `CFBundleShortVersionString` / `CFBundleVersion` は、インストール済みのパッケージ情報を参照します。CLI の `--version` とレポートの `app_version` はソースの `__version__` を使います。版を変更したら上記の手順で再インストールし、確認コマンドの出力が `1.4.0 1.4.0` であることを確かめてからビルドしてください。

起動した `.app` は ExifTool を同梱せず、`PATH`、`/opt/homebrew/bin`、`/usr/local/bin` を順に検索します。

配布 ZIP の作成、検証、手動 GUI テストは [release.md](release.md) を参照してください。
