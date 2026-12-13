# Photo Date Restore｜Google フォトの写真・動画の日時を復元

English: [README.md](README.md) | [利用マニュアル](docs/ja/usage.md) | [変更履歴](CHANGELOG-ja.md)

Version 1.4.0 / MIT License / <https://github.com/kimipooh/takeout-album-exporter>

Google フォトからダウンロードした写真や動画の更新日時が、ダウンロード日になっていませんか。Photo Date Restore は、ファイルに残っている撮影日時や Google Takeout の JSON をもとに、ファイルの更新日時を復元します。条件が揃えば、写真に欠けている撮影日時も補えます。

[GUI 版の使い方](#gui-版macos) | [保存方法の違い](#保存方法の違い) | [CLI 版の使い方](#quick-start)

## アプリ版（macOS Apple Silicon）の利用方法

配布版は **Apple Silicon（arm64）搭載 Mac** 向けです。アプリが指定する最小 OS は **macOS 11.0** です。Python と Tk は同梱されているため、Python、Tk、PyInstaller のインストールは不要です。

### Homebrew と ExifTool

GUI と CLI のどちらにも、写真や動画のメタデータを扱う **ExifTool** が必要です。アプリには同梱していません。[Homebrew](https://brew.sh/) を導入済みなら、ターミナルで次のコマンドを実行します。2 行目でバージョンが表示されれば準備完了です。

```bash
brew install exiftool
exiftool -ver
```

GUI は `PATH`、`/opt/homebrew/bin`、`/usr/local/bin` の順に ExifTool を探します。見つからない場合もアプリは開きますが、処理を開始できません。

### インストールと初回起動

1. [GitHub Releases](https://github.com/kimipooh/takeout-album-exporter/releases) の v1.4.0 から `Photo-Date-Restore-v1.4.0-macOS-Apple-Silicon.zip` をダウンロードします。
2. ZIP を展開し、`Photo Date Restore.app` を「アプリケーション」フォルダに移して開きます。
3. 配布版は ad-hoc 署名で、Apple の公証を受けていません。初回起動を Gatekeeper が止めた場合は、入手元を確認し、信頼できる場合に限り「システム設定」→「プライバシーとセキュリティ」で起動を許可してください。
4. 初回は英語で開きます。右上の **Language / 言語** で **日本語** または **English** を選びます。処理中を除き、再起動せずに切り替えられます。次回の起動時に引き継ぐのは言語だけです。

## GUI 版（macOS）

1. ダウンロードしたアルバムを展開し、**変換元フォルダ** に指定します。初めは **別のフォルダに保存（推奨）** を選び、変換元と重ならない空の出力先を指定してください。
2. 必要に応じて **詳細レポートを保存（テスト実行時も）** を選び、変換元の外に保存先を指定します。
3. **テスト実行（ファイルを変更しない）** にチェックを入れたまま **開始** を押します。写真や動画はコピーも変更もされません。ログやレポートで、どのファイルのどの日時が変わるか、保留の理由は何かを確認します。
4. 変更予定に問題がなければ **テスト実行** のチェックを外して、もう一度 **開始** を押します。本実行では、選んだ保存方法で変更を反映します。完了後に **出力先フォルダを開く** または **変換元フォルダを開く** で結果を確認してください。

詳細レポートは既定でオフです。保存を指定すると、テスト実行でも CSV（既定）または JSONL を保存し、必要な親フォルダも作成します。出力先の中に保存する場合は出力先フォルダも作成されます。既存レポートの上書きには別途確認があります。

### 保存方法の違い

| 保存方法 | 元の写真・動画 | 本実行の保存先 | 出力先の指定 | おすすめの用途 |
| --- | --- | --- | --- | --- |
| 別のフォルダに保存（推奨） | 変更しない | 相対パスを保って別フォルダにコピー | 必須。変換元と同一・入れ子は不可 | 初めて使うとき、原本を残したいとき |
| 変換元のファイルを直接更新（上書き） | 対象ファイルをその場で更新 | 変換元のみ。別のコピーは作成しない | 不要。出力先と上書き設定は無効 | バックアップから復元できる作業用フォルダ |

起動時は毎回、別フォルダへの保存とテスト実行が選ばれます。**出力先の同名ファイルを上書き** はコピー先だけに適用されます。日時を変更しないコピーは入力の更新日時を引き継ぎます。GUI は JSON をコピー、変更、移動しません。

直接更新に切り替えるとテスト実行が再びオンになります。本実行のたびに確認画面で対象フォルダの絶対パスを確認し、**変換元を更新** を押してください。既定はキャンセルです。保護対象の `sources/` と重なるフォルダは直接更新できません。

## Google フォトからの取得方法と復元できる日時

**更新日時（`mtime`）** はファイルシステムが管理する時刻です。**撮影日時** は写真や動画の中に記録された日時です。たとえば EXIF に「10時」と記録されていても、その時刻を UTC に換算するには、撮影地のタイムゾーンや UTC との時差が必要です。

### アルバムを直接ダウンロードした場合（JSON なし）

通常モード（既定）では、信頼できる埋め込み撮影日時と時差の根拠が揃えば、**更新日時だけ**を復元します。時差は次の順に確認します。

1. EXIF の `DateTimeOriginal` に対応する `OffsetTimeOriginal`（例 `+09:00`）
2. 撮影日時と GPS の UTC 時刻から求めた時差
3. 自分で指定したタイムゾーン（例 `Asia/Tokyo`）

他のファイルから時差を推定しません。撮影日時がない場合や `EXIF:ModifyDate` しかない場合は変更を保留します。時差が不明な場合や、明示された時差と GPS が矛盾する場合も変更せず、要確認として報告します。

### Google Takeout で書き出した場合（JSON あり）

写真や動画と、その情報を収めた JSON を同じフォルダに置いてください。ファイル名や JSON の `title` を照合し、1 対 1 で対応が確定した場合に限って JSON の撮影日時を使います。

```text
photo.jpg
photo.jpg.supplemental-metadata.json
```

- **撮影日時がある場合**は既存の EXIF/XMP を優先し、JSON で上書きしません。JSON の `photoTakenTime.timestamp`（UTC の絶対時刻）と一致するか、差を時差として説明できれば、JSON の時刻を更新日時に使います。時差で説明できない場合は日時を変更しません。
- **撮影日時が欠けている場合**は、`photoTakenTime` から更新日時を復元できます。同じフォルダで JSON と一意に対応し、EXIF または GPS で時差を確認できたファイルが 3 件以上あり、すべての時差が一致すれば、その値を優先します。次に、指定したタイムゾーンを使います。時差が分かれば現地の撮影日時を JPEG/TIFF の EXIF または PNG の XMP に補います。時差が不明な場合や HEIC/HEIF・動画では更新日時だけが対象です。JSON に `creationTime` しかない場合は日時を変更しません。ファイル名から撮影日時を推測することもありません。
- **JSON がない場合**は直接ダウンロードと同じ判定です。**対応が曖昧な場合**も候補 JSON からは日時を補いません。通常モードでは信頼できる埋め込み撮影日時があれば、明示された時差、GPS、同じフォルダの一意対応から得た時差、指定タイムゾーンの順で確認し、解決できた場合に更新日時だけを復元します。対応候補の JSON が壊れている場合はエラーになります。

**JSON が一意に対応する場合のみ日時を変更**（strict モード、CLI は `--strict-json-match`）をオンにすると、JSON がない場合も曖昧な場合も日時を変更しません。詳しくは[利用マニュアルのアルバム別の例](docs/ja/usage.md#43-アルバム別の例)を参照してください。

## 安全上の注意

- 直接更新の前に、元の写真や動画と JSON を別の場所にバックアップしてください。ExifTool の一時ファイル `<file>_original` は検証成功後に削除されるため、ご自身のバックアップの代わりにはなりません。復元に失敗した場合はログに表示された復旧ファイルを保管してください。
- 処理中にキャンセルしても、完了した変更は残ります。レポートには確定した結果だけを記録します。
- タイムゾーンは撮影地が分かる場合だけ指定してください。海外で撮影した写真を含むフォルダ全体に一律で `Asia/Tokyo` を指定しないでください。

## Quick Start

CLI には Python 3.9 以上と ExifTool が必要です。以下は**リポジトリのルートで実行**します。

```bash
cd /path/to/takeout-album-exporter
python3 -m venv "$HOME/.venvs/takeout-album-exporter/default"
source "$HOME/.venvs/takeout-album-exporter/default/bin/activate"
python -m pip install -e .
```

### テスト実行（`--dry-run`）

```bash
python -m photo_date_restore \
  "/path/to/Google Photos/Album" \
  --output "./output" \
  --report "./report-dry-run.csv"
```

この段階では写真のコピー、EXIF 更新、mtime 変更は行われません。レポートを確認してください。

### 本実行

テスト実行のレポートを確認し、問題がなければ `--apply` を追加します。

```bash
python -m photo_date_restore \
  "/path/to/Google Photos/Album" \
  --output "./output" \
  --report "./report-apply.csv" \
  --apply
```

`--output DIR` は元データを変更せず、`--apply` 時に修復済みコピーを別フォルダへ作成します。詳細は [利用マニュアル](docs/ja/usage.md) を参照してください。

### 逐次出力と詳細レポート

`-v` / `--verbose` を追加すると、テスト実行でも本実行でも、処理したファイルごとに 1 行ずつ利用者向けの説明を表示します。`--report` では CSV / JSONL の詳細レポートを保存でき、判定コード（`status`）も記録されます。

CSV は既定で UTF-8 BOM 付きです。CLI では `--csv-no-bom` で BOM を省略できます。レポートの保存条件、判定コード、終了コードは[利用マニュアル](docs/ja/usage.md#互換性追加列終了コード)を参照してください。

`--in-place` はバックアップ済みの作業コピーでのみ使ってください。成功したファイルに一意に対応する JSON を退避する `--move-json` は CLI 専用です。

## 開発者向け資料

- [GUI のビルド](docs/ja/development.md)（Python 3.14、Tk、PyInstaller）
- [リリース手順](docs/ja/release.md)
- [設計・安全仕様](docs/ja/design.md)

## 著作者

Kimiya Kitani

## プロジェクト

<https://github.com/kimipooh/takeout-album-exporter>

## ライセンス

MIT License. Copyright (c) 2026 Kimiya Kitani. 詳細は [LICENSE](LICENSE) を参照してください。
