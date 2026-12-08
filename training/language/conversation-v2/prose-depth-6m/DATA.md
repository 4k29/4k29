# 原文と研究系列

学習原文を追加せず、PR #144の許諾判断・座標・固定教師列を継承する。[原文・ライセンス](../prose-long-budget/DATA.md) [由来と座標](../prose-long-budget/PROVENANCE.json.gz) [学習原文の監査](../prose-long-budget/DATA_AUDIT.json) [混合比率](../prose-long-budget/MIX_AUDIT.json)

新規評価は固定した日本語Wikipediaの43記事。初出の20評価候補とPR #144の未採用23候補から構成した。原文・版・URL・ライセンス・SHAはDEVに保存した。記事名、family、正規化文字列、連続20文字、既知の学習原文と確認可能な語彙資料を照合した。過去の語彙構築原文をすべて復元できる範囲には限りがあり、語義の近重複も残り得る。出典の多様性と、入力一文で参照先を十分特定できるかの両方に限界がある。親研究の43件は別の回帰パネルとして保存する。[独立評価監査](DEV_AUDIT.json)

PR #68のFFN幅比較は全文意味が0件。PR #105の637万教師は既学習からの継続。PR #132の深さ比較は約100万教師で独立本文NLLが5.40228から5.42565、有害反復が24件から19件。PR #141で現行BPEのBPBとcaption順位が二つのseedで再現した。PR #142の前文復元とPR #143の原文構成比較でも新規一文・二文は未成立。今回の対照は学習量・初期化規約を対応づけられるPR #144の8層系列である。[PR #68](https://github.com/4k29/4k29/pull/68) [PR #105](https://github.com/4k29/4k29/pull/105) [PR #132](https://github.com/4k29/4k29/pull/132) [祖先関係](ANCESTRY.json)
