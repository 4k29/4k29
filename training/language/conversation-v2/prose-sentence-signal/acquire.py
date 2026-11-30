"""Capture candidate paragraphs and exact Wikipedia revisions."""
import concurrent.futures
import hashlib
import json
import re
import urllib.parse
import urllib.request
from bs4 import BeautifulSoup

TITLES='''金魚すくい 竹とんぼ 影絵 輪投げ だるま落とし すごろく 紙相撲 書道 絵具 水彩画 藍染め 陶磁器 陶器 陶土
乾燥 野菜炒め ふろふき大根 卵焼き 茶碗蒸し 味噌汁 お吸い物 ふりかけ 茶漬け 栗きんとん 金平糖 水餃子 おにぎり
胡麻和え 塩昆布 うどん 茶そば 麦茶 玄米茶 ほうじ茶 味付け 焼き網 飯盒 蒸し焼き 寒天 葛餅 麩 乾麺 羊羹
簾 物干し 戸棚 収納箱 引き出し 食器棚 雨具 長靴 合羽 手袋 足拭きマット タオル 歯ブラシ 化粧水 洗面器
風呂桶 薪ストーブ こたつ 布団 枕 寝袋 毛布 枕カバー 井戸 滑車 つるべ バケツ じょうろ くわ 収穫 霜よけ
網棚 文机 万年カレンダー アルバム ブックカバー 書見台 しおり 製本 画鋲 ホッチキス のり 万能はさみ ふせん
貝殻 木彫り 竹炭 籐 鳥笛 竹笛 鼓 拍子 音階 笛吹き 畳表 藁細工 すき焼き 炭火焼き 魚醤 植木鉢
'''.split()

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
    with open('SOURCES.json','w') as f:json.dump(rows,f,ensure_ascii=False)
