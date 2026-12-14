# agy をレビュー役にする

SKILL.md の 3 で、レビュー役の 1 人に agy（Antigravity CLI。Claude 以外のモデル）が選ばれたときの手順。Agent ツールでは起こせないので、hc で Herdr のターミナルに起こし、`hc send` で頼む。ヘッドレスの `agy -p` は使わない（preferences の決まり）。

ここでは agy のレビュー役を X と書く（A・B・C のうち、起こした順で決まる 1 人）。`<sp>` は scratchpad のフォルダ、`<sha7>` はレビューする SHA の先頭 7 文字。

## 1. clone を作る

agy の sandbox は、worktree の `.git`（元のリポジトリの `.git` を指す）を読めず、許可の画面で止まる。そのため worktree ではなく clone を作る。

```sh
c=<sp>/agy-review-<sha7>-<X>
git clone -q --no-checkout <元のリポジトリ> "$c"
git -C "$c" checkout -q --detach <レビューする SHA>
git -C "$c" rev-parse HEAD    # レビューする SHA と同じか
```

- PR のときは、先に元のリポジトリで `git fetch origin pull/<番号>/head` をしておく（clone は元のリポジトリにあるオブジェクトしか持たない）。
- コミットしていない変更とまだ追加していないファイルは、SKILL.md の 4 の一時の worktree と同じ形で、clone に当てる・写す。
- clone の `origin` は元のリポジトリを指す。差分の基点は `origin/<比べるブランチ>`（元のリポジトリの手元のブランチ）になるので、元のリポジトリで先に `git fetch origin` をしておく。

## 2. 依頼文を置く

[brief.md](brief.md) のとおりに書いた依頼文（3 人に同じ文）を、`$c/review-brief.md` に書く。agy の分だけ、最後に次を足す。

- 準備は済んでいる（今いるフォルダが、レビューする SHA を checkout した clone）。`git checkout` や `git worktree` はしない。
- git が全体の設定を読めずに失敗したら、`GIT_CONFIG_GLOBAL=/dev/null git …` で打つ。
- 試しのファイルは、このフォルダの中に置く。
- 出し方のとおりに書いた結果を、このフォルダの `review-report.md` に書く。書き終えたら「書きました」とだけ答える。

## 3. 起こして頼む

```sh
hc run --bg --name review-<sha7>-<X> --cwd "$c" agy --mode auto --effort high \
  --settings '{"trustedWorkspaces":["'"$c"'"]}'
hc wait review-<sha7>-<X> --timeout 30
hc send review-<sha7>-<X> "review-brief.md を読み、そのとおりにレビューしてください。結果は review-report.md に書き、書き終えたら「書きました」とだけ答えてください。"
```

- `--settings` は、このセッションだけ clone を信頼させる（設定ファイルには保存されない）。フォルダの信頼の確認を出さないため。使い捨ての clone だけを信頼させる。
- `--mode auto` は、編集と安全なコマンドを聞かずに通す。
- Agent ツールの 2 人を起こしたあと、同じメッセージの中でこれを打つ。

## 4. 終わるのを待つ

`hc wait review-<sha7>-<X> --timeout 600` を、`status` が `done` になるまで繰り返す（10 分ごとに戻ってくる）。

- `blocked` になったら、許可の画面が出ている。`hc read review-<sha7>-<X>` で画面を見て、何を許すかを聞かれているかをユーザーに伝える。**Claude は答えない**（フォルダの信頼や許可に、勝手に Yes をしない）。ユーザーが自分で答えるか、止めるかを決める。
- 30 分たっても `done` にならないときは、画面をユーザーに見せて、待つか止めるかを聞く。
- `done` のあと `review-report.md` がなければ、`hc read` で画面の最後を見て、何が起きたかを結果に書く。1 人が返さなかったときと同じく、2 人で進める。

## 5. 結果を読む

`$c/review-report.md` を読み、ほかの 2 人の結果と同じように扱う（SKILL.md の 4〜6）。打ち直しは、clone がまだあるので、その中で打つ（試しのファイルが残っている）。

## 6. 片付ける

SKILL.md の 5 の代わりに、次をする。

1. 試しのファイルを写す。一覧は `git -C "$c" ls-files --others --exclude-standard -z` で読み、SKILL.md の 5 と同じく、ローカルのレビューでは元のリポジトリに同じパスがあるものを除く。そのうえで `review-brief.md` と `review-report.md` も除く。写し先は `review-repro/<sha7>/<X>/`。
2. ターミナルを止めて消す: `hc kill review-<sha7>-<X>`、`hc rm review-<sha7>-<X>`。
3. clone を消す: `rm -rf "$c"`（worktree ではないので `git worktree remove` は要らない。元のリポジトリの `git worktree list` にも出ない）。
