---
name: review-subagent
description: セルフレビューや敵対的評価、PR のレビューを、文脈を持たないレビュー役 3 人（モデルの違うパネル。Claude のサブエージェントと agy・codex から、セッションで最初に使うときにユーザーに選んでもらう）に、それぞれの worktree か clone の中で頼む。バグの指摘は動かして確かめさせ、依頼した側も打ち直して再現を確かめ、3 人分をまとめて R1, R2 … と番号を付けて見せる。「セルフレビューして」「敵対的評価をして」「PR をレビューして」と頼まれたとき、また code-review / security-review を使う前に、まずこの skill を読む。自分がレビュー役のときは使わない。報告だけで止まり、直さない。直すところまで頼まれたとき（「レビューして直して」）は review-fix を使う。
---

# review-subagent

レビューは、作業しているセッションとは別のエージェントに頼む。同じ文脈を持ったままだと、自分の書いたものを甘く見てしまうからだ。
レビュー役は、モデルの違う 3 人を同時に起こす（モデルが違うと、見つけるバグも違うため）。Claude のレビュー役は Agent ツールで起こすサブエージェントで、`isolation: "worktree"` で自分の worktree の中で動く。agy と codex のレビュー役は hc で Herdr のターミナルに起こし、clone の中で動く（agy は scratchpad、codex は `~/.cache/review-subagent/` の clone）。どれも作業ツリーを汚さずに、試しのファイルを置いたりコマンドを動かしたりできる。
決まったことの経緯は [requirements.md](requirements.md) にある。

## 1. 自分でレビューするか決める

次のどれかなら、サブエージェントに回さず、今のセッションで普通にレビューする（code-review / security-review を頼まれたなら、その skill をそのまま使う）。

- 自分が、この skill で起こされたレビュー役か、review-fix で起こされた確かめ役である。依頼文が「あなたはこの変更のレビュワーです」か「あなたはこの直しの確かめ役です」で始まっていれば当たる。依頼文の全文をファイルで渡されたときは、そのファイルの書き出しで見分ける。レビュー役や確かめ役がさらにレビュー役を起こして終わらなくなるのを防ぐ。
- code-review に `--fix` か `--comment` が付いている（作業ツリーを書き換える、またはユーザーに確かめずに PR に投稿するので、レビュー役には回さない）。

## 2. 何をレビューするか決め、狙いを言い直す

- **ローカルの変更**（作業ツリーやブランチのセルフレビュー）:

  ```sh
  git rev-parse --show-toplevel
  git branch --show-current
  git rev-parse HEAD
  git status --porcelain
  git fetch origin   # 比べる基点（ふつうは origin/main）を新しくする。リモートがなければ飛ばす
  ```

  サブエージェントの worktree は、今の HEAD から作られるとは限らない（Claude Code の設定 `worktree.baseRef` が既定の `fresh` なら、origin の既定のブランチから作られる）。そのため、レビュー役には最初に `git checkout --detach <HEAD の SHA>` をさせる（オブジェクトは元のリポジトリと共通なので、push していないコミットでも checkout できる）。まだコミットしていない変更は、どちらにしても入らない。コミットしていない変更があれば、レビュー役に渡すために、scratchpad などリポジトリの外へ書き出す。

  ```sh
  out=<scratchpad のフォルダ>/review-input
  mkdir -p "$out"
  git diff HEAD --binary > "$out/uncommitted.patch"                  # 追跡しているファイルの変更
  git ls-files --others --exclude-standard -z > "$out/untracked.list"  # まだ追加していないファイルの一覧（NUL 区切り）
  ```

  まだ追加していないファイルは、レビュー役が元のリポジトリから読んでコピーする（パスは一覧のとおり）。`git add -N` などで作業ツリーやインデックスを触らない。

- **PR**: 番号か URL を渡されたとき、PR をレビューしてと頼まれたとき。

  ```sh
  gh pr view <PR 番号> --json number,url,headRefOid,baseRefName,headRepositoryOwner,title,body
  ```

  レビューするのは `headRefOid` の SHA と決めて、依頼に書く。PR が今のリポジトリのものでなければ、ユーザーに聞く。

  続けて、PR のコミットと基点を手元に取ってくる。3 で書いたモデルを数えるときに要る（取ってくる前は、`<基点>..<headRefOid>` が `Invalid revision range` で失敗する。手元の `HEAD` で数えると、別のブランチを数えてしまう）。取ってきたものが `headRefOid` と違えば（あいだに push された）、`gh pr view` からやり直す。

  ```sh
  git fetch origin <baseRefName>
  git fetch origin pull/<PR 番号>/head
  [ "$(git rev-parse FETCH_HEAD)" = <headRefOid> ] && echo ok
  ```

  比べる基点は `origin/<baseRefName>` にする（レビュー役と同じ）。

