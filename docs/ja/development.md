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

## ローカルの Takeout を使うテスト

実データテストには、Git 管理外の `sources/Takeout/` にあるプロジェクト専用の非公開サンプルと ExifTool を使います。どちらかがない場合はスキップします。原本は読み取り専用とし、書き込み先は一時コピーか一時出力先に限定します。

パスの設定は不要です。パイプラインのテストでは拡張子の大小を区別して2つのアルバムを特定します（架空例は `Mixed/sample.PNG` と `JPEG/sample.jpg`）。書き込みテストでは、拡張子、対応する JSON の `title` とファイル名の一致、テストの日時に +09:00 を適用した時刻と `photoTakenTime` の一致で1件に絞ります。該当なしや複数一致は失敗です。任意のエクスポートでは構成が異なる場合があります。

## 公開前の追跡ファイルの確認

リポジトリのルートで、配布物用の検出処理を使って作業ツリーの追跡ファイルを調べます。配布物用 CLI にソースの ZIP を渡すと、テストなどの開発用ファイルもエラーになります。次の手順では `git ls-files -z` の順番（1始まり）と検出規則だけを表示します。

```bash
"$HOME/.venvs/takeout-album-exporter/default/bin/python" - <<'PY'
from argparse import Namespace
from pathlib import Path
from subprocess import check_output
from scripts.check_release_privacy import Scanner, sensitive_terms

scanner = Scanner(*sensitive_terms(Namespace(sensitive=[], sensitive_file=None)))
paths = check_output(["git", "ls-files", "-z"]).decode().split("\0")[:-1]
for index, path in enumerate(paths, 1):
    rules = set()
    scanner.scan(path.encode(), rules, path=True)
    scanner.scan(Path(path).read_bytes(), rules)
    if rules:
        print(index, *sorted(rules))
PY
```

検出テストの合成データや文書の説明例も含め、一致箇所を手元で確認します。非公開の名前を照合する場合は、リポジトリ外に1行1語で保存した非公開の UTF-8 ファイルを `sensitive_file` に指定します。名前、共有リンク、メディア ID、スクリーンショットも目視で確認し、[配布物の検査](release.md)は別途実施してください。

## 開発用のインストール

リポジトリのルートで、開発とテストに限り外部 GUI 環境に editable インストールできます。版を変更したら再インストールします。

```bash
"$HOME/.venvs/takeout-album-exporter/gui/bin/pip" install -e . --no-deps
"$HOME/.venvs/takeout-album-exporter/gui/bin/python" -c 'from importlib.metadata import version; from photo_date_restore import __version__; print(version("photo-date-restore"), __version__)'
```

## 正式版と試験版のビルド

配布用には editable 環境を使いません。リリース対象のコミットを HEAD にして、リポジトリのルートから専用のシェルで実行します。未コミットの内容は含まれません。毎回、同期領域外に新しいソース、仮想環境、作業先、出力先を用意します。ソース直下の egg-info がインストール済みの情報に優先しないよう、一時作業先からビルドします。

```bash
set -e
work=$(mktemp -d /private/tmp/photo-date-restore.XXXXXX)
mkdir "$work/src"
git archive --format=tar --output="$work/source.tar" HEAD
tar -xf "$work/source.tar" -C "$work/src"
python3.14 -m venv "$work/venv"
py="$work/venv/bin/python"
"$py" -m pip install PyInstaller==6.22.2
"$py" -m pip install --no-deps --no-compile "$work/src"
(
  cd "$work"
  "$py" -I -c 'from importlib.metadata import version; from photo_date_restore import __version__; print(version("photo-date-restore"), __version__)'
  "$py" -I -m PyInstaller --clean --workpath "$work/build" --distpath "$work/dist" \
    "$work/src/packaging/photo-date-restore-gui.spec"
)
built="$work/dist/Photo Date Restore.app"
"$py" "$work/src/scripts/check_release_privacy.py" "$built"
```

正式版の確認コマンドの出力は `1.4.0 1.4.0` です。About とバンドルの版はインストール済みの情報、CLI とレポートはソースの版を使います。通常インストールでもローカルの URL が残るため、spec は PyInstaller が自動収集したものを含むすべての `*.dist-info` ディレクトリから `direct_url.json` だけを除外し、`METADATA`、`RECORD`、ライセンスなどを保持します。ExifTool は同梱せず、起動時に `PATH`、`/opt/homebrew/bin`、`/usr/local/bin` を順に検索します。

同じシェルで[リリース手順](release.md)に進み、ZIP と新規展開したアプリにも必ず同じ検査を実行してください。
