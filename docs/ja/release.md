# リリース手順

英語: [../en/release.md](../en/release.md)

この文書は maintainer 向けです。一般利用者は [usage.md](usage.md) を参照してください。

## 配布前の必須プライバシー検査

正式版・試験版とも[隔離ビルド手順](development.md)で生成直後のアプリを検査し、同じシェルで ZIP と新しい空のディレクトリに展開したアプリを順に検査します。**いずれかが失敗、未実施、判定不能なら公開禁止です。** 毎回新しい作業先を使い、試験版は別名にしてください。拡張属性とリンクを保つため macOS の `ditto` を使います。

```bash
archive="$work/Photo-Date-Restore-v1.4.0-macOS-Apple-Silicon.zip"
check="$work/src/scripts/check_release_privacy.py"
ditto -c -k --sequesterRsrc --keepParent "$built" "$archive"
"$py" "$check" "$archive"
verify_dir=$(mktemp -d "$work/verify.XXXXXX")
ditto -x -k "$archive" "$verify_dir"
app="$verify_dir/Photo Date Restore.app"
"$py" "$check" "$app"
```

### 結果の読み方

- 終了コードは 0 がエラーなし（警告は要確認）、1 が公開を阻止する ERROR、2 が検査失敗です。2 が 1 に優先します。集計で ZIP、PKG、PYZ が各 1 件以上開かれたことを確認してください。欠けていれば原因を調べ、再ビルドして全検査をやり直します。
- `target#1!ZIP#6/…!PKG#2/…` は引数の順番と各コンテナでの 1 始まりの項目番号です。アプリ内は名前順の深さ優先です。`*` と山括弧は伏せ字です。同じ項目の同一ルールは 1 件と数えます。実名や生のパスは公開ログ、文書、テストに残しません。
- ホームパスと取得可能な Git のメールは全体で検査します。メール取得失敗は INFO です。公開著作者名の誤検出を避けるため、ログイン名単独は無視し、パス要素なら ERROR とします。`--sensitive TERM` は繰り返し指定できます。実際の追加語は履歴に残さず、リポジトリ外の非公開 UTF-8 ファイルに 1 行 1 語で保存し、全検査で `--sensitive-file PATH` を指定してください。
- ERROR は自パッケージまたはローカル由来の `direct_url.json`、editable の痕跡、ファイル URL、ホーム・一時・同期先パス、機密語、ローカルパス内のメール、認証情報、絶対リンク・外部に出るリンク、開発用ファイルです。`.git`、`.codex`、`.claude`、`tests`、`sources`、egg-info、`pyvenv.cfg`、`.DS_Store`、`.env*` などは配布に不要です。
- `FILE_URL` は `file:/path`、`file:///path`、ホスト名を含む `file://host/share` などを ERROR とします。パスの先頭には URL に使える ASCII 文字（空白・引用符・山括弧を除く）か、正しい UTF-8 のマルチバイト文字が必要です。スキーム単独や `file:// scheme is supported` のような説明文は対象外です。
- WARNING はその他のメール（依存ライブラリの著作者など）、第三者の非ローカル URL メタデータ、`__MACOSX`・`._*`（拡張属性。中身も検査）、既知の Tk `fileicon.tcl` の画像出力先です。最後の例外は上流ファイル全体の SHA-256 が一致した場合だけです。

### 検査範囲と限界

標準ライブラリの検査ツールはローカルで作った配布物を読み取り専用で調べます。名前、リンク先、内容、入れ子 ZIP、PyInstaller の PKG と PYZ をメモリ上で検査します。バイトコードのファイル名も文字列として照合します。UTF-8、パーセント符号化、JSON エスケープ、一部の UTF-16LE が対象です。画像内の文字、未知の圧縮形式、難読化、パターン外の情報、展開後の拡張属性すべてを検出できる保証はありません。信頼できない外部アーカイブには使わないでください。

## 展開後の確認

