"""Apply the single-reviewer semantic screen and annotate parent-train reuse."""
import gzip
import json

from candidates import ROOT

REASONS = [
    "入力が同一。機数の記述と機種派生は異なる情報だが、履歴変更がない。",
    "入力が同一。都市や鉄道会社の象徴という同じ情報。",
    "入力が同一。生け贄を忘れたことから猪が放たれる同じ出来事。",
    "入力が同一。戦場の説明が重複する。",
    "入力が同一。爆発による被害の同じ列挙。",
    "入力が同一。同じ捕食者としての位置づけ。",
    "同じ外観と機体短縮の説明。情報展開が異ならない。",
    "同じ駅の屋根の定義から、空間の呼称と高い天井の理由の両方に自然につながる。",
    "旧版入力では作戦名も論争も理解できる。後続は命名と異説で異なる。採用には両版の帰属照合が必要。",
    "同じ運用台数の地域別内訳。",
    "尾翼・降着装置について断片的な記述と記号があり、自然な同文体の継続として弱い。",
    "入力単体では中心都市の『その』が指す政体名がなく、共通入力として不十分。",
    "旧版入力と新版後続は処方箋の説明が重複する。",
    "飲用される場面の列挙が重複する。",
    "旧版入力で既出の別称を新版後続が繰り返す。逆方向でも後続が体言止めの断片。",
    "メディアで広がったブームという展開が重複する。",
    "喫茶店の文化史から経済・薬理へ移る際、省略された主語が喫茶店とコーヒーのどちらか曖昧。",
    "最大都市という同じ説明。短い側が長い側をほぼ包含する。",
    "単独の入力で対象が明示されず、導入も『さらに』で始まる。",
    "新しい版の入力がA340を明示し、続く二文は並行開発の技術的特徴と操縦系統の特徴を別々に説明する。",
    "新版後続の殿堂・記念チームの説明が旧版入力に含まれる。逆方向では入力単体で対象者を特定できない。",
]
SEMANTIC = {7: "a", 8: "a", 19: "b"}
ADDITIONAL = {
    17: "共同経営の説明から、接続の根拠なしに慈善活動へ移る。",
    18: "動作の基本技法という同じ説明から、跳躍時の働きと練習順序へ自然に展開できる。",
    21: "同じ人形浄瑠璃と歌舞伎狂言の発展を述べており、異なる情報展開として弱い。",
    24: "受賞者数が異なる時点の記述を混ぜる。後続の順位も重複する。",
    26: "遺跡の遺伝子研究が直前の民族の系譜伝説を裏付けるかのように読める。",
    32: "前段で愛好者の説明が重複する。旧版も入力の『彼』が単独では不明。",
    34: "芸術・科学の実績へ急に移るため、呼称を説明する共通文脈の正例として弱い。",
    35: "入力が形式名を明示せず、単独の文脈で対象を特定できない。",
}

def main():
    candidates = json.loads((ROOT/"CANDIDATES.json").read_text())["candidates"]
    first_batch = json.loads((ROOT/"FIRST-BATCH-CANDIDATES.json").read_text())["candidates"]
    assert len(first_batch) == len(REASONS)
    with gzip.open(ROOT.parent/"prose-long-budget/PROVENANCE.json.gz","rt") as file:
        prior = json.load(file)
    result = []
    for index, row in enumerate(candidates):
        if row in first_batch:
            earlier = first_batch.index(row)
            common, reason = SEMANTIC.get(earlier), REASONS[earlier]
        elif row["identical"]:
            common, reason = None, "正規化した入力が同一で、比較に必要な履歴の差がない。"
        else:
            common, reason = ("a" if index == 18 else None), ADDITIONAL[index]
        result.append(dict(index=index, semantic_candidate=common is not None,
                           common_input=common, admitted=False,
                           reason=reason,
                           parent_manifest_match={side: row[side]["id"] in prior for side in "ab"}))
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
