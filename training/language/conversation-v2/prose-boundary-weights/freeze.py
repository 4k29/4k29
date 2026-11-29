"""Pin evaluation inputs, histories, and exact continuation dependencies."""
import collections
import hashlib
import json
import runpy
from weights import ROOT,OLD,BASE,PIECES,load,save,sha

prior=runpy.run_path(str(BASE/'prose-development/freeze.py'))
KEYS='''麺棒 しゃもじ すり鉢 燻製 干し柿 切り干し大根 粉茶 桜餅 柏餅 どら焼き 雑巾 洗濯ばさみ アイロン 雨戸 土間 飛び石 雪囲い プランター 盆栽 風鈴 貝合わせ 紙芝居 双六 あやとり シャボン玉 ゴム跳び 裁ち鋏 かぎ針 編み物 ボビン 竹細工 手ぬぐい がま口 色鉛筆 鉛筆削り 消しゴム 木版画 魚拓 絵手紙 洗濯機 パン粉 煮物 鰹節 石鹸 ハンガー コーヒーフィルター やかん ベランダ 鳥かご 草刈り 鎌 割り箸 折り紙 新聞紙 画用紙'''.split()

def evaluations():
    encoder=prior['Encoder'](load(BASE/'data/tokenizer.json'))
    already=load(OLD/'DEV.json')
    blocked=already + load(BASE/'prose-teacher-distribution/DEV.json')['cases'] + load(BASE/'prose-teacher-distribution/DEV_PART2.json')['cases']
    labels=prior['labels']
    grams=prior['grams']
    forbidden=set().union(*(labels(r) for r in blocked))
    forbidden_tokens=set().union(*(set(grams(r.get('prefix',r.get('full',[]))+r['gold'])) for r in blocked))
    pool={}
    rejected={}
    idx=collections.defaultdict(set)
    norm=prior['norm']
    for r in load(ROOT/'SOURCES.json'):
        title=r['title']
        if title not in KEYS or not r.get('paragraphs'):continue
        text=r['paragraphs'][0]
        s=[x+'。' for x in text.split('。')[:-1]][:3]
        joined=''.join(s)
        p,g=encoder(s[0]),encoder(''.join(s[1:]))
        if (any(x in joined for x in ('[要出典]','\n')) or len(s)!=3 or not g or len(p)+len(g)>255
            or p+g!=encoder(joined) or norm(title) in forbidden or not forbidden_tokens.isdisjoint(grams(p+g))):
            rejected[title]=['boundary, prior evaluation overlap, or editorial marker']
            continue
        assert b''.join(PIECES[x] for x in p+g).decode()==joined
        pool[title]=dict(id='weight:'+title,panel='weight-holdout',title=title,prefix=[1]+p,gold=g,budget=96,text=joined,
            revision=r['revision'],sha=hashlib.sha256(joined.encode()).hexdigest(),
            license='CC BY-SA 4.0',attribution=r['url']+'?action=history',
            url=f"https://ja.wikipedia.org/w/index.php?oldid={r['revision']}")
        for gram in grams(p+g):idx[gram].add(title)
    names={norm(k):k for k in pool}
    archives={}
    for path in [prior['CORPUS']]+[BASE/s for s in prior['HIST']]:
        raw=prior['blob'](path)
        name=str(path.relative_to(BASE))
        archives[name]=hashlib.sha256(raw).hexdigest()
        for row in prior['items'](path,raw):
            hits={names[k] for k in labels(row)&names.keys()}
            for g in grams(row.get('tokens') or row['prefix']+row['gold']):hits.update(idx.get(g,()))
            for hit in hits:
                if name not in rejected.setdefault(hit,[]):rejected[hit].append(name)
    accepted=[v for k,v in pool.items() if k not in rejected][:36]
    assert len(accepted)>=20,len(accepted)
    save(ROOT/'DEV.json',accepted)
    save(ROOT/'DEV_AUDIT.json',dict(archives=archives,rejected=rejected,accepted=[r['id'] for r in accepted]))
    rows=load(OLD/'holdout-B.json.gz')['rows']
    sources={r['id']:r for r in already}
    histories=[]
    for r in rows[:8]:
        s=sources[r['id']]
        p=s['prefix']
        for name,suffix in [('boundary',[]),('LF1',[16]),('LF8',[16]*8),('space8',[38]*8),
                            ('reference8',s['gold'][:8]),('observed16',r['generated'][:16])]:
            suffix=suffix[:suffix.index(2)] if 2 in suffix else suffix
            histories.append(dict(id=r['id']+':'+name,prefix=p+suffix))
    save(ROOT/'HISTORIES.json',histories)

if __name__=='__main__':
    evaluations()
    files=['AUDIT.json','WEIGHTS.json','DEV.json','DEV_AUDIT.json','SOURCES.json','HISTORIES.json',
           'weights.py','train_weights.py','freeze.py','../prose-ratio/PLAN.json','../prose-ratio/SCHEDULE.json.gz',
           '../prose-ratio/run.py','../prose-ratio/DEV.json','../prose-ratio/artifacts/B-2935/checkpoint.json',
           '../prose-ratio/artifacts/B-1959/checkpoint.json','../prose-depth/artifacts/A/checkpoint.json',
           '../prose-development/artifacts/A-2950/checkpoint.json','../data/tokenizer.json','../../model.py']
    save(ROOT/'PLAN.json',dict(inputs={f:sha(ROOT/f) for f in files},steps=[985,1471,1959,2935],targets=1999899,
        arms=['A','B','C'],initial='A-985',comparison='PR #134 B-2935',new_dev=len(load(ROOT/'DEV.json')),
        rubric='Full-vocabulary greedy unmodified. New complete topical sentence and connected two new sentences count separately. Source prefix excluded. Blinded fixed order.'))
