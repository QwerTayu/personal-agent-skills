# agy をレビュー役にする

SKILL.md の 3 で、レビュー役の 1 人に agy（Antigravity CLI。Claude 以外のモデル）が選ばれたときの手順。Agent ツールでは起こせないので、hc で Herdr のターミナルに起こし、`hc send` で頼む。ヘッドレスの `agy -p` は使わない（preferences の決まり）。

ここでは agy のレビュー役を X と書く（A・B・C のうち、起こした順で決まる 1 人）。`<x>` はその小文字（hc のターミナルの名前に使えるのは a-z・0-9・`-`・`_` だけ）。`<sp>` は scratchpad のフォルダ、`<sha7>` はレビューする SHA の先頭 7 文字、`<元>` は元のリポジトリ。

## 0. Herdr が動いているかを見る

```sh
ps -axo command | grep -q '[h]erdr-core hold' && echo ok
```

ok が出なければ、hc を打たない（Claude の中から hc が core を起こすと、Claude の環境変数を持った core になり、アプリで開く Claude の会話が保存されなくなる）。ユーザーに Herdr アプリを開いてもらうか、agy の代わりに Claude のモデルにするかを聞く。

## 1. clone を作る

agy の sandbox は、worktree の `.git`（元のリポジトリの `.git` を指す）を読めず、許可の画面で止まる。そのため worktree ではなく clone を作る。

```sh
c=<sp>/agy-review-<sha7>-<x>
git clone -q --no-checkout <元> "$c"
git -C "$c" checkout -q --detach <レビューする SHA>
git -C "$c" rev-parse HEAD    # レビューする SHA と同じか
# 比べる基点を元のリポジトリと同じにする（clone の origin/* は、元のリポジトリの手元のブランチを写したもので、古いことがある）
git -C <元> remote | grep -qx origin && git -C "$c" fetch -q <元> '+refs/remotes/origin/*:refs/remotes/origin/*'
# 依頼文・結果・PR のコメントを、git status と未追跡の一覧に出さない
printf '%s\n' /review-brief.md /review-report.md /pr-comments.json >> "$c/.git/info/exclude"
```

- 先に、元のリポジトリで `git fetch origin` をしておく。PR のときは、`git fetch origin pull/<番号>/head` と `git fetch origin <baseRefName>` もしておく（clone は元のリポジトリにあるオブジェクトと参照しか持たず、clone の中からは GitHub に届かない）。
- リモートのないリポジトリでは、比べるブランチを `git -C "$c" fetch -q <元> '+refs/heads/<比べるブランチ>:refs/heads/<比べるブランチ>'` で写す。
- コミットしていない変更とまだ追加していないファイルは、SKILL.md の 4 の一時の worktree と同じ形で、clone に当てる・写す。

## 2. 依頼文を置く

[brief.md](brief.md) のとおりに書いた依頼文（3 人に同じ文。重点の一覧だけは agy の分）を、`$c/review-brief.md` に書く。ただし agy の分は、次の 2 か所を変える。

- **「対象と準備」は差し替える**。brief.md の準備（`git checkout`・`git apply`・元のリポジトリからのコピー・`git fetch`・`gh api`）は、親が 1 で済ませてある。agy の sandbox は clone の外を読めず、ネットワークにも出られないので、そのまま書くと失敗する。代わりに次を書く。
  - 準備は済んでいる。今いるフォルダが、レビューする SHA を checkout し、コミットしていない変更も当てた clone。`git checkout`・`git worktree`・`git apply`・`git fetch`・元のリポジトリからのコピー・`gh` はしない。
  - 見る差分（`git diff origin/<比べるブランチ>...HEAD`。リモートがなければ `<比べるブランチ>...HEAD`）。ローカルのレビューでコミットしていない変更を当てたときは、`git diff HEAD` も見る。まだ追加していないファイルを写したときは、そのパスの一覧も書き、1 つずつ読むように書く（`git diff` には出ないため）。
  - PR のときは、すでに出ている指摘は `pr-comments.json` にある（親が `gh api --paginate` の 2 つを打って、結果を 1 つのファイルにして置く）。ここにある指摘は出さない。
  - git が全体の設定を読めずに失敗したら、`GIT_CONFIG_GLOBAL=/dev/null git …` で打つ。
  - 試しのファイルは、このフォルダの中に置く。確かめ方も、このフォルダの中で打てる形で書く。