- **前にレビューした変更をもう一度**と頼まれたときは、前にレビューした SHA と今の差分の `git patch-id --stable` を比べる。同じ（rebase しただけで中身が変わっていない）なら、前の結果がそのまま使えると伝え、起こし直すかを聞く。

- **狙いを言い直す**: ユーザーの言葉・コミットのメッセージ・PR の説明から、この変更が何をするためのものかを 2〜3 行で書く。狙いが分からなければ、ユーザーに聞く。結果の最初にもこの狙いを書く。

## 3. 3 人のモデルを決めて起こす

### モデルを決める（セッションで最初の 1 回だけ聞く）

scratchpad に `review-models.json` があれば、聞かずにその 3 人にする。なければ、AskUserQuestion で 1 回だけ聞き、答えを書いておく（scratchpad はセッションごとなので、セッションが変われば聞き直す。会話が要約されても、ファイルは残る）。

```json
{"reviewers": ["fable high", "opus high", "agy"]}
```

依頼が hc でほかのセッションから届いたとき（`<hc from="...">` の形）も、同じく AskUserQuestion でこのペインのユーザーに聞く。このペインもユーザーが見ているので、聞けば答えが来る。「聞くと依頼元が止まる」と考えて、聞かずにおすすめで始めたり、依頼元のセッションに `hc send` で選ばせたりしない。依頼文にモデルの組が書いてあっても、それで決めずに聞く（書いてあった組は、選択肢に添える）。モデルの質問は、依頼元に送らない。依頼元には、レビューが終わってから 6 のまとめを返す（途中で止まったときの知らせは、herdr-core の決まりどおり返してよい）。

聞くときの選択肢（どれも 3 人。おすすめを先頭に置く）:

1. **fable・opus・agy（おすすめ）**: Claude 2 人と、Claude 以外のモデル 1 人。見落としの傾向がいちばん分かれる。agy は Herdr のターミナルで動き、Agent ツールの 2 人より時間がかかることがある。
2. **pstack-models.md のとおり**: `~/.claude/rules/pstack-models.md` の `interrogate reviewers` の行（今は fable high・opus high・親のモデル）。行やファイルがなければ `fable high, opus high, inherit-parent`。親のモデルが opus なら、opus が 2 人になり、モデルは実質 2 種類。
3. **fable・opus・sonnet**: Claude だけで 3 種類。agy・codex を使わないので速いが、見落としの傾向は似やすい。
4. **fable・agy・codex**: モデルを作った会社が 3 社に分かれる。agy と codex の 2 人が Herdr のターミナルで動くので、いちばん時間がかかる。codex は、その場所（`~/.cache/review-subagent/codex-<x>`）を初めて使うとき、フォルダの信頼の確認で止まり、ユーザーに「Trust」を選んでもらう（次からは出ない。そのかわり、そこにあとから置くリポジトリも信頼される。レビューする中身に `.codex/` があれば、起こす前に止めて聞く）。

`review-models.json` には、選んだものを `["fable high", "opus high", "agy"]`・`["fable high", "opus high", "inherit-parent"]`・`["fable high", "opus high", "sonnet high"]`・`["fable high", "agy", "codex"]` のように書く。ユーザーが「Other」で書いたもの（haiku・agy 2 人など）は、そのとおりにし、effort を言われなければ `high` を付けて書く。おすすめの理由として、親のモデル（今のセッションのモデル）が何かと、それで 2 と 1 がどう違うかを、質問の文に 1 行で書く。

### 実装したモデルを主なレビュー役にしない

実装を Codex や agy に頼んだ変更では、書いたモデルが自分のコミットの主なレビュー役にならないようにする（同じモデルは、自分の見落としを同じように見落とすため。グローバルの CLAUDE.md の「役割の分け方」）。

