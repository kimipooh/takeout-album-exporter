# Changelog

## v1.4.0 (2026-12-13)

### 追加

- GUI 右上の **Language / 言語** で英語と日本語を切り替えられます。初回は英語で起動し、次回は前回選んだ言語だけを引き継ぎます。
- GUI から変換元のファイルを直接更新できるようになりました。本実行のたびに対象フォルダの絶対パスを表示し、確認を求めます。既定はキャンセルです。
- 起動時は毎回、別のフォルダへの保存とテスト実行が選ばれます。直接更新に切り替えるとテスト実行が再びオンになり、保護対象の `sources/` と重なるフォルダは直接更新できません。

### 変更

- 保存方法に合わせて出力先と上書きの設定を切り替えます。直接更新中は両方とも無効になり、コピーに戻すと入力値が復帰します。
- 日本語の GUI と CLI ヘルプで「テスト実行」に表記を統一し、指定した詳細レポートはテスト実行でも保存されることを明記しました。
- 日英の README とマニュアルで、Google フォトのアルバムを直接ダウンロードした場合と Google Takeout を使う場合の手順を分けました。日時判定は v1.3.0 と共通で、`--move-json` は引き続き CLI 専用です。

### 修正

- CLI と GUI で、ExifTool の書き込み・読み戻しエラーや検証失敗時に、一時バックアップから復元を試みます。`VERIFY_FAILED` を記録し、次のファイルへ進みます。
- 復元にも失敗した場合は `<file>_original` を残し、場所をレポートの該当行と GUI ログに記録します。直接更新時に同名の復旧ファイルがすでにある場合は、メタデータを書き込まず `ERROR`（`Existing recovery file`）を記録します。
- Finder から起動して Homebrew のディレクトリが `PATH` にない場合も、GUI が検出した ExifTool を処理中に呼び出せるようにしました。
- 配布物からローカルのインストール元情報を除外し、公開前のプライバシー検査を追加しました。

## v1.3.0

- 通常モードでは、対応 JSON がなくても埋め込み撮影日時と明示 offset、GPS、または指定 timezone の根拠が揃えば `mtime` を復元。結果を `EXIF_TZ_RESOLVED_NO_JSON` として記録し、埋め込みメタデータと JSON は保持。
- strict モードでは有効なメディア用 JSON との一意対応が日時変更の条件。CLI／GUI の表示と、`NO_JSON` の保留理由を更新。CSV／JSONL の列と終了コードの規則は v1.2.0 と共通。
- 分が範囲外の EXIF offset を無視し、JSON が未対応または曖昧な場合に撮影日時を UTC へ変換できなければ、`CAPTURE_DATETIME_OUT_OF_RANGE` を記録して日時変更を保留。

## v1.2.0

- 通常モードを既定化。JSON が曖昧でも信頼できる既存撮影日時と独立した timezone 根拠から mtime のみ設定。`--strict-json-match` / GUI strict checkbox で v1.1.0 の停止動作を選択可能。JSON なしの動作は v1.3.0 で拡張。
- 曖昧な JSON からの埋め込み metadata 書込み・JSON 移動・sibling 推定への寄与は禁止。低信頼 ModifyDate、強い根拠の矛盾、未解決 timezone、DST 重複・欠落時刻は要確認。
- 新 status `EXIF_TZ_RESOLVED_AMBIGUOUS_JSON`、共通 result / needs_review 集計・根拠・予定／実績列を追加。既存 status・列の順序と意味を保持。CLI は従来サマリの後に results / notes、`-v` は説明・コードを追加。
- GUI の任意保存を Save detailed report（既定 OFF、CSV / JSONL）に整理。共有パス検証、既存 report の確認、`--overwrite-report` と TTY 確認、処理と分離した保存失敗通知。dry-run でも明示 report は保存し、Cancel は確定済み行のみ保存。
- 互換性: 日時解決済みの曖昧ケースは終了 0（以前は 1）。argparse usage error は 2 → 3。report の事前検証・上書き未許可は 3、処理後の保存失敗は新設 4（写真処理結果を保持し再実行しない）。
- 日英 README・利用／設計／リリース文書と AGENTS.md を更新。追加列と全終了コード 0/1/2/3/4 の対応は利用マニュアルに記載。

### 修正

- copy mode で日時を変更しないメディアのコピーに入力の mtime を保持し、詳細 report に出力の実際の mtime を記録する。
- HEIC / 動画などの埋め込み metadata 書き込み非対応形式で、apply が失敗せず予定どおり mtime のみを復元するよう修正。

## v1.1.0 (2026-08-29)

### 追加

