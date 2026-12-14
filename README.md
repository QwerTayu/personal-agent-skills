# personal-agent-skills
My Claude Code agent skills

| skill | 内容 |
|---|---|
| [review-subagent](skills/review-subagent/SKILL.md) | セルフレビューや敵対的評価、PR のレビューを、モデルの違うレビュー役 3 人（Claude のサブエージェントと agy・codex から、セッションで最初に使うときに選ぶ）に頼む。バグの指摘は動かして確かめさせ、依頼した側も打ち直してから、3 人分をまとめて R1, R2 … と番号を付けて見せる |
| [review-fix](skills/review-fix/SKILL.md) | review-subagent でレビューし、再現した must・should は自分で直して（1 件 1 コミット、テスト付き）確かめ役 1 人に確かめさせ、判断が要るものだけを聞く |
| [line-recap](skills/line-recap/SKILL.md) | LINE のトークを書き出した txt から、1 対 1 やグループのトークを数え、振り返りの読み物 HTML と Wrapped 風のスライドにする |