- 先に、コミットしていない変更を見る（ローカルのレビューのときだけ。PR では見ない）。コミットしていない変更は履歴に出ないので、数えられない。このセッションで Codex や agy に頼んだ変更がまだコミットされていなければ、先に `Assisted-by` を付けてコミットし、2 からやり直す（グローバルの CLAUDE.md のとおり、Codex の分は Claude がコミットする）。誰が書いたか分からない書きかけは、コミットせずにユーザーに聞く。
- 書いたモデルは、コミットの trailer の `Assisted-by:` で分かる（Codex は `Assisted-by: Codex CLI`、agy は `Assisted-by: Antigravity CLI (agy)`）。Claude が代わりにコミットすると、後ろに `Co-Authored-By:` などが続くので、最後の行では見ない。本文の中で触れただけの行を拾わないよう、git に trailer を取り出させる。マージコミットは数えない。

  ```sh
  git log --no-merges --format='%h %s | %(trailers:key=Assisted-by,valueonly,separator=%x2C )' <基点>..<レビューする SHA>
  ```

  レビューする SHA は、ローカルなら `HEAD`、PR なら `headRefOid`（2 で取ってきたもの）。

  git が trailer として取り出すのは、最後の段落だけ。`Assisted-by:` と `Co-Authored-By:` のあいだに空行があると、何も言わずに見落とす。そのため、行の頭に `Assisted-by:` があるコミットも出して比べる。

  ```sh
  git log --no-merges --format=%h --grep='^Assisted-by:' <基点>..<レビューする SHA>
  ```

  ここに出たのに、上で `|` の後ろが空のコミットがあれば、数えずにユーザーに見せて、誰が書いたかを聞く（本文で触れただけの行もここに出るので、決めつけない）。

- 数えるのは `Assisted-by` にあるモデル（Codex・agy）だけ。印のないコミット（Claude や人が書いたもの）は、数に入れない。`Assisted-by` が 1 件もなければ、この節は飛ばす。
- 書いたモデルが 1 つだけで、そのモデルが `review-models.json` の 3 人に入っていれば、そのモデルの枠を全部（agy 2 人なら 2 人とも）外し、Claude のサブエージェントに替える。替えるモデルは、まだ組に入っていないものを fable・opus・sonnet の順で選び、effort は `high` にする。替えるのはこのレビューだけで、`review-models.json` は書き換えない（次のレビューでは、ユーザーが選んだ組に戻す）。替えたことを結果のモデルの表に書く。
- 書いたモデルが 2 つ（途中で Codex から agy に替わった、など）なら、3 人とも変更全体を見せたうえで、それぞれに「自分が書いていないコミット」を重点的に見てもらう。Claude のレビュー役には、`Assisted-by` のあるコミットを重点にする。重点のコミットの一覧（`<短い SHA> <件名>` を 1 行ずつ）だけを、その人の依頼文の「狙い」の下に足す（書いたモデルの名前や、ほかのレビュー役のことは書かない）。重点が全部のコミットになる人には、一覧を足さない。依頼文が人によって違うのは、この一覧だけにする。

### codex の枠が足りないとき

- 上の「実装したモデルを主なレビュー役にしない」で替えたあとの組に codex がいれば、起こす前に Codex の使用量の枠を見る。

  ```sh
  python3 -I ~/.claude/skills/review-subagent/scripts/codex-usage.py   # 「primary 33% 2026-12-21 05:38」の形で、枠ごとに使った割合と戻る時刻
  ```

  記録の最後の `rate_limits` をそのまま読まない。上限に達した直後の行は `limit_id` が `premium` で値が null になり、戻る時刻を過ぎた古い値も残っている。スクリプトは `limit_id` が `codex` の行だけを使い、戻る時刻を過ぎた枠は 0% と出す。何も出なければ（記録がない）、枠は足りているものとして起こす。
- 週の枠（`secondary`）が 85% を超えていたら、聞かずに codex の枠を Claude のサブエージェントに替える（替え方は上と同じ）。
- 5 時間の枠（`primary`）が 85% を超えていたら、3 人とも起こさずに、ユーザーに聞く。選んでもらうのは、「戻る時刻（`resets_at`）まで待つ」か「codex の枠を Claude のサブエージェントに替えて今進める」か。待つなら、下の「後回しにする」のとおりにする。
- 起こしたあとに codex が使用量の上限で止まったら（見分け方は references/codex.md の 4〜5）、待たずに、その枠を Claude のサブエージェントで埋める（ほかの 2 人はもう動いている）。返さなかったものとして 2 人で進める扱いにはしない。
  1. 止まった codex を片付ける。試しのファイルは写さない（写し先の `review-repro/<sha7>/<X>/` は、埋める Claude の分に使う）。`hc kill review-<sha7>-<x>`・`hc rm review-<sha7>-<x>` のあと、`rm -rf "$c" "$c.lock"` で clone とロックを消す（ロックが残ると、次のレビューで codex の場所が使用中になる）。
  2. 埋めるモデルは、上の「実装したモデルを主なレビュー役にしない」の替え方と同じ（まだ組に入っていないものを fable・opus・sonnet の順、effort は `high`）。
  3. 依頼文は、codex の clone 用ではなく、[references/brief.md](references/brief.md) の worktree 用で書き直す。重点の一覧があるときは、Claude のレビュー役の分を使う。呼び名は codex の文字（C など）のまま。
