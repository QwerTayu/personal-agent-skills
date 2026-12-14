# codex をレビュー役にする

SKILL.md の 3 で、レビュー役の 1 人に codex（OpenAI の Codex CLI）が選ばれたときの手順。agy と同じく、Agent ツールでは起こせないので、hc で Herdr のターミナルに起こし、`hc send` で頼む。ヘッドレスの `codex exec` は使わない（agy の `-p` と同じく、preferences の決まり）。

手順の大部分は [agy.md](agy.md) と同じ。ここには違うところだけを書く。記号（`X`・`<x>`・`<sha7>`・`<元>`）も agy.md と同じ。

## 0. Herdr が動いているかを見る

agy.md の 0 と同じ。

## 1. clone を作る（置き場所だけ違う）

clone は scratchpad ではなく、決まった場所 `~/.cache/review-subagent/codex-<x>` に作る。

```sh
c=~/.cache/review-subagent/codex-<x>
[ -e "$c" ] && echo "使用中か残りもの: $c"   # 出たら、下の「すでにあるとき」に従う
mkdir -p ~/.cache/review-subagent
git clone -q --no-checkout <元> "$c"
```

このあとの checkout・`refs/remotes/origin/*` の写し・`.git/info/exclude` は、agy.md の 1 と同じ。

- codex は、フォルダを信頼するかを、パスごとに `~/.codex/config.toml`（dotfiles-private へのリンク）に保存する。起動の引数 `-c 'projects."<パス>".trust_level="trusted"'` では確認を飛ばせない（2026-12-14 に試した）。scratchpad のパスはセッションごとに変わるので、scratchpad に作ると、レビューのたびに確認で止まり、消えたパスの記録が dotfiles-private に溜まっていく。決まった場所なら、ユーザーが一度信頼すれば、次からは確認が出ない（同じパスに作り直して確かめた）。
- `<x>` はレビュー役の文字（a・b・c）。SHA を入れない（入れるとパスが毎回変わる）。
- **すでにあるとき**: `hc ls` に、cwd がこの clone のターミナルがあれば、ほかのセッションがレビューに使っている。消さずに、別の文字（codex を c で使っているなら `codex-d` など）にするかをユーザーに聞く。そういうターミナルがなければ、前のレビューの残りものなので、`rm -rf "$c"` してから作る。

## 2. 依頼文を置く

agy.md の 2 と同じ（「対象と準備」を差し替え、最後に「review-report.md に書く」を足す）。codex の sandbox（`workspace-write`）も、clone の外に書けず、ネットワークにも出られない。

## 3. 起こして頼む

```sh
hc run --bg --name review-<sha7>-<x> --cwd "$c" codex -C "$c" -s workspace-write -a never \
  -c model_reasoning_effort=high
hc wait review-<sha7>-<x> --timeout 30
hc get review-<sha7>-<x>    # status.state と records を見る
```

- `-s workspace-write` は clone の中だけ書ける。`-a never` は、コマンドの許可を聞かない（sandbox の外に出るコマンドは失敗する）。
- `-c` を付けると、画面の下に「1 warning」と出る（共有のサーバーを使わず、embedded mode で動くという知らせ）。レビューには差し支えない。
- **初めてのパスでは、フォルダの信頼の確認で止まる**。`hc get` の `records` に `"startup/trust": {"state": "blocked"}` が出る。Claude は答えない。ユーザーに、Herdr のターミナル `review-<sha7>-<x>` で「1. Trust and continue」を選んでもらう。そのとき、信頼する先は `~/.cache/review-subagent/codex-<x>` だけで、次からこのパスでは確認が出ないことを添える。答えてもらったら、`hc wait review-<sha7>-<x> --timeout 30` で `idle` になったかを見てから送る。
- 送るのは agy.md の 3 と同じ。

```sh
hc send review-<sha7>-<x> --if idle --wait --timeout 590 \
  "review-brief.md を読み、そのとおりにレビューしてください。結果は review-report.md に書き、書き終えたら「書きました」とだけ答えてください。"
```

## 4〜5. 待つ・結果を読む

agy.md の 4・5 と同じ。

## 6. 片付ける

agy.md の 6 と同じ（試しのファイルを `review-repro/<sha7>/<X>/` に写す、`hc kill`・`hc rm`、`rm -rf "$c"`）。clone は消すが、信頼の記録は `~/.codex/config.toml` に残しておく（次のレビューで、同じパスを確認なしで使うため）。
