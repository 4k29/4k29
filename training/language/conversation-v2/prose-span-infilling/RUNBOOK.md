# 実行と再現

```bash
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONDONTWRITEBYTECODE=1
sha256sum -c PLAN.sha256
python shared_tokenizer.py verify.py
python shared_tokenizer.py resume_check.py 1818
python summarize.py collect
git diff --exit-code
```

保持学習は `PYTHON=/path/to/python bash execute.sh`。Gitから新規再開するときはコミットされた最新の完全stateを使用する。稼働中のrolling checkpointは80更新間隔。永続化されなかった台帳末尾は捨て更新として明記する。Git復元は各分割blobと全体のSHAを比較し、model、AdamW、RNG、cursorを読み込む。1,818→1,819の保持更新と別プロセス照合を行う。

開始前の更新を保持台帳から分離した。単体比較の最初の試行では表示lossをPythonの倍精度除算で計算したため、FP32の表示lossとの一致条件を満たさなかった。保持学習前にFP32表記へ統一し、同じ入力で重み・Adam・RNG digestと表示lossの一致を確認した。最初の2捨て更新に続き、正常系照合2更新と、分散64バッチの速度計測64更新を行った。[計測台帳](BENCHMARK.json)

基盤学習の出典、著作権、原文バイト座標、EOS規則はPR #144から継承。今回の評価候補は別途隔離し、出典と固定版をDEVに保存した。過去DEVと重なるfamilyを除外し、正規化20文字と原文履歴を照会した。新規評価用の非Wikipedia出典は確保できなかった。[原文出典](../prose-long-budget/DATA.md) [評価監査](DEV_AUDIT.json)

共通BPEの研究ラベルBを既存ランナーの別語彙ラベルBと区別するため、復元・評価コマンドは `shared_tokenizer.py` を通す。保持学習が使用した教師・モデル・学習コードとPLAN SHAは同じままである。初回のB復元確認は別語彙名を探して停止したため、共通語彙を明示する起動ラッパーを追加した。

1,819更新目の照合は、最初の共通語彙ラッパー付き試行でdigestが一致しなかった。復元stateの参照を保持し、更新と判定だけを行う別プロセスの照合コマンドでは、独立した再実行で保持台帳のdigestおよび損失、勾配norm、更新量が一致した。CIもこの手順を使う。最初の不一致の原因は同定できておらず、呼出し経路が異なる場合のビット一致は主張しない。

専用CIでは `python ci_replay.py` を実行する。同じGitHubランナー上の二つの独立プロセスでは全状態digestの完全一致を要求し、学習ホストの保持台帳との比較ではFP32スカラーに相対1e-6・絶対1e-7を適用する。学習ホストでの厳密な照合は `python shared_tokenizer.py resume_check.py 1818` と `python shared_tokenizer.py replay_infill.py`。