- 替えたこと・埋めたことは、結果のモデルの表に書く。

### 後回しにする（`REVIEW-PENDING.md`）

会話が要約されても忘れないよう、後回しにしたレビューをファイルに残す。同じリポジトリのどれかの worktree にこのファイルがあるあいだ、`guard.py` の `check_review_pending` が、そのリポジトリの PR の作成・ready・マージを全部止める（どの PR かは見ない。後回しにした PR と関係のない PR も止まる）。通すのは、ヘルプ・`gh pr ready --undo`・`gh pr merge --disable-auto` と、宛先がはっきり別のリポジトリのものだけ。

- 置き場所は、レビューする変更の worktree の一番上。PR のレビューで手元にその worktree がなければ、今の作業ツリーの一番上に置く。
- 同じ名前のファイルがあり、1 行目が `# REVIEW-PENDING` でなければ（ユーザーのファイル）、書かずにユーザーに聞く。
- 書く前に、Git に無視させる。無視させないと、再開したときに 2 の未追跡ファイルの一覧に入り、誰が書いたかとほかのレビュー役がレビュー役に渡る。review-fix の書きかけの確かめでも止まり、`git add -A` でコミットにも入る。`info/exclude` は worktree をまたいで共通。

  ```sh
  top=$(git rev-parse --show-toplevel)
  git -C "$top" check-ignore -q REVIEW-PENDING.md || echo /REVIEW-PENDING.md >> "$(git -C "$top" rev-parse --path-format=absolute --git-path info/exclude)"
  ```

- 1 行目は `# REVIEW-PENDING`。そのあとに、1 件を 1 節（`## <PR 番号かブランチ> <レビューする SHA>`）で書く。節には、レビューする範囲・どのコミットを誰が書いたか・枠が戻る時刻・頼むレビュー役を書く。すでにファイルがあれば読み、ほかの件の節は残したまま足す。
- 戻る時刻に、CronCreate で 1 回だけの予約を入れる。予約の文には、ファイルのパスと節の見出しを書く。
- 再開するとき（予約が来た・印を見つけた）は、その節の件について 2 からやり直す。PR なら、`gh pr view` の `headRefOid` が節の SHA と違えば、節の見出しを新しい SHA に書き直してから進める。3 で書いたモデルを数え直し、codex の枠ももう一度見る（まだ足りなければ、新しい戻る時刻で予約を入れ直す）。
- レビューが 6 まで済んだら、その件の節だけを消す。節がなくなったら、ファイルを消す。

### 起こす

- Claude のモデルは、`fable high` なら `model: "fable", effort: "high"` のように渡す。`inherit-parent`・`auto`（親のモデル）なら、`model` も `effort` も付けない。`agy` は、agy の既定のモデルを `--effort high` で使う。`codex` は、codex の既定のモデルを `--no-daemon -c model_reasoning_effort=high` で使う。
- **Claude のレビュー役**は、Agent ツールを `subagent_type: "general-purpose"`、`isolation: "worktree"` で呼ぶ。Claude が 2 人以上なら、1 つのメッセージで並べて呼ぶ。
- **agy のレビュー役**は、Agent ツールでは起こせないので、[references/agy.md](references/agy.md) のとおりに、scratchpad の clone の中で hc から起こす。Agent ツールを呼ぶのと同じメッセージで始める。
- **codex のレビュー役**も同じく、[references/codex.md](references/codex.md) のとおりに、`~/.cache/review-subagent/codex-<x>` の clone の中で hc から起こす。
- どれも、前のレビューの内容を持ち込まないよう、レビューごとに新しく起こす（前のレビュー役に SendMessage で続きを頼まない）。
- 依頼文（`prompt`）は、[references/brief.md](references/brief.md) のとおりに書き、3 人に同じ文を渡す（書いたモデルが 2 つのときに足す重点の一覧だけは、人ごとに違う）。自分の結論や見立て、どのモデルか、ほかにもレビュー役がいることは書かない。
- 3 人を、起こした順にレビュー役 A・B・C と呼ぶ。どれがどのモデルかを控えておく。

