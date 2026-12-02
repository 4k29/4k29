"""Recompute common-byte, lexical and semantic study tables from the archives."""
from collections import Counter
import math
import re
from statistics import fmean
from assess import *

def avg(values):
    return fmean(values) if values else None

def repeat_text(text):
    if not text:
        return None
    for start in range(len(text)):
        for width in range(1,min(24,(len(text)-start)//3)+1):
            piece=text[start:start+width]
            if text.startswith(piece*3,start):
                return dict(offset=start,byte=len(text[:start].encode()),unit=piece)
    return None

def common_prefix_len(a,b):
    return next((i for i,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b)))

def panel(rows, ratings):
    labels=Counter()
    positions=[]
    log=characters=size=tok=0
    native=[0,0]
    essays={}
    for r in rows:
        flags=ratings[r['id']]['tags']
        labels.update(flags)
        labels['EOS']+=r['stop']=='EOS'
        labels['two']+='t' in flags
        labels['one']+=any(c in flags for c in 'st')
        b=bytes.fromhex(r['gold_bytes'])
        if r['logp'] and b:
            negative=-sum(r['logp'])
            log+=negative
            size+=len(b)
            characters+=len(b.decode('utf8',errors='surrogateescape'))
            tok+=len(r['logp'])
            if not r['forced']:
                native[0]+=negative
                native[1]+=len(b)
            essays[r['id']]=dict(bpb=negative/(math.log(2)*len(b)),bytes=len(b),nll=negative/len(r['logp']))
        raw=bytes.fromhex(r['rawBytesHex'])
        text=r['text']
        positions.append(dict(id=r['id'],stop=r['stop'],repeat=repeat_text(text),
            maximum_space=max(map(len,re.findall(' +',text or '')),default=0),
            maximum_lf=max(map(len,re.findall('\n+',text or '')),default=0),
            maximum_digit=max(map(len,re.findall('[0-9０-９]+',text or '')),default=0),
            same_sentence=len(re.findall('。',text or ''))>1 and
                 len(set((text or '').split('。')[:-1]))<len((text or '').split('。')[:-1]),
            first_divergence_byte=common_prefix_len(b,raw) if b else None,
            raw_bytes=len(raw), strict=r['strictUtf8'], forced=r['forced']))
    speed=sum(len(r['text'] or '') for r in rows)/sum(r['seconds'] for r in rows)
    total=dict(n=len(rows),labels=labels,bytes=size,chars=characters,tokens=tok,nll=log/tok if tok else None,
        bpb=log/(math.log(2)*size) if size else None,nll_byte=log/size if size else None,
        nll_char=log/characters if characters else None,not_forced_bytes=native[1],
        native_bpb=native[0]/(math.log(2)*native[1]) if native[1] else None,
        simulated_character_throughput=speed, positions=positions,references=essays)
    return total

def cross(path):
    groups=read(path)
    counts=Counter()
    pos=[]
    neg=[]
    cases=[]
    for group in groups:
        rows=group['rows']
        scores=[sum(r['logp'])/r['bytes'] for r in rows]
        bos=[sum(r['bos_logp'])/r['bytes'] for r in rows]
        left=scores[0]>scores[1]
        right=scores[3]>scores[2]
        counts['input_positive']+=left+right
        counts['both']+=left and right
        counts['rank_swaps']+=(scores[0]>scores[1])!=(scores[2]>scores[3])
        counts['bos_same']+=int(left==(bos[0]>bos[1]))+int(right==(bos[3]>bos[2]))
        cases.append(dict(id=group['id'],scores=scores,bos_scores=bos,positive=[left,right],
            same_y_differences=[scores[0]-scores[2],scores[3]-scores[1]]))
        same=[scores[0]>scores[2], scores[3]>scores[1]]
        counts['same_suffix']+=sum(same)
        pos.extend([-scores[i] for i in (0,3)])
        neg.extend([-scores[i] for i in (1,2)])
    return dict(pairs=len(groups),counts=counts,cases=cases,positive_nll_byte=avg(pos),negative_nll_byte=avg(neg),gap=avg(neg)-avg(pos))

def common_history(rows, minimum_offset=0):
    by_arm=[]
    for arm in 'AB':
        by_arm.append({(r['id'],d['offset']):d for r in rows[arm] for d in r['self_history'] if d['offset']>=minimum_offset})
    keys=sorted(by_arm[0].keys()&by_arm[1].keys())
    denominator=sum(by_arm[0][k]['bytes'] for k in keys)
    assert all(by_arm[0][k]['bytes']==by_arm[1][k]['bytes'] for k in keys)
    return [dict(common_windows=len(keys),bytes=denominator,
        reference_bpb=-sum(sum(x[k]['gold_logp']) for k in keys)/(math.log(2)*denominator),
        self_bpb=-sum(sum(x[k]['self_logp']) for k in keys)/(math.log(2)*denominator))
        for x in by_arm] if denominator else []

def table(columns,rows):
    return '\n'.join(['| '+' | '.join(columns)+' |','| '+' | '.join(['---']*len(columns))+' |']+
                     ['| '+' | '.join(map(str,row))+' |' for row in rows])

def fmt(x):
    return '—' if x is None else f'{x:.5f}'

def main():
    labels=judgments()
    budget=read(ROOT/'BUDGET.json')
    start17=read(BASE/'prose-depth/REVIEW.json')['A-985']
    ids17={k for k,row in start17.items() if row['caption']}
    old21={row['id'] for row in read(BASE/'family-diversity/JUDGMENTS.json')['C-0'] if row['caption']}
    assert len(ids17)==17 and len(old21)==21
    stats={}
    original={}
    histories=[]
    for path,rs in archived():
        if 'independent' in path.name:
            original[path.name.split('-')[1]]=rs
        panels={r['panel'] for r in rs}
        result={p:panel([r for r in rs if r['panel']==p],labels[path.name]) for p in sorted(panels)}
        if 'caption' in result:
            good={r['id'] for r in rs if r['panel']=='caption' and 'c' in labels[path.name][r['id']]['tags']}
            result['caption'].update(candidates=sorted(good),overlap17=len(good&ids17),
                                      overlap21=len(good&old21) if len(old21)==21 else None)
        stats[path.name]=result
    crossed={p.name:cross(p) for p in sorted(ROOT.glob('CROSS-*.json.gz'))}
    if original.keys()=={'A','B'}:
        histories=common_history(original)
    workflow={}
    for arm in 'AB':
        journal=[json.loads(r) for r in (ROOT/f'{arm}-LEDGER.jsonl').read_text().splitlines()]
        total_sec=sum(r['seconds'] for r in journal)
        workflow[arm]=dict(cpu=sum(r['cpu'] for r in journal),seconds=total_sec,steps=len(journal),
            teacher=sum(r['targets'] for r in journal),clip=sum(r['clip'] for r in journal),
            norm=avg([r['norm'] for r in journal]),path=sum(r['delta'] for r in journal),
            kib=max(r['rss_kib'] for r in journal),bytes_per_second=sum(r['byte_count'] for r in journal)/total_sec,
            targets_per_second=sum(r['targets'] for r in journal)/total_sec)
    end_panels=[stats[f"EVAL-{arm}-{budget['updates']}-independent.json.gz"]['independent'] for arm in 'AB']
    left,right=(p['references'] for p in end_panels)
    assert left.keys()==right.keys()
    directions={k:right[k]['bpb']-left[k]['bpb'] for k in left}
    save('RESULTS.json',dict(panels=stats,crossed=crossed,training=workflow,self_history=histories,
        independent_delta_bpb=directions,self_history_after_start=common_history(original,minimum_offset=4)))
    rows=[]
    for arm in 'AB':
        for k in budget['points']:
            p=stats[f'EVAL-{arm}-{k}.json.gz']
            c=crossed[f'CROSS-{arm}-{k}.json.gz']
            rows.append([arm,k,fmt(p['fixed']['bpb']),fmt(p['extra']['bpb']),fmt(p['caption']['bpb']),
                 p['caption']['labels'].get('c',0),p['caption']['overlap17'],
                 (p['caption']['overlap21'] if p['caption']['overlap21'] is not None else '—'),
                 sum(p[g]['labels'].get('one',0) for g in ('fixed','extra')),
                 sum(p[g]['labels'].get('two',0) for g in ('fixed','extra')),
                 c['counts']['input_positive'],c['counts']['both'],fmt(c['positive_nll_byte']),fmt(c['negative_nll_byte'])])
    tables=['# 原文byte一致比較','## 基盤学習曲線',
      table(['Tokenizer','更新','固定18 BPB','追加7 BPB','短文32 BPB','自然短文','旧17との重複','旧21との重複',
            '自然一文/25','自然二文/25','交差正しい入力/36','交差両方向/18','交差正例 NLL/byte','交差負例 NLL/byte'],rows)]
    rows=[]
    for arm in 'AB':
        raw=stats[f"EVAL-{arm}-{budget['updates']}-independent.json.gz"]['independent']
        labels=raw['labels']
        rows.append([arm,raw['n'],fmt(raw['bpb']),fmt(raw['nll']),fmt(raw['nll_char']),raw['tokens'],
            labels.get('one',0),labels.get('two',0),labels.get('r',0),labels.get('n',0),
            labels.get('w',0),labels.get('v',0),labels.get('EOS',0)])
    tables.extend(['## 独立終端',
        table(['Tokenizer','件数','BPB','NLL/token','NLL/文字','本文token','一文','二文','有害反復',
               '造語','書式のみ・空','不正UTF8','EOS'],rows)])
    output('TABLES.md').write_text('\n\n'.join(tables)+'\n')
if __name__=='__main__':main()