```bash
plutil -extract CFBundleShortVersionString raw "$app/Contents/Info.plist"
plutil -extract CFBundleVersion raw "$app/Contents/Info.plist"
codesign --verify --deep --strict "$app"
codesign -dv --verbose=4 "$app"
file "$app/Contents/MacOS/Photo Date Restore"
```

両方のバージョンが `1.4.0`、署名が ad-hoc、実行ファイルが arm64 であることを確認します。展開したアプリを起動し、About の表示も `1.4.0` と一致することを確認してください。

検証を終えた ZIP だけを正式版は `release/`、試験版は `release/test/` に保管します。既存の配布物を上書きせず、検証完了まで作業先を保持します。`release/` と `dist/` は Git 管理外です。

SHA-256 を主たる整合性確認値、MD5 を補助的な照合値として算出し、GitHub Release の説明へ記載します。

```bash
shasum -a 256 "$archive"
md5 "$archive"
```

ハッシュ値はビルドごとに変わるため、README や利用マニュアルへは埋め込みません。Apple Silicon（arm64）向け配布物は ad-hoc 署名で Apple の公証を受けておらず、GitHub Release へ手動で添付します。

## リリース前の手動 GUI テスト

復元可能なバックアップとテスト用の作業コピーを用意し、次の操作を日英両方で確認します。

- 初回は英語。右上の `Language / 言語` で `日本語` を選び、入力値・ログ・直前の結果を保って表示が切り替わること、再起動時は言語だけが引き継がれることを確認する
- 起動時はコピーとテスト実行が有効。出力先の同名ファイルを上書きしても変換元は変わらず、変換元と同じ出力先は拒否される
- 直接更新を選ぶとテスト実行が再び有効になり、コピーを作らない旨が表示される。出力先と上書きは無効になり、コピーに戻すと入力値が復帰する
- 直接更新を選んでも、テスト実行では更新確認が出ない。変更を反映するときは毎回一度だけ確認し、日本語の長い絶対パスを最後まで読める。既定のキャンセル、Return、Esc、閉じる操作で処理もレポート保存も始まらない
- 既存レポートの上書き確認は別に出る。開始の連打で二重実行せず、処理中は言語と保存方法を切り替えられない
- Google フォトの直接ダウンロード相当の JSON なしの写真は、信頼できる撮影日時と時差が揃えば通常モードで更新日時だけを変更する。Takeout 相当の一意対応ではタイムゾーンの根拠があれば欠落日時を補う。JSON はそのまま残り、`--move-json` は CLI 専用
- 直接更新を途中でキャンセルしたときは処理済みの変更が残る旨と確定行だけのレポートを確認する。完了後は「変換元フォルダを開く」で実行時の変換元が開く
- GUI を起動でき、Input / Output folder を選択できる
- テスト実行、既定 ON の Verbose output、timezone、出力上書き、監査 report の各切替を確認できる
- テスト実行でも Verbose output が処理ファイルごとに説明を表示し、内部 status は report に残る
- 大きめのディレクトリで `Reading metadata:` から `Analyzing metadata:` への進捗が表示される
- Cancel が次のバッチ境界または現在のファイルの完了後に安全に停止し、部分結果と report を保持する
- 正常完了・Cancel 完了時に別ウィンドウ（popup）が出ない
- strict checkbox（既定 OFF）と起動ログの `JSON match mode: normal|strict` を確認する
- `Save detailed report`（既定 OFF、CSV / JSONL）でテスト実行時のレポート保存、既存 report の確認（No なら開始しない）、不正パスの開始前拒否を確認する
- report 保存失敗が写真処理結果と分離され、成功した処理を再実行しないことを確認する
- About で Version、著作者、MIT License、Project URL を確認できる
- ExifTool の有無それぞれで、パス表示または明確な導入案内を確認できる
- テスト実行では出力メディアが作成されず、コピーを選んで変更を反映すると出力が作成される
- 不正な入力後も再試行でき、成功後は `Open Output Folder` が Finder を開く
