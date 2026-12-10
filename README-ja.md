# 写真日時・メタデータ修復ツール（Google フォトの Google Takeout データ）

English: [README.md](README.md) | [変更履歴](CHANGELOG-ja.md)

Version 1.3.0 / MIT License / <https://github.com/kimipooh/takeout-album-exporter>

Google Photos Takeout から書き出した写真・動画について、Google の JSON メタデータと既存の EXIF/XMP 情報を参照し、欠けた撮影日時と filesystem `mtime` を安全に復元・調整する Python CLI ツールです。macOS 向けには、同じ機能を GUI から利用できる Apple Silicon 版 `Photo Date Restore.app` も提供しています。

[GUI 版の使い方](#gui-版macos) | [CLI 版の使い方](#quick-start)

- 詳細マニュアル（日本語正本）: [docs/ja/usage.md](docs/ja/usage.md)
- 開発者向け GUI ビルド: [docs/ja/development.md](docs/ja/development.md)
- maintainer 向けリリース手順: [docs/ja/release.md](docs/ja/release.md)
- 設計・安全仕様: [docs/ja/design.md](docs/ja/design.md)

## アプリ版（macOS Apple Silicon）の利用方法

1. [GitHub Release](https://github.com/kimipooh/takeout-album-exporter/releases) から Apple Silicon 版 ZIP をダウンロードします。
2. ZIP を展開します。
3. ExifTool を導入します。macOS では Homebrew の利用を推奨します。導入方法（Homebrew 未導入の場合を含む）は [Homebrew と ExifTool](#homebrew-と-exiftool) を参照してください。
4. `Photo Date Restore.app` を起動し、まず dry-run で確認します。

配布済み `.app` には Python/Tk runtime が同梱されているため、利用者が Python、Tk、PyInstaller を導入する必要はありません。詳しくは [GUI 版](#gui-版macos) と [利用マニュアル](docs/ja/usage.md) を参照してください。

## 概要

Google Takeout では、写真本体と撮影時刻が次のように分かれていることがあります。

```text
photo.jpg
photo.jpg.supplemental-metadata.json
```

本ツールは同じディレクトリ内の JSON を一意に対応付け、既存の有効な撮影日時は上書きしません。一意に対応した JSON の `photoTakenTime` と十分な timezone 根拠がある場合は撮影日時を復元し、JPEG/TIFF には `DateTimeOriginal` / `CreateDate` を書きます。元々 EXIF がない JPEG/TIFF では新しい EXIF metadata block が作成される場合があります。timezone を確定できない場合は推測で撮影日時 metadata を書かず、`mtime` のみを修復します。JSON の `creationTime` は撮影日時に使いません。

ファイルシステムの `mtime` はファイルの更新時刻で、EXIF/XMP の撮影日時はファイル内のメタデータです。HEIC/HEIF や動画は、日時を復元できる場合も `mtime` のみを設定し、埋め込みメタデータは書き込みません。


## v1.3.0 の JSON なしファイルの mtime 復元

既定の通常モードでは、対応する JSON がなくても、信頼できる埋め込み撮影日時と timezone の根拠が揃えば `mtime` のみを復元します。優先順位は `EXIF:DateTimeOriginal` に対応する有効な `OffsetTimeOriginal`、GPS 由来 offset、明示した timezone の順です。撮影地の timezone が分かる場合は CLI の `--timezone Asia/Tokyo` や GUI の `Timezone` で指定できます。明示指定とファイル側の根拠が異なる場合はファイル側を優先し、`TIMEZONE_ARG_DIFFERS` を記録します。同じフォルダ内の他ファイルとの時差推定には参加せず、推定された時差も使いません。埋め込みメタデータと JSON はそのまま保持します。

CLI の `--strict-json-match` と GUI の `Require a unique JSON match to change dates`（既定 OFF）は、日時を変更する条件として有効なメディア用 JSON との一意対応を求めます。strict モードで JSON がないファイルをコピーする場合は、入力の `mtime` を保持します。

| status | `review_reason` | 結果 |
| --- | --- | --- |
| `EXIF_TZ_RESOLVED_NO_JSON` | 空欄 | `mtime` のみ復元 |
| `NO_JSON` | `TIMEZONE_UNRESOLVED`、`EVIDENCE_CONFLICT`、`DST_AMBIGUOUS`、`DST_NONEXISTENT` | 根拠不足・矛盾・DST の重複／欠落のため保留（要確認） |
| `NO_JSON` | `NO_CAPTURE_DATETIME`、`LOW_CONFIDENCE_CAPTURE_DATETIME` | 採用できる撮影日時がないため保留 |
| `NO_JSON` | `STRICT_JSON_MATCH` | strict の一意対応条件を満たさないため保留 |

## v1.2.0: 通常／strict モードと詳細レポート

v1.2.0 で通常モードを既定にしました。JSON 対応が曖昧なら常に停止した v1.1.0 から動作が変わります。CLI の `--strict-json-match`、GUI の `Require a unique JSON match to change dates`（既定 OFF）で strict モードを選ぶと、JSON の対応が曖昧なファイルを `AMBIGUOUS_JSON` として報告し、埋め込みメタデータと `mtime` の日時修復をスキップします。

| 状況 | 通常モード | strict モード |
| --- | --- | --- |
| JSON が一意 | 一意対応時の通常の判定 | 同じ |
| JSON なし | v1.3.0 の規定を参照 | 変更なし（`NO_JSON`） |
| 曖昧な JSON ＋ EXIF 撮影日時 ＋ 明示 offset / GPS / 安全な siblings / `--timezone` | ファイル自身の根拠で mtime 設定。JSON 保持、注意を記録 | 変更なし、要確認 |
| 曖昧な JSON ＋ EXIF、timezone 根拠なし | 変更なし、要確認（`TIMEZONE_UNRESOLVED`） | 変更なし |
| 曖昧な JSON ＋ EXIF、強い根拠の矛盾または DST 重複時刻 | 変更なし、要確認 | 変更なし |
| 曖昧な JSON ＋ EXIF ＋ 根拠あり、候補 JSON 時刻と不一致 | ファイル自身の根拠で mtime 設定、`CANDIDATE_JSON_MISMATCH` を記録 | 変更なし |
| 曖昧な JSON、EXIF 等の撮影日時なし | 変更なし（JSON だけでは補完しない） | 同じ |

撮影日時、timezone 根拠、JSON 対応は独立に判断します。曖昧な経路では埋め込み metadata を一切書かず、JSON を移動せず、他ファイルへの sibling 推定根拠にも使いません。JSON なしの動作は v1.3.0 の規定を参照してください。

曖昧な経路の offset 優先順は `EXPLICIT` → `GPS` → `INFERRED` → `CLI`。明示 offset は `EXIF:DateTimeOriginal` に属する `OffsetTimeOriginal` だけを使います。EXPLICIT と GPS が矛盾すれば `EVIDENCE_CONFLICT` で停止します。一意に対応した siblings 3件以上の整合した根拠だけを推定に使います。`--timezone` は撮影日のローカル時刻で評価し、DST 重複・欠落時刻はそれぞれ `DST_AMBIGUOUS` / `DST_NONEXISTENT` で要確認です。より強い根拠で解決済みなら、その根拠を保持し、CLI timezone が異なる場合や DST のため解決できない場合は `TIMEZONE_ARG_DIFFERS` に記録します。端末の timezone は使用しません。`EXIF:ModifyDate` しかない曖昧ケースは低信頼のため変更せず、通常モードでは `LOW_CONFIDENCE_CAPTURE_DATETIME` を記録します（一意対応時の ModifyDate 動作は不変）。

GUI で詳細を保存するには `Save detailed report`（既定 OFF）を有効にし、既存の `Select...` で保存先を選びます。既定は CSV、JSONL も選べます。CLI は `--report PATH`（形式は `--report-format csv|jsonl` でも指定可能）です。CSV は既定で UTF-8 BOM 付きです。CLI の `--csv-no-bom` で BOM を省略できます。GUI の CSV は BOM 付きで保存されます。dry-run でも明示指定した report とその親フォルダは作成できます。OUTPUT 内に保存する場合は OUTPUT も親フォルダとして作成されます。メディアと sidecar JSON は変更しません。

保存先は INPUT 内、保護対象 `sources/` 内、`--move-json` 退避先内、既存ディレクトリ・特殊ファイル、メディア拡張子・`.json` を拒否します。symlink 解決後にも確認します。OUTPUT 内は許可されます。既存 report は黙って上書きしません。CLI は `--overwrite-report`、または TTY での `[y/N]` 確認が必要です。非対話では未許可の既存 report を処理前に拒否します。GUI は Start 前の `Replace existing report?` で確認し、No なら処理しません。保存失敗は写真処理と分けて表示し、完了結果を保持して再処理しません（CLI 終了コード 4）。Cancel 後の report は処理済みの確定行だけを含むとログに表示します。

CLI の従来の先頭行・status 別行は維持し、続けて `results:`（changed / planned / not needed / unchanged / error、needs review）と必要時の `notes:` を表示します。`-v` は要確認理由・注意がある行に説明とコードの字下げ行を追加します。GUI は同じ共有集計から結果件数・要確認件数と短い説明を先に表示します。JSON 対応未確定の注意と、日時処理の成功は別に記録します。

追加列、status と result / needs_review の対応、終了コード 0/1/2/3/4 と互換性変更は [利用マニュアル](docs/ja/usage.md#互換性追加列終了コード) を参照してください。

## 主な機能

- Google フォトの写真・動画について、sidecar JSON と既存 EXIF/XMP を照合して撮影日時と filesystem `mtime` を復元（JPEG/TIFF は十分な根拠があれば欠けた EXIF 撮影日時を追加し、元々 EXIF がない場合は新しい EXIF metadata block が作成される場合あり）
- dry-run が既定。実際の書き込みは `--apply` を明示したときだけ
- 元データを変更しない copy mode 主体（GUI は copy mode 専用）。日時を変更しないコピーは入力の `mtime` を引き継ぎます。apply 時の詳細レポートの `new_mtime` には、コピー先の実際の `mtime` を記録します。
- 逐次出力（verbose）でファイルごとの処理結果を利用者向けの説明として表示
- 監査 report（CSV / JSONL）に内部 status を保存
- 根拠のある timezone だけを使う安全側の timezone 処理
- ExifTool による metadata の読み書きと読み戻し検証
- macOS GUI（`.app` 配布あり）、処理中の Cancel、About ダイアログ

## 利用形態ごとの必須・推奨ソフトウェア

### macOS GUI 版を使う場合

- **必須**: ExifTool
- **不要**: Python、Tk、PyInstaller（配布済み `.app` には Python/Tk runtime を同梱）
- **推奨**: GitHub Release から Apple Silicon 版 ZIP を入手し、[Homebrew と ExifTool](#homebrew-と-exiftool) を参考に ExifTool を導入

### CLI 版を使う場合

- **必須**: Python 3.9 以上、ExifTool
- **推奨**: Python virtual environment、Homebrew 等による依存ソフトウェアの導入
- 詳細なオプション、安全な操作順、トラブルシュートは [利用マニュアル](docs/ja/usage.md) を参照してください。

### GUI 版をソースからビルドする場合

Python 3.14 + Tk、PyInstaller、GUI 用 virtual environment が必要です。一般利用者向けの操作ではありません。手順は [開発者向けドキュメント](docs/ja/development.md) を参照してください。

## Homebrew と ExifTool

ExifTool は GUI と CLI のどちらにも必要な外部依存で、`.app` には同梱していません。Homebrew は必須ではありませんが、macOS での推奨パッケージ管理手段です。未導入の場合は [Homebrew 公式サイト](https://brew.sh/) を参照してください。

```bash
brew install exiftool
exiftool -ver
```

GUI は起動時に `PATH`、`/opt/homebrew/bin`、`/usr/local/bin` の順で ExifTool を簡潔に探します。見つからない場合も GUI は起動し、`Start` 時に案内して停止します。

## Quick Start

CLI の最短手順です。以下は**リポジトリのルートで実行**します。

```bash
cd /path/to/takeout-photo-date-restorer
python3 -m venv "$HOME/.venvs/takeout-album-exporter/default"
source "$HOME/.venvs/takeout-album-exporter/default/bin/activate"
python -m pip install -e .
```

### テスト実行（dry-run）

```bash
python -m photo_date_restore \
  "/path/to/Google Photos/Album" \
  --output "./output" \
  --report "./report-dry-run.csv"
```

この段階では写真のコピー、EXIF 更新、mtime 変更は行われません。report を確認してください。

### 本番実行

dry-run の report を確認し、問題がなければ `--apply` を追加します。

```bash
python -m photo_date_restore \
  "/path/to/Google Photos/Album" \
  --output "./output" \
  --report "./report-apply.csv" \
  --apply
```

`--output DIR` は元データを変更せず、`--apply` 時に修復済みコピーを別フォルダへ作成します。詳細は [利用マニュアル](docs/ja/usage.md) を参照してください。

### 逐次出力と監査 report

`-v` / `--verbose` を追加すると、dry-run を含め処理したファイルごとに 1 行ずつ利用者向けの説明を表示します。`--report` では CSV / JSONL の監査 report を保存でき、内部 status はそのまま記録されます。

## GUI 版（macOS）

配布済み `Photo Date Restore.app` では Python/Tk は不要です。ただし ExifTool は `.app` に同梱されていないため、別途導入が必要です。macOS では Homebrew の利用を推奨します。導入方法（Homebrew 未導入の場合を含む）は [Homebrew と ExifTool](#homebrew-と-exiftool) を参照してください。ZIP を [GitHub Release](https://github.com/kimipooh/takeout-album-exporter/releases) から取得して展開し、`Photo Date Restore.app` を起動してください。

この `.app` は unsigned / not notarized です。初回起動時に macOS の警告が表示される場合は、「システム設定 > プライバシーとセキュリティ」から起動を許可してください。

GUI は copy mode 専用です。`Input folder` と `Output folder` を選択し、既定 ON の dry-run と Verbose output、timezone、既存出力の上書き、監査 report を設定して `Start` を押します。`Cancel` は次の metadata-read バッチ境界または現在の書込み完了後に反応し、部分結果と監査 report を保持します。詳細は [利用マニュアルの GUI 章](docs/ja/usage.md#4-gui-版macos) を参照してください。

ソースから GUI を起動・ビルドする場合は、[開発者向けドキュメント](docs/ja/development.md) を参照してください。

## 安全上の注意

- 必ず **dry-run → report 確認 → apply → 出力確認** の順で進めてください。
- 元の Google Takeout そのものへ、最初から `--in-place --apply` を実行しないでください。`--in-place` はバックアップ済みの作業コピー向けです。
- `--timezone Asia/Tokyo` は、日本で撮影したことが明確なアルバムだけに指定します。海外写真を含む Takeout 全体には根拠なく指定しません。
- `--move-json` は上級者向けです。JSON を削除せず、成功した sidecar だけを退避します。

## 著作者

Kimiya Kitani

## プロジェクト

<https://github.com/kimipooh/takeout-album-exporter>

## ライセンス

MIT License. Copyright (c) 2026 Kimiya Kitani. 詳細は [LICENSE](LICENSE) を参照してください。