- CLI `-v` / `--verbose` による利用者向け説明のファイル単位逐次出力（未指定時の出力と終了コードは不変）
- GUI の既定 ON の Verbose output、cooperative Cancel、処理中の終了確認
- Version・著作者・MIT License・Project URL を表示する About ダイアログ
- macOS 向け Tkinter GUI（`photo-date-restore-gui` / `python -m photo_date_restore.gui`）。copy mode 専用で、dry-run・timezone・出力上書き・監査 report を設定できる
- `Photo Date Restore.app` を再現可能にビルドする PyInstaller の spec。ExifTool は同梱せず外部依存のまま
- GUI へ進行状況を通知するための、pipeline のディレクトリ単位の任意 progress コールバック（CLI の挙動は不変）
- GUI へ読み込み開始を通知する、pipeline のディレクトリ単位の任意 directory_start callback（CLI の挙動は不変）
- 解析フェーズの進捗を通知する、pipeline のディレクトリ単位の任意 analysis_progress コールバック（CLI の挙動は不変）
- GUI 起動時の ExifTool 自動検出（`PATH` → `/opt/homebrew/bin` → `/usr/local/bin` の順。未検出時も GUI は起動し、Start 時に導入手順を案内して停止）
- GUI の入力パスの `~` 展開と、出力先を Finder で開く `Open Output Folder`
- `.app` の bundle version（`CFBundleShortVersionString` / `CFBundleVersion`）と著作権表記を、インストール済み package metadata から設定

### 変更

- audit report の内部 status は保持したまま、verbose 表示だけを利用者向けの説明へ変更
- Cancel 時も確定済みの部分結果を保持し、指定時は監査 report を保存
- ExifTool metadata read をディレクトリ単位の一括読み取りから50件ずつのバッチ読み取りへ変更。判定（TZ_INFERRED 等の sibling offset 推定を含む）は従来通りディレクトリ全体の metadata が揃ってから実行し、結果は変わらない
- GUI へ metadata read の進捗（`Reading metadata:` → `Analyzing:`）を表示する任意の metadata_progress コールバックを追加（CLI の挙動は不変）
- Cancel がバッチ境界でも反応するようになり、大きなディレクトリでの Cancel 待ち時間を短縮
- GUI の progress bar を、metadata read・解析の進捗に応じて indeterminate から determinate へ切り替えるよう変更
- GUI の正常完了・Cancel 完了時の別ウィンドウ（popup）通知を廃止し、メイン画面のログ・status に一本化（エラー時の dialog は維持）

### 修正

- `--version` を単独で指定したときに、必須の `input` と `--output` / `--in-place` を求めるエラーで終了していた問題を修正（他の引数と併用したときの挙動は不変）

### ドキュメント

- `README-ja.md`を日本語正本として新設し、`README.md`をその英訳として整理
- 利用マニュアルと設計書を`docs/ja/`・`docs/en/`へ分離し、旧`docs/design.md`は互換案内として維持
- 実CLIに照合したQuick Start、実データdry-run例、report/status、timezone、in-place、JSON退避、安全な推奨ワークフローを追加
- README と利用マニュアルを利用者向けに整理し、GUI の配布版と CLI の必要ソフトウェアを明確化
- GUI のソースビルドと maintainer 向けリリース手順を別ドキュメントへ分離し、Release ZIP を `release/` フォルダへ配置

## v1.0.0 (2026-08-27)

初版リリース。設計は [`docs/design.md`](docs/design.md) を参照。

### 追加

- `photo-date-restore` CLI（`python -m photo_date_restore` としても実行可能）
- JSON sidecar の逆引き索引によるメディア対応付け（`.json` / `.supplemental-metadata.json` /
  切り詰め / `(n)` 重複 / title 照合 / NFC・NFD 正規化に対応）
- EXIF/XMP と JSON `photoTakenTime` の照合、タイムゾーン差の根拠別判定
  （`EXIF_JSON_MATCH_TZ_EXPLICIT` / `_GPS` / `_INFERRED` / `EXIF_JSON_POSSIBLE_TZ`）
- タイムゾーン未確定時は撮影日時メタデータの書き込みをスキップし `mtime` のみ復元
  （`JSON_TIME_MTIME_ONLY`）。システムローカルタイムゾーンは既定値として使用しない
- JPEG/TIFF/PNG への `write_media_datetime()` による非破壊メタデータ書き込み + 読み戻し検証
- copy mode（既定・推奨）/ in-place mode（明示指定 + `--apply` 必須）
- dry-run 既定、`--apply` で実書き込み
- CSV（UTF-8 BOM 付き）/ JSONL 監査レポート
- idempotency（再実行で `NO_CHANGE` になること）
- `--move-json DIR` による、成功した一意sidecarのみの安全な退避（相対パス保持、dry-run表示、上書き禁止）

### v1.0 のスコープ外（将来機能として設計のみ残置）

- `--json-fallback creation-time`（JSON `creationTime` を撮影日時 fallback として使う機能）
- HEIC / 動画（MP4, MOV 等）へのメタデータ書き込み（`--enable-heic` / `--enable-video`）
- macOS birth time の明示制御