起こしたら、3 人が終わるのを待つ。裏で動かしたときは、終わった知らせが届くまで、結果を想像で書かない（agy と codex は知らせが来ないので、references/agy.md の 4 のとおり `hc wait` で待つ）。1 人が何も返さなかった・失敗したときは、2 人で進め、そのことを結果に書く（codex が使用量の上限で止まったときだけは、上の「codex の枠が足りないとき」のとおり Claude で埋める）。

## 4. 打ち直して確かめる

レビュー役の「確かめた」を、そのまま信じない。バグの指摘（must・should・ask）で `確かめ方` のコマンドがあるものは、依頼した側が自分で打ち直す。

- そのレビュー役の worktree が残っていれば、その中で打つ（終わった知らせに場所が付いてくる。片付けはこのあと）。agy と codex のレビュー役は、clone の中で打つ（片付けまで残っている）。
- worktree が消えていれば（何も変えずに終わると自動で消える）、レビューした SHA から一時の worktree を作り、コミットしていない変更とまだ追加していないファイルがあれば入れてから打つ。場所はレビューとレビュー役ごとに分ける（同じ場所に 2 回目を作ると失敗する）。

  ```sh
  rc=<scratchpad のフォルダ>/recheck-<SHA の先頭 7 文字>-<A・B・C>
  git worktree add --detach "$rc" <SHA>
  git -C "$rc" apply <patch のパス>   # コミットしていない変更があったときだけ
  while IFS= read -r -d '' p; do mkdir -p "$rc/$(dirname "$p")"; cp "<元のリポジトリ>/$p" "$rc/$p"; done < <untracked.list のパス>   # まだ追加していないファイルがあったときだけ
  ```

- 結果を、指摘ごとに次のどれかで記録する。
  - **再現した**: レビュー役が書いた結果と同じことが起きた（狙いをどれだけ壊すかはタグが表すので、ここでは見ない）
  - **再現しない**: 打ったが、書かれた結果にならない。何が出たかを書く
  - **打ち直せない**: コマンドがない・外のサービスが要る・時間がかかりすぎる。理由を書く
- 意見の指摘（imo・nit・info・next・good）は打ち直さない。
- ネットワークの外へ何かを送るコマンド（デプロイ、投稿など）が含まれていたら、打たずに「打ち直せない」にする。

## 5. 片付ける

レビュー役の worktree は、作業しているリポジトリの中の `.claude/worktrees/agent-…` に、ブランチ `worktree-agent-…` で作られる。何も変えずに終われば自動で消えるが、パッチを当てた、依存を入れた、PR の SHA に checkout した、などで中身が変わっていると、worktree もブランチも残る。残ると、作業しているリポジトリの `git status` に `?? .claude/` と出て、`git add -A` でコミットに入ってしまう。
そのため、打ち直しが終わったら、依頼した側が Claude のレビュー役の worktree と、4 で作った一時の worktree を、この節のとおりに必ず消す。agy と codex のレビュー役の clone は、[references/agy.md](references/agy.md)・[references/codex.md](references/codex.md) の 6 のとおりに片付ける（試しのファイルの写し先は同じ `review-repro/…/<X>/`）。

消す前に、レビュー役が worktree に置いた試しのファイル（未追跡のもの）を、scratchpad の `review-repro/<レビューした SHA の先頭 7 文字>/<A・B・C>/` に、worktree の中と同じパスで写す。review-fix の確かめ役が、もとの再現スクリプトを打ち直すのに使うため（2026-12-11。写さずに消して、確かめ役に渡せなかった）。結果の最後に、写した場所を書く。終わった知らせ（または Agent ツールの結果）に、worktree の場所とブランチ名が付いてくる。

ローカルのレビューでは、レビュー役は、ユーザーのまだ追加していないファイルを元のリポジトリから写し、コミットしていない変更のパッチも当てている。それらは試しのファイルではなく、直す前のユーザーのファイルなので、写さない。元のリポジトリに同じパスがあるものを除けばよい（写すと、確かめ役が自分の worktree に写したとき、直したファイルが直す前の版に戻る）。PR のレビューでは除かない。

