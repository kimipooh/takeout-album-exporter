# リリース手順

英語: [../en/release.md](../en/release.md)

この文書は maintainer 向けです。一般利用者は [usage.md](usage.md) を参照してください。

## 配布 ZIP の作成と検証

[ビルド手順](development.md)でパッケージ情報を更新し、正式版 `1.4.0` をビルドします。試験用の ZIP は配布物と分けて保管してください。

`dist/` は PyInstaller の生成物、`release/` は配布 ZIP の置き場であり、いずれも Git 管理対象外です。`dist/Photo Date Restore.app` から macOS の `ditto` で ZIP を作成します。`zip` コマンドは拡張属性を落とすことがあるため使いません。

```bash
ditto -c -k --sequesterRsrc --keepParent \
  "dist/Photo Date Restore.app" \
  "release/Photo-Date-Restore-v1.4.0-macOS-Apple-Silicon.zip"
```

展開して `.app` が起動することを確認します。

```bash
verify_dir=$(mktemp -d "${TMPDIR:-/tmp}/photo-date-restore-test.XXXXXX")
ditto -x -k \
  "release/Photo-Date-Restore-v1.4.0-macOS-Apple-Silicon.zip" \
  "$verify_dir"
app="$verify_dir/Photo Date Restore.app"
plutil -extract CFBundleShortVersionString raw "$app/Contents/Info.plist"
plutil -extract CFBundleVersion raw "$app/Contents/Info.plist"
codesign --verify --deep --strict "$app"
codesign -dv --verbose=4 "$app"
file "$app/Contents/MacOS/Photo Date Restore"
```

両方のバージョンが `1.4.0`、署名が ad-hoc、実行ファイルが arm64 であることを確認します。展開したアプリを起動し、About の表示も `1.4.0` と一致することを確認してください。

ZIP と展開先の全階層を確認します。下の 1 番目と 3 番目の確認コマンドは、`.DS_Store` と `._.DS_Store` がなければ出力しません。2 番目と 4 番目の確認コマンドが列挙する `__MACOSX` と `._*` の項目も確認します。

```bash
archive="release/Photo-Date-Restore-v1.4.0-macOS-Apple-Silicon.zip"
zipinfo -1 "$archive" | grep -E '(^|/)(\._)?\.DS_Store$'
zipinfo -1 "$archive" | grep -E '(^|/)(__MACOSX(/|$)|\._[^/]+)'
find "$verify_dir" \( -name .DS_Store -o -name ._.DS_Store \)
find "$verify_dir" \( -name __MACOSX -o -name '._*' \)
```

`ditto -c` には除外オプションがありません。`.DS_Store` や対応する `._.DS_Store` が見つかった場合は、生成物の `dist/Photo Date Restore.app` 内にある `.DS_Store` を削除して ZIP を作り直し、空の展開先で再確認します。ソース側のファイルは削除しません。

SHA-256 を主たる整合性確認値、MD5 を補助的な照合値として算出し、GitHub Release の説明へ記載します。

```bash
shasum -a 256 "release/Photo-Date-Restore-v1.4.0-macOS-Apple-Silicon.zip"
md5 "release/Photo-Date-Restore-v1.4.0-macOS-Apple-Silicon.zip"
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