- **最後に足す**: 出し方のとおりに書いた結果を、このフォルダの `review-report.md` に書く。書き終えたら「書きました」とだけ答える。

## 3. 起こして頼む

```sh
hc run --bg --name review-<sha7>-<x> --cwd "$c" agy --mode auto --effort high \
  --settings '{"trustedWorkspaces":["'"$c"'"]}'
hc wait review-<sha7>-<x> --timeout 30        # 起動を待つ。status が idle になったか見る
hc send review-<sha7>-<x> --if idle --wait --timeout 590 \
  "review-brief.md を読み、そのとおりにレビューしてください。結果は review-report.md に書き、書き終えたら「書きました」とだけ答えてください。"
```

- `--settings` は、このセッションだけ clone を信頼させる（設定ファイルには保存されない）。フォルダの信頼の確認を出さないため。使い捨ての clone だけを信頼させる。
- `--mode auto` は、編集と安全なコマンドを聞かずに通す。
- 起動の `hc wait` で `idle` にならなければ（30 秒で起動しきらない、`blocked` になったなど）、送らずに 4 の分け方に従う。`--if idle` は、待っているときだけ送る。
- Agent ツールのレビュー役を起こしたあと、同じメッセージの中でこれを打つ（Bash の `run_in_background` で打つと、Agent ツールの分と並んで待てる）。

## 4. 終わるのを待つ

`hc send --wait` と `hc wait` が返す JSON の `status`（`"status":"done"` のような文字列）で分ける。`hc get review-<sha7>-<x>` で見るときは、形が違い、`status.state` が同じ値で、上の段の `state` が `live`・`finished`（ターミナルが生きているか）になる。hc で起こしたレビュー役（agy・codex）が 2 人以上いるときは、`hc wait --children any` でまとめて待ち、戻るたびに 1 人ずつ見る。

| status・state | すること |
|---|---|
| `working`（`--timeout` で戻っただけ） | `hc wait review-<sha7>-<x> --timeout 590` で待ち直す。30 分たっても終わらなければ、画面をユーザーに見せて、待つか止めるかを聞く |
| `done` | 5 へ進む |
| `blocked` | 許可の画面が出ている。`hc read` で画面を見て、何を許すかを聞かれているかをユーザーに伝える。**Claude は答えない**（フォルダの信頼や許可に、勝手に Yes をしない）。ユーザーが自分で答えるか、止めるかを決める |
| `error`、または state が `finished`（agy が落ちた） | `hc read` で画面の最後を見て、何が起きたかを結果に書く。そのレビュー役は返さなかったものとして、残りのレビュー役で進め、6 で片付ける |

`done` のあと `review-report.md` がないときも、返さなかったものとして同じく扱う。

## 5. 結果を読む

`$c/review-report.md` を読み、ほかのレビュー役の結果と同じように扱う（SKILL.md の 4〜6）。打ち直しは、clone がまだあるので、その中で打つ（試しのファイルが残っている）。

## 6. 片付ける

SKILL.md の 5 の代わりに、次をする。

1. 試しのファイルを写す。一覧は `git -C "$c" ls-files --others --exclude-standard -z` で読む（`review-brief.md`・`review-report.md`・`pr-comments.json` は 1 で除いてあるので出ない）。SKILL.md の 5 と同じく、ローカルのレビューでは元のリポジトリに同じパスがあるものを除く。写し先は `review-repro/<sha7>/<X>/`。
2. ターミナルを止めて消す: `hc kill review-<sha7>-<x>`、`hc rm review-<sha7>-<x>`。
3. clone を消す: `rm -rf "$c"`（worktree ではないので `git worktree remove` は要らない。元のリポジトリの `git worktree list` にも出ない）。
