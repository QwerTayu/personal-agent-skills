# codex をレビュー役にする

SKILL.md の 3 で、レビュー役の 1 人に codex（OpenAI の Codex CLI）が選ばれたときの手順。agy と同じく、Agent ツールでは起こせないので、hc で Herdr のターミナルに起こし、`hc send` で頼む。ヘッドレスの `codex exec` は使わない（preferences の決まりは agy の `-p` についてだが、同じ考え方で、herdr-core も agent を対話の形で動かすように書いている）。

手順の大部分は [agy.md](agy.md) と同じ。ここには違うところだけを書く。記号（`X`・`<x>`・`<sha7>`・`<元>`）も agy.md と同じ。

## 0. Herdr が動いているかを見る

agy.md の 0 と同じ。

## 1. clone を作る（置き場所だけ違う）

clone は scratchpad ではなく、決まった場所 `~/.cache/review-subagent/codex-<x>` に作る。

```sh
c=~/.cache/review-subagent/codex-<x>
mkdir -p ~/.cache/review-subagent
if mkdir "$c.lock" 2>/dev/null; then
  echo "<scratchpad のフォルダ> $(date '+%F %T')" > "$c.lock/owner"
  rm -rf "$c"    # ロックを取れたのに clone があれば、前のレビューの残りもの
  git clone -q --no-checkout <元> "$c"
else
  echo "使用中: $(cat "$c.lock/owner" 2>/dev/null)"   # 出たら、この先を打たず、下の「使用中のとき」に従う
fi
```

このあとの checkout・`refs/remotes/origin/*` の写し・`.git/info/exclude` と、その下の箇条書き（PR のときの fetch、リモートのないリポジトリ、コミットしていない変更とまだ追加していないファイルの扱い）は、agy.md の 1 と同じ。

- codex は、フォルダを信頼するかを、パスごとに `~/.codex/config.toml`（dotfiles-private へのリンク）に保存する。起動の引数 `-c 'projects."<パス>".trust_level="trusted"'` では確認を飛ばせない（2026-12-14 に試した）。scratchpad のパスはセッションごとに変わるので、scratchpad に作ると、レビューのたびに確認で止まり、消えたパスの記録が dotfiles-private に溜まっていく。決まった場所なら、ユーザーが一度信頼すれば、次からは確認が出ない（同じパスに作り直して確かめた）。
- `<x>` はレビュー役の文字（a・b・c）。SHA を入れない（入れるとパスが毎回変わる）。
- 決まった場所はセッションをまたいで使うので、`$c.lock` を `mkdir` で取ってから clone を作り、6 で clone を消し終えるまで持つ（`mkdir` は、すでにあれば失敗するので、2 つのセッションが同時に取ることはない）。clone を作ってから `hc run` までのあいだや、ターミナルを消してから clone を消すまでのあいだも、ほかのセッションに消されない。
- **使用中のとき**（`mkdir` に失敗した）: `$c.lock/owner` の持ち主（scratchpad のフォルダと取った時刻）が、ほかのセッションのものなら使用中。clone もロックも消さない。持ち主のセッションが落ちて残ったロックに見えても、Claude は消さずに、次のどちらにするかをユーザーに聞く。
  - 持ち主がもう動いていないとユーザーが決めたら、`rm -rf "$c" "$c.lock"` のあと、上のブロックを打ち直す。
  - 別の場所を使うなら、clone のパスとターミナルの名前の末尾だけを変える（`codex-c2`・`review-<sha7>-c2` のように）。レビュー役の呼び名と、6 の試しのファイルの写し先（`review-repro/<sha7>/<X>/`）は元の文字（C）のままにする。初めてのパスなので、3 で信頼の確認が出る。

## 2. 依頼文を置く

agy.md の 2 と同じ（「対象と準備」を差し替え、最後に「review-report.md に書く」を足す）。codex の sandbox（`workspace-write`）は、agy と違うところがある。ネットワークには出られないが、clone の外も読める（ホームのファイルも聞かずに読む）。書けるのは clone の中と、`/tmp`（scratchpad を含む）・`$TMPDIR`。clone の `.git` には書けないので、clone の中で `git checkout`・`git commit`・`git stash` はできない（試しのリポジトリを clone の中に `git init` で作ることはできる）。そのため、依頼文の「試しのファイルは、このフォルダの中に置く」は sandbox では守られていない。`/tmp` に置かれたものは 6 の写しに入らない（PR #11 のレビューの R6。`codex sandbox` で確かめた）。

## 3. 起こして頼む

起こす前に、レビューする中身に codex の設定がないかを見る。

```sh
[ -e "$c/.codex" ] && ls -la "$c/.codex"   # 何か出たら、起こさずにユーザーに聞く
```

