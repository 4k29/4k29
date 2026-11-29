"""Capture candidate paragraphs and exact Wikipedia revisions."""
import concurrent.futures
import hashlib
import json
import re
import urllib.parse
import urllib.request
from bs4 import BeautifulSoup

TITLES='''炊飯器 蒸し器 せいろ 麺棒 しゃもじ 麺切り包丁 おろし金 すり鉢 乳鉢
保存瓶 燻製 干し柿 切り干し大根 干し芋 粉茶 桜餅 柏餅 草餅 どら焼き
雑巾 フロアワイパー 玄関マット ホウキ 洗濯板 洗濯ばさみ アイロン 物干し竿
蚊帳 雨戸 飛び石 土間 雪囲い 堆肥 プランター 鉢植え 盆栽 風鈴
貝合わせ 紙芝居 双六 あやとり シャボン玉 ゴム跳び アイススケート 火起こし
裁ち鋏 かぎ針 編み物 ボビン かご 竹細工 手ぬぐい がま口 手提げ袋
教材 教科書 色鉛筆 鉛筆削り 消しゴム ホワイトボード 木版画 魚拓 絵手紙
豆腐 洗濯機 小麦粉 パン粉 煮物 乾物 鰹節 醤油麹 糠漬け 石鹸
ハンガー 石けん置き ティーポット コーヒーフィルター やかん 目覚まし時計
ベランダ 栽培 鳥かご テラリウム 草刈り 鎌 割り箸 折り紙 折り鶴
新聞紙 ビニール傘 化粧筆 ポストカード 画用紙 クリアファイル 巻尺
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
