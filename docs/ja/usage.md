# photo-date-restore 利用マニュアル

English: [../en/usage.md](../en/usage.md)

この文書は日本語正本です。短い導入は [README-ja.md](../../README-ja.md)、設計・安全判断は [design.md](design.md) を参照してください。

## 1. まず守ること

Google Takeout 原本は別途保存し、最初から原本へ `--in-place --apply` を実行しないでください。通常は、元データを変えない `--output DIR` を使います。必ず次の順で進めます。

1. テスト実行
2. report 確認
3. apply
4. 出力確認

`--apply` を指定しない限り、テスト実行（`--dry-run`）になります。メディア、EXIF/XMP、メディアの `mtime`、sidecar JSON は変更しません。`--report` を指定した場合は report を保存し、必要な親ディレクトリを作成できます。

このツールは JSON `creationTime` やファイル名を撮影日時に使わず、根拠がない timezone を推測しません。timezone が不明なときも JSON `photoTakenTime` の UTC instant を使って `mtime` だけ修復できる場合があります。

ファイルシステムの `mtime` はファイルの更新時刻で、EXIF/XMP の撮影日時はファイル内のメタデータです。HEIC/HEIF や動画は、日時を復元できる場合も `mtime` のみを設定し、埋め込みメタデータは書き込みません。

