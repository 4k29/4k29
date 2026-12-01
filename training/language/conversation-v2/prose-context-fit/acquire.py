"""Capture candidate paragraphs and exact Wikipedia revisions."""
import concurrent.futures
import hashlib
import json
import re
import urllib.parse
import urllib.request
from bs4 import BeautifulSoup

TITLES = list(dict.fromkeys('''琺瑯 鋳鉄 ステンレス鋼 銅器 錫器 銀器 漆塗り 陶芸 楽焼 白磁 黄瀬戸 伊万里焼 唐津焼 萩焼 九谷焼 有田焼 京焼 美濃焼 信楽焼 波佐見焼 瀬戸焼 常滑焼 備前焼
蒸し器 ざる 笊 薬缶 水筒 魔法瓶 茶漉し 茶筅 竹べら フライ返し 圧力鍋 フライパン 中華鍋 雪平鍋 鍋敷き 鍋つかみ ミトン 鉢 スプーン お玉 フォーク 泡立て器 こし器 計量カップ 計量スプーン 秤 天秤 風呂釜 給湯器 雑巾 箒 ちりとり 塵取り モップ はたき ブラシ 掃除機 竹箒 ごみ箱 箱膳
黒豆 小豆 大豆 鷹の爪 唐辛子 一味唐辛子 七味唐辛子 山椒 柚子胡椒 胡椒 生姜 茗荷 蒜 山葵 辛子 胡麻 胡麻油 菜種油 べにばな油 米油 キャノーラ油 椿油 オリーブ・オイル 醤油 白醤油 たまり醤油 醸造酢 米酢 黒酢 穀物酢 味噌 赤味噌 白味噌 八丁味噌 仙台味噌 西京味噌 柚餅子 煮豆 煮浸し おひたし 出汁 かえし 味醂 本味醂 塩麹 酒粕 納豆 鮒寿司 筍 竹輪 薩摩揚げ 魚肉練り製品
紺屋 顔料 染料 アクリル絵具 油彩 テンペラ フレスコ 日本画 鉛筆 色鉛筆 木炭画 パステル クレヨン クレパス 墨絵 透視図法 線遠近法 磁器上絵 琺瑯器 エッチング リトグラフ 銅版画 木口木版 浮彫 塑像 石彫 舞扇 藁人形 土人形 張子 郷土玩具 五月人形 雛人形 招き猫 御守り 根付 帯留 羽織紐 袋帯 名古屋帯 半幅帯 裂織 博多織 桐生織 結城紬 大島紬 丹後ちりめん 注染 絞り染め 有松絞り 紅型 加賀友禅 京友禅 手描友禅 本藍染 正絹 機織り 綿織物 絹織物 紬 ちりめん ビロード モスリン フェルト
オーボエ クラリネット ファゴット フルート ピッコロ リコーダー サクソフォーン ホルン トロンボーン トランペット チューバ コルネット ユーフォニアム 木管楽器 金管楽器 マンドリン バラライカ ウクレレ コントラバス ヴィオラ ヴァイオリン チェロ ヴィオラ・ダ・ガンバ リュート ツィター 箏 琴 尺八 篳篥 笙 一弦琴 ダルシマー ハープ 三絃 鼓 小鼓 大鼓 締太鼓 銅鑼 鉦 シンバル カスタネット マリンバ ヴィブラフォン グロッケンシュピール 鉄琴 木琴 太鼓 和太鼓
松 柿 梨 林檎 蕗 独活 菜の花 小松菜 水菜 春菊 青梗菜 壬生菜 大葉 紫蘇 三つ葉 パセリ セロリ チャービル ディル コリアンダー バジル タイム セージ ローズマリー マジョラム オレガノ 花壇 種子 植替え 実生 挿し芽 取り木 夏越し ハーブ 植物園 温床 温室 栽培 播種 覆土 培土 育苗 ポット くん炭 腐葉土 堆肥 腐植 赤玉土 鹿沼土 腐植土 ピートモス バーミキュライト 珪藻土 パーライト カキ殻 石灰
窓框 床の間 長押 釘隠し 欄間 格子 雨戸 網戸 すりガラス 型板ガラス 複層ガラス 砂利 畳 縁側 たたき 土壁 漆喰 壁土 土蔵 土間 板の間 畳縁 い草 経木 折箱 曲物 曲げわっぱ 薪 雑木林 炭焼き 木炭 燻炭 備長炭 竹炭 成形木炭 暖炉 七輪 練炭 火熾し 囲炉裏 竈 竃 焼き印 烙印 鉄鉢 雁木 物見櫓 井桁
風鈴 南部鉄器 高岡銅器 砂時計 水時計 日時計 ろうそく 時計 ゼンマイ 振り子時計 振り子 鼓動 水車 風車 水力 粉挽き 石臼 ローラー製粉 ロール紙 活版印刷 簡易印刷 オフセット印刷 版木 木版印刷 木版 透かし 紙すき すき紙 和本 巻子本 冊子 紙葉 ノート 方眼紙 原稿用紙
'''.split()))

def get(title):
    url='https://ja.wikipedia.org/wiki/'+urllib.parse.quote(title)
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'4k29-research/1.0'}),timeout=12) as f:
            raw=f.read()
    except OSError as e:return dict(title=title,error=str(e))
    m=re.search(rb'"wgRevisionId":(\d+)',raw)
    if not m:return dict(title=title,error='revision absent')
    s=BeautifulSoup(raw,'html.parser')
    h=s.select_one('h1')
    body=s.select_one('.mw-parser-output')
    if not h or not body or h.get_text(strip=True)!=title:return dict(title=title,error='redirect or no extract')
    paragraphs=[]
    for p in body.select('p'):
        if p.find_parent(['table','blockquote','figure','aside']):continue
        for ref in p.select('sup.reference'):ref.decompose()
        text=p.get_text().strip()
        if text.count('。')>=3:paragraphs.append(text)
    return dict(title=title,revision=int(m[1]),sha=hashlib.sha256(raw).hexdigest(),url=url,paragraphs=paragraphs[:4])

if __name__=='__main__':
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as e:rows=list(e.map(get,TITLES))
    with open('ACQUIRED.json','w') as f:json.dump(rows,f,ensure_ascii=False)
