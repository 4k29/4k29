"""Retrieve attributed article revisions and select compact three-sentence spans."""
from concurrent.futures import ThreadPoolExecutor
import re
import subprocess
from urllib.parse import quote
from urllib.request import Request, urlopen
from bs4 import BeautifulSoup
from study import ROOT, PARENT, common
from freeze import names, NORMALIZE, match_keys

TOPICS = """漆 漆器 漆喰 蝋燭 移植ごて 電気ケトル 掃除機 風呂敷 たわし 雑巾 左官 金槌 糸鋸 針金 木ねじ 磁石 研磨紙 十徳ナイフ 携帯ストーブ ランタン 湿度計 吸盤 じょうろ 如雨露 霧吹き ガラス瓶 陶磁器 ピクルス グラタン 魚醤 酢飯 バター 牛乳 クルトン ぬか漬け べったら漬け いぶりがっこ けんちん汁 茶碗蒸し 餃子 味噌汁 昆布だし みりん 卯の花 酒粕 甘酒 蒸し器 ブランチング アク抜き 桜餅 柏餅 葛餅 ういろう 金平糖 メレンゲ 製菓 茶筅 香道 線香 花札 手ぬぐい 水引 折り紙 提灯 巾着 着物 版画 寄木細工 木版画 洋弓 ストレッチ 水泳 平泳ぎ ラジオ体操 竹馬 コマ回し 絵の具 水彩 釉薬 瓦 防災頭巾 毛布 防水 断熱材 静電気 結露 打ち水 融雪剤 乾燥剤 腐葉土 堆肥 風穴 雨どい 折りたたみ傘 電池ケース コンパス 手袋 安全ピン ハンドベル けん玉 砂時計 手回しオルガン くん蒸 乾燥機 制輪子 鳴子 お盆 墓石 綿棒 薄力粉 パン粉 豆乳 計量カップ 薬缶 まな板 スパチュラ ホイル焼き 落とし蓋 薪ストーブ 藍染め 石鹸 屏風 鰹節 紙粘土 缶切り 豆板醤 色鉛筆 濾紙 縫い針 糸切りばさみ そば湯 歯ブラシ 下駄箱 すのこ タイル 銅鍋 鋳鉄 シュレッダー ガラスペン 炭酸水 発酵 低温調理 保冷剤 蒸発冷却 トライポッド 燻製 ピーラー オーブンミトン ドライフラワー 竹細工 うちわ すだれ 懐中電灯 脚立 薪割り ロープワーク 雪かき ガーデニング""".split()

def fetch(title):
    url = 'https://ja.wikipedia.org/api/rest_v1/page/html/'+quote(title)
    try:
        with urlopen(Request(url,headers={'User-Agent':'4k29-research/1.0 (reproducible text evaluation)'}),timeout=18) as response:
            raw=response.read()
        soup=BeautifulSoup(raw,'html.parser')
        root=soup.html
        revision=re.search(r'/revision/(\d+)',root.get('about',''))
        if not revision:
            return []
        canonical=soup.find('link',rel='dc:isVersionOf')
        article=canonical['href'] if canonical else ''
        if article.startswith('//'):
            article='https:'+article
        if article.startswith('http'):
            from urllib.parse import unquote
            title=unquote(article.rsplit('/',1)[-1]).replace('_',' ')
        result=[]
        for tag in soup.find_all('p'):
            if tag.find_parent(['table','figure','aside']):
                continue
            if tag.find_parent(class_=['mw-references-wrap','navbox']):
                continue
            for citation in tag.select('sup.reference, sup[typeof="mw:Extension/ref"]'):
                citation.decompose()
            paragraph=tag.get_text().strip()
            if re.search(r'[\[\]『』「」\n\r]',paragraph):
                continue
            sentences=re.findall(r'[^。！？]+。',paragraph)
            for a,b,c in zip(sentences,sentences[1:],sentences[2:]):
                if a+b+c not in paragraph or min(map(len,(a,b,c)))<11 or not 22<=len(a)<=92 or len((b+c).encode())>216:
                    continue
                result.append(dict(id='ind:'+title,title=title,family=title,panel='independent',
                   prefix=a,gold=b+c,revision=revision[1],article=article,
                   url=f'https://ja.wikipedia.org/w/index.php?oldid={revision[1]}',
                   attribution=article+'?action=history',license='CC BY-SA 4.0',
                   sha=common.sha((a+b+c).encode()),html_sha=common.sha(raw)))
        return result[:8]
    except (OSError,AttributeError,KeyError):
        return []

def main():
    with ThreadPoolExecutor(max_workers=6) as pool:
        groups=list(pool.map(fetch,TOPICS))
    common.save('ACQUIRED.json.gz',groups)

def audit():
    groups=common.read(ROOT/'ACQUIRED.json.gz')
    candidates={r['sha']:r for g in groups for r in g}
    lookup={}
    for k,r in candidates.items():
        for gram in match_keys(NORMALIZE(r['prefix']+r['gold'])):
            lookup.setdefault(gram,set()).add(k)
    protected=set()
    rejected={}
    base='training/language/conversation-v2/'
    git=lambda *args:subprocess.check_output(['git','-C',str(common.REPO),*args])
    parent_dev=[p for p in git('ls-tree','-r','--name-only','HEAD',base).decode().splitlines()
                 if p.endswith(('/DEV.json','/FREE.json','/CROSSED.json')) and str(ROOT.name) not in p]
    def reject(row,text,origin):
        for k in wanted.intersection(names(row)):
            protected.add(k)
        if text:
            for gram in match_keys(NORMALIZE(text)):
                for key in lookup.get(gram,()):
                    rejected.setdefault(key,origin)
    wanted=set().union(*(names(r) for r in candidates.values()))
    for row in common.source():
        reject(row,row['text'],row['id'])
    for path in parent_dev:
        for row in __import__('json').loads(git('show','HEAD:'+path)):
            text=''.join(row[k] for k in ('prefix','gold') if isinstance(row.get(k),str))
            reject(row,text,path)
    good=[r for k,r in candidates.items() if k not in rejected and not (names(r)&protected)]
    common.save('EVAL_AUDIT.json',dict(candidates=len(candidates),eligible=len(good),
        eligible_families=len({r['family'] for r in good}),rejected_matches=rejected,
        rejected_titles=sorted(protected), prior_panels=parent_dev,
        scope='Canonical approved TRAIN plus named prior DEV/FREE/CROSSED, normalized exact 20-character contiguous matches and title/family IDs. Semantic screening by manual review.'))
    common.save('EVAL_CANDIDATES.json',good)

if __name__=='__main__':
    import sys
    {'fetch': main,'audit':audit}[sys.argv[1]]()
