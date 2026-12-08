# 実行と再現性

Python 3.12・PyTorch CPU 2.15.0、FP32。BLAS、OpenMPは2スレッド。PLANの親コミットと全固定入力SHAを照合し、Aの計算結果は親研究のGitオブジェクトから再利用する。

```bash
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
sha256sum -c PLAN.sha256
python verify.py
python summary.py collect
git diff --exit-code
```

COLD復元はチェックアウト済みの作業ファイルではなく、各partを `git show HEAD:<path>` で読み取り、容量とSHAを照合してから完全stateに戻す。追加ダウンロードを避けるにはチェックポイントのblobを先に取得する。完全stateにはAdamW・乱数・カーソル・履歴・TokenizerとPLANのSHAを含む。

追加実行は `PYTHON=/path/to/python bash execute.sh`。80更新ごとのrolling stateまたは最新のGit保存地点から再開する。永続化されなかった呼出しの台帳上の末尾は別ファイルへ退避する。保持更新と捨て更新の区別はREPORTに記録する。新規の独立評価は全主要checkpoint確定後に開始する。回帰43件と交差履歴を作るコマンドは `bash evaluate_extra.sh`。
