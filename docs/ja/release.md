# リリース手順

英語: [../en/release.md](../en/release.md)

この文書は maintainer 向けです。一般利用者は [usage.md](usage.md) を参照してください。

## 配布 ZIP の作成と検証

`dist/` は PyInstaller の生成物、`release/` は配布 ZIP の置き場であり、いずれも Git 管理対象外です。`dist/Photo Date Restore.app` から macOS の `ditto` で ZIP を作成します。`zip` コマンドは拡張属性を落とすことがあるため使いません。

```bash
ditto -c -k --sequesterRsrc --keepParent \
  "dist/Photo Date Restore.app" \
  "release/Photo-Date-Restore-v1.3.0-macOS-Apple-Silicon.zip"
```

展開して `.app` が起動することを確認します。

```bash
verify_dir=$(mktemp -d "${TMPDIR:-/tmp}/photo-date-restore-test.XXXXXX")
ditto -x -k \
  "release/Photo-Date-Restore-v1.3.0-macOS-Apple-Silicon.zip" \
  "$verify_dir"
```

ZIP と展開先の全階層を確認します。下の 1 番目と 3 番目の確認コマンドは、`.DS_Store` と `._.DS_Store` がなければ出力しません。2 番目と 4 番目の確認コマンドが列挙する `__MACOSX` と `._*` の項目も確認します。

```bash
archive="release/Photo-Date-Restore-v1.3.0-macOS-Apple-Silicon.zip"
zipinfo -1 "$archive" | grep -E '(^|/)(\._)?\.DS_Store$'
zipinfo -1 "$archive" | grep -E '(^|/)(__MACOSX(/|$)|\._[^/]+)'
find "$verify_dir" \( -name .DS_Store -o -name ._.DS_Store \)
find "$verify_dir" \( -name __MACOSX -o -name '._*' \)
```

`ditto -c` には除外オプションがありません。`.DS_Store` や対応する `._.DS_Store` が見つかった場合は、生成物の `dist/Photo Date Restore.app` 内にある `.DS_Store` を削除して ZIP を作り直し、空の展開先で再確認します。ソース側のファイルは削除しません。

SHA-256 を主たる整合性確認値、MD5 を補助的な照合値として算出し、GitHub Release の説明へ記載します。

```bash
shasum -a 256 "release/Photo-Date-Restore-v1.3.0-macOS-Apple-Silicon.zip"
md5 "release/Photo-Date-Restore-v1.3.0-macOS-Apple-Silicon.zip"
```

ハッシュ値はビルドごとに変わるため、README や利用マニュアルへは埋め込みません。Apple Silicon（arm64）向け配布物は unsigned / not notarized であり、GitHub Release へ手動で添付します。

## リリース前の手動 GUI テスト

- GUI を起動でき、Input / Output folder を選択できる
- dry-run、既定 ON の Verbose output、timezone、出力上書き、監査 report の各切替を確認できる
- dry-run でも Verbose output が処理ファイルごとに説明を表示し、内部 status は report に残る
- 大きめのディレクトリで `Reading metadata:` から `Analyzing:` への進捗が表示される
- Cancel が次のバッチ境界または現在のファイルの完了後に安全に停止し、部分結果と report を保持する
- 正常完了・Cancel 完了時に別ウィンドウ（popup）が出ない
- strict checkbox（既定 OFF）と起動ログの `JSON match mode: normal|strict` を確認する
- `Save detailed report`（既定 OFF、CSV / JSONL）で dry-run の report 保存、既存 report の確認（No なら開始しない）、不正パスの開始前拒否を確認する
- report 保存失敗が写真処理結果と分離され、成功した処理を再実行しないことを確認する
- About で Version、著作者、MIT License、Project URL を確認できる
- ExifTool の有無それぞれで、パス表示または明確な導入案内を確認できる
- dry-run で出力メディアを作成せず、apply で copy mode の出力を確認できる
- 不正な入力後も再試行でき、成功後は `Open Output Folder` が Finder を開く