一覧は NUL 区切りで読む（`git status --porcelain` の行は、日本語や空白の入ったパスを引用符で囲むので、そのままでは写せない）。レビュー役が worktree の中に作った試しのリポジトリは `trial/` のようにフォルダで出るので、`cp -R` で丸ごと写す。

```sh
wt=<worktree の場所>; to=<scratchpad のフォルダ>/review-repro/<レビューした SHA の先頭 7 文字>/<A・B・C>
git -C "$wt" ls-files --others --exclude-standard -z | while IFS= read -r -d '' p; do
  p=${p%/}
  [ -e "<元のリポジトリ>/$p" ] && continue   # ローカルのレビューのときだけ。ユーザーのファイルは写さない
  mkdir -p "$to/$(dirname "$p")" && cp -R "$wt/$p" "$to/$p"
done
```

```sh
git worktree remove --force <worktree の場所>     # 3 人分と、一時の recheck
git branch -D <ブランチ名>                          # レビュー役の分
rmdir .claude/worktrees .claude 2>/dev/null       # 空になったら消す（中にほかのものがあれば残る）
git status --short                                # .claude/ が出ていないことを確かめる
```

場所とブランチ名がわからなければ、`git worktree list` で `.claude/worktrees/agent-` の行を探す。自分が起こしたレビュー役のもの以外は消さない。

## 6. まとめて見せる

3 人の指摘を、次の順でまとめる。

1. **同じ原因の指摘は 1 つにする。** いちばん具体的な文面を 1 つ選び、文面は変えない。ほかの人の分は「同じ指摘：B・C」と添える。原因が違うものはまとめない。
2. **番号を振る。** タグの順（must → should → ask → imo → nit → info → next → good）に並べ、同じタグの中はファイルと行の順にして、上から R1, R2, R3 … と振る。番号は、下の 3 つの区分をまたいで通しで振る。
3. **3 つに分けて見せる。**
   - **指摘**: バグの指摘のうち、再現したもの・打ち直せないもの・もともと確かめられなかったもの
   - **再現しなかった指摘**: 打ち直したが、書かれた結果にならなかったもの（何が出たかを添える）
   - **意見**: imo・nit・info・next・good

指摘ごとの出し方:

```
R1 must: <ひとことで何が問題か>（path/to/file.ts:42）
   何が起きるか: …
   直し方: …
   確からしさ: 高（動かして確かめた: <コマンドと結果>）
   打ち直し: 再現した
   見つけた人: A（同じ指摘：C）
```

最後に、次を書く。

- 狙い（2 で言い直したもの）
- この変更が安全である、いちばん大事な事実（3 人が挙げたもの。証明できたかどうか）
- レビューした SHA と、レビュー役 A・B・C のモデルの表。返さなかったレビュー役がいれば、そのこと
- 指摘がなければ、そう書く

そのうえで:

- 指摘の文面・タグ・確からしさは、レビュー役が書いたまま見せる。自分で選んで消したり、書き換えたりしない。自分の意見（同意できない指摘、すでに直っている指摘など）があれば、指摘とは分けて、番号を挙げて書く。
- **どれを直すかは、ユーザーが番号で選ぶ。** 選ばれるまで直さない。
- 番号はレビューごとに R1 から振り直す。同じセッションで 2 回以上レビューしたときは、どのレビューの番号かを書き添える（「2 回目のレビューの R3」）。話し合ってタグが変わっても、番号は変えない（「R2 は should に変更」と書く）。

## 7. PR に投稿するとき

PR へのコメントは外から見える操作で、ユーザーのアカウントで投稿される。必ずユーザーに確かめてから投稿する。

- 投稿するコメントを、タグ付きで見せて、投稿してよいかを確かめる。
- 投稿する本文は、タグ（`must:` など）で始める。**R1 などの番号、確からしさ、打ち直しの結果、見つけた人、依頼の経路は入れない**（PR にはほかのレビューのコメントもあり、番号は意味を持たないため）。
- 投稿する直前に、`gh pr view <番号> --json headRefOid` が、レビューした SHA と同じかを確かめる。違えば（レビューのあいだに push された、など）行番号がずれるので、投稿せずにユーザーに伝える。
- 投稿するときは、レビュー API（`gh api repos/<owner>/<repo>/pulls/<番号>/reviews`）の `commit_id` に、レビューした SHA を渡す。