配布版アプリを使う方は [4. GUI 版（macOS）](#4-gui-版macos) に進んでください。CLI を使う場合は以下の手順で準備します。

## 2. CLI のインストール（macOS の例）

以下のコマンドはすべて**リポジトリのルートで実行**します。最初に移動してください。

```bash
cd /path/to/takeout-album-exporter
```

### 2.1 Python を確認する

```bash
python3 --version
```

`pyproject.toml` の `requires-python` は `>=3.9` です。Python 3.9 以上が必要です。macOS では、仮想環境を作る前は `python3` を使うのが確実です。

### 2.2 仮想環境を作成・有効化する

```bash
python3 -m venv "$HOME/.venvs/takeout-album-exporter/default"
source "$HOME/.venvs/takeout-album-exporter/default/bin/activate"

python --version
which python
```

有効化後の `which python` は通常 `$HOME/.venvs/takeout-album-exporter/default/bin/python` を示します。この状態では `python` を使います。

Windows の PowerShell では、同じリポジトリのルートで次を使います。

```powershell
py -3 -m venv "$HOME\.venvs\takeout-album-exporter\default"
& "$HOME\.venvs\takeout-album-exporter\default\Scripts\Activate.ps1"
```

### 2.3 ExifTool を導入する

macOS では Homebrew の例です。

```bash
brew install exiftool
exiftool -ver
```

ExifTool が未導入の場合、CLI は処理開始前に `ExifTool executable not found` で停止します。写真のメタデータ読取り・書込みを安全に行うために必要です。別の場所にある場合は `--exiftool PATH` でも指定できます。

### 2.4 パッケージをインストールして確認する

```bash
python -m pip install -e .
python -m photo_date_restore --version
python -m photo_date_restore --help
```

`python -m photo_date_restore` がこのマニュアルの主たる起動方法です。仮想環境を有効化し忘れた場合も、リポジトリのルートで次のように確実に起動できます。

```bash
"$HOME/.venvs/takeout-album-exporter/default/bin/python" -m photo_date_restore --help
```

インストールにより `photo-date-restore` という console script も生成されますが、これは**インストール済みで、かつ現在の `PATH` から利用可能な場合の短縮形**です。動作確認は可能です。

```bash
photo-date-restore --help
```

ただし環境によっては `photo-date-restore: command not found` になるため、以降の例では `python -m photo_date_restore` を使います。

## 3. Quick Start: まずこれだけ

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

写真のコピー、EXIF/XMP の変更、`mtime` の変更は行われません。何をする予定かだけを確認します。report を確認してください。

### 本実行

問題がなければ、同じ条件で `--apply` を付けます。

```bash
python -m photo_date_restore \
  "/path/to/Google Photos/Album" \
  --output "./output" \
  --report "./report-apply.csv" \
  --apply
```

## 4. GUI 版（macOS）

v1.4.0 の GUI では、CLI と同じ日時の判定処理を使って別フォルダへの保存と変換元の直接更新を選べます。JSON の退避（`--move-json`）は CLI 専用です。GUI では JSON を編集、移動、削除しません。

### 4.1 必要なものと起動

配布済みの `Photo Date Restore.app` を利用する場合に必要なのは ExifTool だけです。Python/Tk runtime は `.app` に同梱されているため、Python、Tk、PyInstaller の導入は不要です。ExifTool は `.app` に同梱されません。

```bash
brew install exiftool
```

対象は Apple Silicon（arm64）搭載 Mac です。アプリが指定する最小 OS は macOS 11.0 です。[GitHub Releases](https://github.com/kimipooh/takeout-album-exporter/releases) で `Photo-Date-Restore-v1.4.0-macOS-Apple-Silicon.zip` を入手し、展開した `Photo Date Restore.app` を「アプリケーション」に移して開きます。配布版は ad-hoc 署名で、Apple の公証を受けていません。Gatekeeper が初回起動を止めた場合は、入手元を確認し、信頼できる場合に限り「システム設定」→「プライバシーとセキュリティ」で起動を許可してください。

### 4.2 使い方

初回は OS の言語にかかわらず英語で開きます。画面右上の **Language / 言語** で **日本語** または **English** を選んでください。処理中を除き、入力内容や設定、ログ、直前の結果を保ったまま切り替えられます。次回の起動時に引き継ぐのは言語だけです。

1. **変換元フォルダ** に展開済みのアルバムを指定します。毎回、**別のフォルダに保存（推奨）** と **テスト実行（ファイルを変更しない）** が選択された状態で起動します。
2. **保存方法** を選びます。コピーする場合は変換元と重ならない出力先を指定します。**出力先の同名ファイルを上書き** は既存の出力を置き換える設定です。変換元は変わりません。変換元と同じパスを出力先に指定するとエラーになります。
3. 原本を別の場所に保管して復元できる場合に限り、作業用のフォルダで **変換元のファイルを直接更新（上書き）** を選べます。別フォルダへのコピーは作成されません。出力先の入力と上書き設定は無効になり、コピーに戻すと元の値が再表示されます。直接更新を選ぶとテスト実行が再び有効になります。保護対象の `sources/` と重なるフォルダは直接更新できません。
4. 必要に応じてタイムゾーンと **詳細レポートを保存（テスト実行時も）** を設定します。CSV または JSONL の保存先は変換元と保護対象の `sources/` の外に指定します。テスト実行でも指定したレポートを保存し、必要な親フォルダを作成します。既存レポートの置き換えには別途確認が必要です。
5. **テスト実行** にチェックを入れたまま **開始** を押します。ExifTool はフォルダごとに最大50件ずつメタデータを読み込みます。読み込みと解析の進捗に続き、既定で有効な **詳細表示** でファイルごとの説明を確認できます。レポート内の `status` や `review_reason` は表示言語にかかわらず同じです。
6. 変更予定に問題がなければ、**テスト実行** のチェックを外して、もう一度 **開始** を押します。直接更新では毎回、確認画面に表示された絶対パスを確認して **変換元を更新** を押します。既定の **キャンセル**、初期状態での Return、Esc、画面を閉じる操作では処理を開始しません。
7. 実行中に **キャンセル** を押すと、次のバッチ境界または処理中のファイルの完了後に止まります。処理済みの変更は残り、レポートには確定した結果だけが入ります。完了やキャンセルはメイン画面のログに表示されます。**出力先フォルダを開く** または **変換元フォルダを開く** で、実行時のフォルダを Finder で確認できます。

ExifTool の書き込み、読み戻し、検証のいずれかに失敗した場合は、一時バックアップから復元を試みます。復元にも失敗した場合は、ログとレポートの `error` に表示された `_original` を保管し、再実行前に内容を確認してください。検証成功後は一時バックアップを削除するため、別途バックアップが必要です。バージョン、著作者、ライセンス、プロジェクト URL はアプリメニューまたは **ヘルプ** の **Photo Date Restore について** で確認できます。

### 4.3 アルバム別の例

- **Google フォトから直接ダウンロード** したアルバムに JSON がない場合は、**JSON が一意に対応する場合のみ日時を変更** をオフにします。たとえば撮影日時と `+09:00` の時差が記録された写真は、埋め込み情報を保ったまま更新日時（`mtime`）だけを復元できます。時差が不明な写真は保留します。東京で撮影したと分かる場合は `Asia/Tokyo` を指定できます。
- **Google Takeout** では写真と対応する JSON を同じフォルダに置いてください。たとえば JPEG の撮影日時が欠けていても、対応が一意で `photoTakenTime` と時差の根拠があれば撮影日時を補えます。既存の信頼できる撮影日時は保持します。

ソースから GUI をビルドする場合は [開発者向けドキュメント](development.md) を、配布 ZIP の作成・検証やリリース前テストは [リリース手順](release.md) を参照してください。

## 5. `--output` でのテスト実行と本実行

`INPUT` に加えて、`--output DIR` または `--in-place` の一方が必須です。

```text
python -m photo_date_restore INPUT (--output DIR | --in-place) [OPTIONS]
```

`--output DIR` は推奨モードです。

- 入力の元データを変更しません。
- `--apply` 時に、入力からの相対パスを保って修復済みメディアコピーを別フォルダへ作成します。
- 日時を変更しないメディアをコピーする場合は、入力の `mtime` を引き継ぎます。apply 時の詳細レポートの `new_mtime` には、コピー先の実際の `mtime` を記録します。
- テスト実行では出力メディアを作成しません。OUTPUT は、指定した report の親ディレクトリとして必要な場合に限り作成されます。
- sidecar JSON は copy mode の出力へコピーしません。

元 Takeout を保護したい場合はこのモードを選びます。apply では conflict 等で修復しないメディアも、そのままコピーされる場合があります。復元予定の日時と既存出力が異なる場合は、既定で `OUTPUT_EXISTS` となります。日時を変更しない処理で既存出力を保持する場合は、元の判定 status を維持し、既存出力の実際の mtime をレポートに記録します。

主なオプションは次のとおりです。

| オプション | 役割 |
| --- | --- |
| `--output DIR` | 別フォルダへ出力。`--in-place` と排他、推奨 |
| `--in-place` | 入力をその場で処理。作業コピーだけで使用 |
| `--dry-run` | テスト実行（既定）。後方互換用のため、`--apply` と併用すると本実行になる |
| `--apply` | 実際にコピー・書込み・移動を実行。未指定ならテスト実行 |
| `-v`, `--verbose` | 処理したファイルごとに逐次行を表示 |
| `--timezone NAME` | IANA timezone 名（例 `Asia/Tokyo`） |
| `--report PATH` | CSV または JSONL の監査 report |
| `--move-json DIR` | 成功 sidecar を退避（`--in-place` 専用） |
| `--exiftool PATH` | ExifTool の実行ファイルを明示 |

テスト実行中にファイルごとの進捗を表示するには、`-v` または `--verbose` を追加します。

```bash
python -m photo_date_restore \
  "/path/to/Google Photos/Album" \
  --output "./output" \
  -v
```

## 6. timezone を安全に扱う

JSON `photoTakenTime.timestamp` は UTC の絶対時刻です。一方、`DateTimeOriginal` は通常 timezone を持たないローカル時刻です。UTC の数字をそのまま書くと、撮影時刻を数時間ずらすおそれがあります。

### 指定が不要な場合

既存の撮影日時と対応する EXIF の時差や GPS 時刻があれば、指定を省ける場合があります。対応 JSON がないファイルは他のファイルの時差を使いません。

一意に対応した JSON から欠けた撮影日時を補う場合は、同じフォルダで一意に対応し、EXIF の時差または GPS で裏付けられた 3 件以上の時差がすべて一致すれば、その時差を優先します。指定タイムゾーンはその次に使います。既存の撮影日時は JSON で上書きしません。

### 指定が必要な場合

EXIF 撮影日時がなく、JSON `photoTakenTime` だけがあり、撮影地が分かっている場合です。たとえば日本で撮影したことが明確な場合の手順です。

#### テスト実行（`--dry-run`）

```bash
python -m photo_date_restore \
  "/path/to/Album" \
  --output "./output" \
  --timezone Asia/Tokyo
```

#### 本実行

report を確認後、問題がなければ同じ条件で `--apply` を付けます。

```bash
python -m photo_date_restore \
  "/path/to/Album" \
  --output "./output" \
  --timezone Asia/Tokyo \
  --apply
```

### 指定してはいけない場合

海外で撮影した写真が混ざり得る Google Photos 全体へ、根拠なく次を付けないでください。

```text
--timezone Asia/Tokyo
```

timezone が分からなければ指定せず、`JSON_TIME_MTIME_ONLY` を report で確認してください。apply しても、ローカル撮影日時メタデータは書かず `mtime` だけを修復する安全な結果になります。

## 7. `--in-place`（上級者向け）

**元の Google Takeout そのものへ最初から in-place 実行しないでください。** 復元できるバックアップを別に保管してください。JSON も必要なら、元フォルダを JSON ごと複製して作業します。コピー出力には JSON は含まれません。

### テスト実行（`--dry-run`）

```bash
python -m photo_date_restore \
  "/path/to/copied-photos" \
  --in-place
```

### 本実行

```bash
python -m photo_date_restore \
  "/path/to/copied-photos" \
  --in-place \
  --apply
```

対話端末では確認が表示されます。自動処理で確認を省略する必要がある場合だけ `--yes` を追加します。ExifTool の書込み後は読み戻し検証が成功するまで `<file>_original` を保持し、書き込みや読み戻し、検証に失敗した場合は復元を試み、`VERIFY_FAILED` を記録します。復元に失敗した場合は `error` に記録された場所のバックアップを保管してください。

直接更新時に `<file>_original` がすでにある場合は、メタデータを書き込まずにバックアップを保持し、`ERROR`（`Existing recovery file`）を記録します。

## 8. report の読み方

最初に **`result` と `needs_review`、続けて `status` を見ます**。次に、その判断の根拠、予定した操作、日時を確認します。

| 列 | 最初に確認する理由 |
| --- | --- |
| `file` | 対象ファイル |
| `status` | 最終判断と次に取るべき対応 |
| `existing_datetime` | 既存の撮影日時 |
| `existing_datetime_source` | 既存日時のタグ・根拠 |
| `json_photo_taken_time` | JSON が示す UTC の絶対時刻 |
| `selected_datetime` | 採用した撮影日時。timezone 不明なら空欄の場合あり |
| `selected_datetime_source` | 採用元（既存タグまたは `PHOTO_TAKEN_TIME`） |
| `timezone_source` | `EXPLICIT`、`GPS`、`INFERRED`、`CLI`、`NONE` |
| `difference_seconds` | EXIF と JSON の差。`32400` は 9 時間 |
| `planned_metadata_action` | 例: `WRITE`、`SKIP_TIMEZONE_REQUIRED`、`NONE` |
| `planned_mtime_action` | `SET` なら apply 時に `mtime` を設定 |
| `new_mtime` | テスト実行では設定予定の UTC 絶対時刻。日時を変更しないコピーの apply 後は出力の実際の `mtime` |

テスト実行では `planned_*` 列と `new_mtime` を見ます。`--report` は `.csv` なら既定で UTF-8 BOM 付き CSV、`.jsonl` なら JSONL を出力します。

### status と利用者の対応

| status | 意味 | 利用者の対応 |
| --- | --- | --- |
| `NO_CHANGE` | 修正不要、または既に期待どおり | そのままでよい |
| `OK_EXIF` | 信頼できる既存日時があり JSON 時刻は使えない | 既存値を保持 |
| `EXIF_JSON_MATCH` | EXIF と JSON が許容範囲で一致 | 原則そのまま |
| `EXIF_JSON_MATCH_TZ_EXPLICIT` | 明示 offset または CLI timezone で整合 | 原則そのまま |
| `EXIF_JSON_MATCH_TZ_GPS` | EXIF と JSON が GPS による timezone 差で整合 | 原則そのまま |
| `EXIF_JSON_MATCH_TZ_INFERRED` | 同一ディレクトリの根拠で timezone 差が整合 | 原則そのまま |
| `EXIF_JSON_POSSIBLE_TZ` | timezone 差らしいが独立根拠が弱い | 既存値を保持し、必要なら確認 |
| `EXIF_JSON_CONFLICT` | 日時が安全に説明できない | apply 前に確認。自動修正しない |
| `JSON_TIME_USED` | JSON から安全に復元可能 | apply 候補 |
| `JSON_TIME_MTIME_ONLY` | timezone 不足のため metadata を書けない | 撮影地が確かなら timezone 指定。不要なら mtime のみ apply 可 |
| `NO_JSON` | 対応する sidecar がなく日時変更を保留 | `review_reason` を確認 |
| `EXIF_TZ_RESOLVED_NO_JSON` | ファイル側の撮影日時と timezone 根拠で `mtime` のみ復元 | `capture_datetime_basis` を確認 |
| `NO_DATE` | 信頼できる既存日時も `photoTakenTime` もない | 手動確認。`creationTime` は使わない |
| `AMBIGUOUS_JSON` | JSON 対応未確定で停止（strict または根拠不足等） | `review_reason` を確認 |
| `EXIF_TZ_RESOLVED_AMBIGUOUS_JSON` | ファイル自身の撮影日時と timezone で mtime 解決、JSON は未確定 | 注意を確認。通常モードの apply 候補 |
| `OUTPUT_EXISTS` | 異なる出力先ファイルがある | 出力を比較し、安易に上書きしない |
| `VERIFY_FAILED` | 書き込み、読み戻し、検証のいずれかに失敗 | `error` で復元失敗の有無と復旧ファイルの場所を確認 |
| `ERROR` | JSON 破損、I/O 等の処理エラー | `error` と `message` を確認して原因を直す |

`UNSUPPORTED` と `SKIPPED` は enum にありますが、現行の通常処理では原則として出ません。HEIC/動画等の metadata 書込み非対応は通常 `message` の `UNSUPPORTED_FORMAT_FOR_METADATA(...)` で示されます。

## 9. 実データの例（読み取り専用）

次の `sources/Takeout/...` は開発サンプルです。一般利用者は自分のパスに置き換えてください。これらへ `--in-place --apply` は実行しません。

### サンプルアルバムA

#### テスト実行（`--dry-run`）

```bash
python -m photo_date_restore \
  "sources/Takeout/Google フォト/サンプルアルバムA" \
  --output "./test-output/group-photo" \
  --report "./reports/group-photo.csv"
```

timezone を確定できない場合は `JSON_TIME_MTIME_ONLY` となり、撮影日時メタデータを変更せず `mtime` のみを復元します。

#### 本実行（日本で撮影したことが分かっている場合のみ）

```bash
python -m photo_date_restore \
  "sources/Takeout/Google フォト/サンプルアルバムA" \
  --output "./test-output/group-photo" \
  --timezone Asia/Tokyo \
  --report "./reports/group-photo-apply.csv" \
  --apply
```

### サンプルアルバムB

```bash
python -m photo_date_restore \
  "sources/Takeout/Google フォト/サンプルアルバムB" \
  --output "./test-output/library-fair" \
  --report "./reports/library-fair.csv"
```

`EXIF_JSON_MATCH_TZ_GPS` は GPS 由来の timezone 根拠で既存日時と JSON が整合したことを、`EXIF_JSON_MATCH_TZ_INFERRED` は同一ディレクトリの根拠から整合したことを示します。

ここでは既存 EXIF/XMP 撮影日時を上書きしません。

### Google Photos 全体

まずテスト実行で変更予定を確認します。

```bash
python -m photo_date_restore \
  "sources/Takeout/Google フォト" \
  --output "./test-output/google-photos" \
  --report "./reports/google-photos.csv"
```

ここでは原則 timezone を指定しません。report を見て、撮影地が確かなアルバムだけを分けて判断します。

## 10. `--move-json`（上級者向け）

`--move-json` は in-place 専用で、JSON の削除ではなく退避です。入力外かつリポジトリの `sources/` 外の退避先を指定します。

### テスト実行（`--dry-run`）

```bash
python -m photo_date_restore \
  "/path/to/copied-photos" \
  --in-place \
  --move-json "/path/to/json-backup"
```

### 本実行

```bash
python -m photo_date_restore \
  "/path/to/copied-photos" \
  --in-place \
  --move-json "/path/to/json-backup" \
  --apply
```

- 完全に成功したメディアの、一意に対応した sidecar だけを退避します。タイムゾーンが確定した HEIC/HEIF や動画では、対応する `mtime` の処理が成功した場合も対象になります。
- conflict、`ERROR`、`AMBIGUOUS_JSON`、`JSON_TIME_MTIME_ONLY` 等は移動しません。
- 退避先では INPUT からの相対パスを保持し、`_sidecar_index.csv` を作成します。
- JSON は削除しません。退避後に元 INPUT を再走査すると sidecar がないため JSON なしとして v1.3.0 の規定で判定します。
- 退避先の衝突は上書きせず、`planned_json_action=SKIP_DESTINATION_EXISTS` と記録します。

## 11. よくあるエラー

### `photo-date-restore: command not found`

console script が PATH にありません。次を実行してください。

```bash
source "$HOME/.venvs/takeout-album-exporter/default/bin/activate"
python -m photo_date_restore --help
```

### `No module named photo_date_restore`

リポジトリのルートにいることを確認し、パッケージを入れます。

```bash
python -m pip install -e .
```

### ExifTool not found

macOS では導入して確認します。

```bash
brew install exiftool
exiftool -ver
```

### `invalid IANA timezone`

`Asia/Tokoyo` は誤りです。正しくは次です。

```text
Asia/Tokyo
```

### output が作られない

テスト実行では出力メディアは作成されません。出力を作成するには、レポートの確認後に同じコマンドへ `--apply` を付けます。

## 12. 最も安全な利用例

1. Google Takeout 原本を別途保存する。
2. リポジトリへ移動する。
3. 外部 default 環境 `$HOME/.venvs/takeout-album-exporter/default` を作成して有効化する。
4. ExifTool を確認する。
5. `python -m pip install -e .` を実行する。
6. アルバムを 1 つ選んでテスト実行する。
7. report を確認する。
8. 必要なら、その撮影地が確かなアルバムだけに timezone を指定する。
9. `--output --apply` で修復済みコピーを作る。
10. 出力写真・report・`mtime` を確認する。
11. 問題がなければ対象範囲を広げる。

## v1.3.0 の JSON なしファイルの mtime 復元

既定の通常モードでは、対応する JSON がなくても、信頼できる埋め込み撮影日時と timezone の根拠が揃えば `mtime` のみを復元します。優先順位は `EXIF:DateTimeOriginal` に対応する有効な `OffsetTimeOriginal`、GPS 由来 offset、明示した timezone の順です。撮影地の timezone が分かる場合は CLI の `--timezone Asia/Tokyo` や GUI の `Timezone` で指定できます。明示指定とファイル側の根拠が異なる場合はファイル側を優先し、`TIMEZONE_ARG_DIFFERS` を記録します。同じフォルダ内の他ファイルとの時差推定には参加せず、推定された時差も使いません。埋め込みメタデータと JSON はそのまま保持します。

CLI の `--strict-json-match` と GUI の `Require a unique JSON match to change dates`（既定 OFF）は、日時を変更する条件として有効なメディア用 JSON との一意対応を求めます。strict モードで JSON がないファイルをコピーする場合は、入力の `mtime` を保持します。

| status | `review_reason` | 結果 |
| --- | --- | --- |
| `EXIF_TZ_RESOLVED_NO_JSON` | 空欄 | `mtime` のみ復元 |
| `NO_JSON` | `TIMEZONE_UNRESOLVED`、`EVIDENCE_CONFLICT`、`DST_AMBIGUOUS`、`DST_NONEXISTENT` | 根拠不足・矛盾・DST の重複／欠落のため保留（要確認） |
| `NO_JSON` | `NO_CAPTURE_DATETIME`、`LOW_CONFIDENCE_CAPTURE_DATETIME` | 採用できる撮影日時がないため保留 |
| `NO_JSON` | `STRICT_JSON_MATCH` | strict の一意対応条件を満たさないため保留 |

`NO_CAPTURE_DATETIME` のうち、撮影日時を UTC に変換した結果が表現可能な範囲を外れる場合は、`notes` に `CAPTURE_DATETIME_OUT_OF_RANGE` を記録します。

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

GUI で詳細を保存するには `Save detailed report`（既定 OFF）を有効にし、既存の `Select...` で保存先を選びます。既定は CSV、JSONL も選べます。CLI は `--report PATH`（形式は `--report-format csv|jsonl` でも指定可能）です。CSV は既定で UTF-8 BOM 付きです。CLI の `--csv-no-bom` で BOM を省略できます。GUI の CSV は BOM 付きで保存されます。テスト実行でも、指定したレポートは保存され、必要に応じて親フォルダが作成されます。OUTPUT 内に保存する場合は OUTPUT も親フォルダとして作成されます。メディアと sidecar JSON は変更しません。

保存先は INPUT 内、保護対象 `sources/` 内、`--move-json` 退避先内、既存ディレクトリ・特殊ファイル、メディア拡張子・`.json` を拒否します。symlink 解決後にも確認します。OUTPUT 内は許可されます。GUI では report の親ディレクトリが存在するか作成可能かも Start 前に確認します。CLI で親ディレクトリを作成できない場合は処理後の保存失敗として報告します。既存 report は黙って上書きしません。CLI は `--overwrite-report`、または TTY での `[y/N]` 確認が必要です。非対話では未許可の既存 report を処理前に拒否します。GUI は Start 前の `Replace existing report?` で確認し、No なら処理しません。保存失敗は写真処理と分けて表示し、完了結果を保持して再処理しません（CLI 終了コード 4）。Cancel 後の report は処理済みの確定行だけを含むとログに表示します。

CLI の従来の先頭行・status 別行は維持し、続けて `results:`（changed / planned / not needed / unchanged / error、needs review）と必要時の `notes:` を表示します。`-v` は要確認理由・注意がある行に説明とコードの字下げ行を追加します。GUI は同じ共有集計から結果件数・要確認件数と短い説明を先に表示します。JSON 対応未確定の注意と、日時処理の成功は別に記録します。

### 互換性・追加列・終了コード

新 status は `EXIF_TZ_RESOLVED_AMBIGUOUS_JSON`。既存 status と全既存列の順序・意味は保持します。`json_candidates` は従来の候補／競合件数、`json_photo_taken_time` は一意対応 JSON のみ（曖昧候補で埋めない）、`new_mtime` はテスト実行でも予定値です。新列は既存列の後ろに追加します。

| 追加列 | 値・意味 |
| --- | --- |
| `run_id`, `run_started_at`, `app_version`, `run_mode`, `json_match_mode`, `timezone_arg` | 実行ID、UTC開始時刻（Z）、version、`DRY_RUN` / `APPLY`、`NORMAL` / `STRICT`、timezone 指定 |
| `result`, `needs_review`, `review_reason`, `notes`, `explanation` | 結果分類、`TRUE` / `FALSE`、要確認コード、`;` 区切り注意コード、英語説明 |
| `json_match_state` | `UNIQUE` / `SHARED` / `MULTIPLE_CANDIDATES` / `NONE` / `PARSE_ERROR` |
| `json_candidate_count`, `json_candidate_files`, `json_shared_media_count` | distinct JSON 数、`;` 区切り候補名、共有メディア数（1 JSON を3メディアで共有なら 1 / 3） |
| `candidate_json_compared`, `candidate_json_photo_taken_time`, `candidate_json_difference_seconds` | 曖昧候補が1件のときの参考比較。採用根拠ではない |
| `datetime_consistency` | `MATCH` / `MATCH_WITH_OFFSET` / `OFFSET_POSSIBLE` / `MISMATCH` / `NOT_COMPARABLE` |
| `capture_datetime_utc`, `capture_datetime_basis` | 解決した絶対時刻と根拠（例 `EXIF:DateTimeOriginal+EXPLICIT`、`JSON:photoTakenTime`）。未解決は空欄 |
| `mtime_basis` | `FILE_EVIDENCE` / `JSON_PHOTO_TAKEN_TIME` / `NONE` |
| `planned_mtime`, `applied_mtime` | 予定値、実適用後の値（テスト実行時は `applied_mtime` が空欄） |
| `mtime_result`, `metadata_result`, `json_move_result` | `PLANNED` / `DONE` / `NOT_NEEDED` / `NONE` / `SKIPPED` / `FAILED` |

`review_reason` は `STRICT_JSON_MATCH` / `NO_CAPTURE_DATETIME` / `LOW_CONFIDENCE_CAPTURE_DATETIME` / `TIMEZONE_UNRESOLVED` / `EVIDENCE_CONFLICT` / `DST_AMBIGUOUS` / `DST_NONEXISTENT` / `JSON_EXIF_CONFLICT` / `NO_DATE`。注意コードは `JSON_MATCH_UNCONFIRMED` / `CANDIDATE_JSON_MISMATCH` / `TIMEZONE_ARG_DIFFERS` / `GPS_NOT_TZ_SHAPED` / `CAPTURE_DATETIME_OUT_OF_RANGE` です。候補 JSON が1件で時差未解決なら、時計差が時差形でも `OFFSET_POSSIBLE` と記録するだけで変更しません。複数候補では比較しません。

| status / 操作結果 | `result` | `needs_review` |
| --- | --- | --- |
| `ERROR`, `VERIFY_FAILED` | `ERROR` | `FALSE` |
| `AMBIGUOUS_JSON`, `EXIF_JSON_CONFLICT`, `NO_DATE` | `UNCHANGED` | `TRUE` |
| `NO_CHANGE`, `OK_EXIF`（操作なし） | `NOT_NEEDED` | `FALSE` |
| `EXIF_TZ_RESOLVED_NO_JSON` | `PLANNED` / `CHANGED` | `FALSE` |
| `NO_JSON` | `UNCHANGED` | v1.3.0 の `review_reason` による |
| `OUTPUT_EXISTS`, `UNSUPPORTED`, `SKIPPED`（操作なし） | `UNCHANGED` | `FALSE` |
| `EXIF_TZ_RESOLVED_AMBIGUOUS_JSON`, `EXIF_JSON_MATCH`, `EXIF_JSON_MATCH_TZ_EXPLICIT`, `EXIF_JSON_MATCH_TZ_GPS`, `EXIF_JSON_MATCH_TZ_INFERRED`, `EXIF_JSON_POSSIBLE_TZ`, `JSON_TIME_USED`, `JSON_TIME_MTIME_ONLY` | 実施 `DONE` あり → `CHANGED`、予定 `PLANNED` あり → `PLANNED`、他は `UNCHANGED` | `FALSE` |

結果分類は status だけでなく操作実績から決まります。エラーを優先し、それ以外は `DONE` → `PLANNED` → 修正不要 → 未変更の順です。例えば `OK_EXIF` でも JSON 退避が実施／予定なら `CHANGED` / `PLANNED` です。再実行で既に正しければ `NO_CHANGE` / `NOT_NEEDED` になり、不要な ExifTool 書込みはしません。

| CLI 終了コード | 意味 |
| --- | --- |
| 0 | 通常完了。通常モードで曖昧 JSON でも日時解決済みなら 0（従来の 1 から変更） |
| 1 | `AMBIGUOUS_JSON` / `EXIF_JSON_CONFLICT` / `NO_DATE` の要確認あり |
| 2 | `ERROR` / `VERIFY_FAILED` あり |
| 3 | 不正引数・処理前の致命的エラー。report パス不正や上書き未許可を含む。argparse usage error も従来の 2 から 3 に変更 |
| 4 | 処理後の report 保存失敗。写真処理の集計は表示され、再処理しない |

優先順は report 保存失敗 4 → メディアエラー 2 → 要確認 1 → 0。report の事前検証エラーは処理前に 3 です。