信頼したパスでは、codex は clone の中の `.codex/config.toml`（MCP サーバーなど）を確認なしで読み、有効にする。決まった場所はレビューのたびに中身が変わるので、一度の信頼が、あとから置く他人の PR の設定にも及ぶ（PR #11 のレビューの R4）。`.codex/` があれば、中身をユーザーに見せ、codex で続けるか、codex を外してほかのレビュー役で進めるかを聞く。

```sh
hc run --bg --name review-<sha7>-<x> --cwd "$c" codex --no-daemon -C "$c" -s workspace-write -a never \
  -c model_reasoning_effort=high
hc wait review-<sha7>-<x> --timeout 30
hc get review-<sha7>-<x>    # status.state と records を見る
```

- `-s workspace-write` で書けるのは、clone の中と `/tmp`・`$TMPDIR`（2 の注意のとおり）。`-a never` は、コマンドの許可を聞かない（sandbox の外に出るコマンドは失敗する）。
- `--no-daemon` は必ず付ける。付けないと、codex のコマンドが共有のサーバー（hc の外）で動き、`hc kill` で止まらない（herdr-core の決まり）。今は `-c` を付けると共有のサーバーを使わない embedded mode になり、画面の下に「1 warning」と出るが、`-c` は codex 0.177.4 で非推奨なので、この副作用に頼らない（PR #11 のレビューの R7）。`--no-daemon` を付けると warning は出ず、画面の下に `high` と出る（2026-12-14 に確かめた）。
- **初めてのパスでは、フォルダの信頼の確認で止まる**。`hc get` の `records` に `"startup/trust": {"state": "blocked"}` が出る。Claude は答えない。ユーザーに、Herdr のターミナル `review-<sha7>-<x>` で「1. Trust and continue」を選んでもらう。そのとき、信頼する先は `~/.cache/review-subagent/codex-<x>` だけで、次からこのパスでは確認が出ないこと、このパスにあとから置くリポジトリ（他人の PR を含む）も信頼することになること（`.codex/` があれば、起こす前に Claude が止めて聞く）を添える。答えてもらったら、`hc wait review-<sha7>-<x> --timeout 30` で `idle` になったかを見てから送る。
- agy.md の 3 は、起こしてから送るまでを 1 つの `run_in_background` で打つ形だが、codex は信頼の確認を挟むことがあるので分ける。`hc run` から `hc get` までは前で打ち、確認がないこと（ユーザーが答えたこと）を見てから、次の `hc send --wait` を `run_in_background` で打つ（PR #11 のレビューの R8）。
- 送る前に、`hc get` の `records` に `blocked` がないことを必ず見る。信頼の確認が出ている間、ルートの `status` は `null` で、`--if idle` の send は `status_mismatch`（`nothing was typed`）で断られた（2026-12-14 に確かめた）。それでも、送る前に見ておけば、codex の版が変わってルートが `idle` になっても、依頼文が確認の画面に貼られて「Trust」が選ばれることはない（PR #11 のレビューの R10）。

```sh
hc send review-<sha7>-<x> --if idle --wait --timeout 590 \
  "review-brief.md を読み、そのとおりにレビューしてください。結果は review-report.md に書き、書き終えたら「書きました」とだけ答えてください。"
```

## 4〜5. 待つ・結果を読む

agy.md の 4・5 と同じ。ただし、使用量の上限で止まったときは、返さなかったものとはせず、SKILL.md の 3 の「codex の枠が足りないとき」のとおり Claude のサブエージェントで埋める。

上限で止まった codex は、落ちずにターンを終えて入力待ちに戻るので、status は `error` ではなく `done` になる（会話の記録では、ターンの終わりの `task_complete` に `"codex_error_info":"usage_limit_exceeded"` と「You’ve hit your usage limit」が入る。2026-12-21 に確かめた）。そのため、`done` なのに `review-report.md` がないときは、返さなかったものとする前に、画面の最後を見る。

```sh
hc read review-<sha7>-<x> --lines 40 | grep -i 'usage limit'
```

出れば上限で止まったものとして、SKILL.md の 3 の「codex の枠が足りないとき」に従う。出なければ、agy.md の 4 のとおり返さなかったものとする。

## 6. 片付ける

agy.md の 6 と同じ（試しのファイルを `review-repro/<sha7>/<X>/` に写す、`hc kill`・`hc rm`）。clone は、最後に `rm -rf "$c" "$c.lock"` でロックと一緒に消す（clone を消し終えてからロックを返す）。clone は消すが、信頼の記録は `~/.codex/config.toml` に残しておく（次のレビューで、同じパスを確認なしで使うため）。
