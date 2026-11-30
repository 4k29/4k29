"""Capture candidate paragraphs and exact Wikipedia revisions."""
import concurrent.futures
import hashlib
import json
import re
import urllib.parse
import urllib.request
from bs4 import BeautifulSoup

TITLES='''栞 風呂敷 巾着 竹細工 刺し子 刺繍 編み物 編み針 かぎ針 手芸 裁縫 ミシン 針山 糸巻き 組紐 あやとり 手まり 折り紙 お手玉 けん玉 福笑い 飯事 貝合わせ かるた 花札 将棋 連珠 双六 ガラス絵 切り絵 版画 竹馬 縄跳び 一輪車 竹籠 弁当 弁当箱 風呂 手水鉢 洗濯板 湯たんぽ 火鉢 団扇 扇子 風鈴 盆栽 苔玉 寄せ植え 挿し木 接ぎ木 移植ごて 発酵食品 甘酒 甘納豆 わらび餅 水羊羹 煎餅 おかき ぬか漬け 浅漬け 沢庵漬け 梅干し 豆腐 湯葉 高野豆腐 油揚げ 焼きおにぎり 焼き芋 佃煮 茶碗 飯茶碗 箸置き 蕎麦猪口 急須 土鍋 せいろ すり鉢 まな板 菜箸 おろし金 蒸籠 和菓子 菓子楊枝 盆提灯 灯籠 花火 線香花火 竹灯籠 葦簀 蚊帳 障子 襖 階段箪笥 籠 竹箒 竹垣 雨樋 植木 鋤 熊手 竹製品 漆器 蒔絵 螺鈿 七宝焼 つまみ細工 和紙 水引 千羽鶴 こけし 升 朱肉 表装 篆刻 浮世絵 紙漉き 刷毛 木版画 餅つき 臼 杵 水琴窟 蹲踞 日本庭園 石灯籠 飛石 飯盒炊爨 竹串 砂糖漬け 摺鉢 鉄瓶 竹刀 篠笛 三味線 胡弓 大正琴 琵琶 演奏会 着物 浴衣 半纏 羽織 祭囃子 祭礼 山車 神輿 郷土玩具'''.split()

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
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as e:rows=list(e.map(get,TITLES))
    with open('DEV_SOURCES.json','w') as f:json.dump(rows,f,ensure_ascii=False)
