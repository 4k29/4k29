"""Render the fixed tables directly from the case and optimizer aggregates."""
from summarize import *

def put(header, rows):
    return ('| '+' | '.join(header)+' |\n| '+' | '.join(['---']*len(header))+' |\n'+
            ''.join('| '+' | '.join(map(str,r))+' |\n' for r in rows))

def n(v):
    return f'{v:.5f}' if v is not None else '—'

def p(v):
    return f'{100*v:.1f}%'

def main():
    reports=load(ROOT/'RESULTS.json')
    e=reports['evaluation']
    plan=load(ROOT/'PLAN.json')
    names=['HELDOUT-start','HELDOUT-A','HELDOUT-B']
    keys=[e[x]['recovery-holdout'] for x in names]
    j=[x['counts'] for x in keys]
    ncases=plan['heldout_n']
    def tally(key):return [f"{r[key]}/{ncases}" for r in j]
    def value(key,fmt=n):return [fmt(r[key]) for r in keys]
    diag=reports['paired']['heldout']['paired']
    head=['独立評価','共通開始','A 原文履歴','B 回復履歴']
    sections=['# 教師強制・回復履歴の比較','## 独立familyの無修正greedy',
        put(head,[
            ['通常履歴の本文NLL',*value('nll')],
            ['自然な新規一文',*tally('one')],
            ['意味のつながる新規二文',*tally('two')],
            ['話題維持',*tally('topic')],
            ['有害反復',*tally('harmful')],
            ['空白・LFのみ',*tally('format_only')],
            ['話題逸脱',*tally('drift')],
            ['EOS到達',*tally('EOS')],
            ['適切な終了',*tally('proper_end')],
            ['LF token',*value('lf',p)],['ASCII空白token',*value('space',p)],['単独ASCII数字token',*value('digits',p)],
            ['自己履歴下NLL（共通位置）',*[n(x['self_history']) for x in diag]],
            ['正解履歴との差（同位置）',*[n(x['gap']) for x in diag]]]),
        f"正解／自己履歴の比較は全条件で共通の{diag[0]['n']}参照位置。"]
    data=[]
    for cond in PERTURB:
        ks=[e['FIXED-'+a][cond] for a in names]
        for state,item in zip(('開始','A','B'),ks,strict=True):
            count=item['counts']
            data.append([cond,state,n(item['nll']),n(item['collapsed_nll']),p(item['first_LF']),p(item['first_space']),
                         n(item['first_gold_prob']),f"{item['first_nonformat_count']}/{item['rows']}",
                         n(item['first_nonformat_mean']),count['one'],count['harmful'],count['post_nonformat_4gram']])
    sections.extend(['## 固定回復履歴の補助診断',
        '各セル8 family。LF16は学習に含めていない。位置圧縮は補助的な推論介入。本文候補への到達距離は到達した系列だけで、先頭tokenを0とする。自然な新規一文は全文を判定する。',
        put(['履歴','状態','参照NLL','位置圧縮NLL','次LF','次空白','先頭参照token確率','書式外到達','到達位置平均','自然な一文','有害反復','書式外到達後の4-gram再出現'],data)])
    timeline=[f'start-{START}']+[f'{a}-{s}' for s in plan['evaluation_steps'][1:] for a in ('A','B')]
    data=[]
    groups=['fixed','extra','depth24','independent','ratio-heldout','weight-holdout','signal-holdout']
    for name in timeline:
        row=e[name]
        cap=row['caption']
        data.append([name,*[n(row[x]['nll']) for x in groups],n(row['prose_monitor']['nll']),n(row['short_monitor']['nll']),
                    cap['retained17'],cap['counts']['caption'],cap['retained18'],
                    sum(row[x]['counts']['one'] for x in groups),sum(row[x]['counts']['two'] for x in groups)])
    sections+=['## 回帰学習曲線',
        put(['状態','固定18','追加7','旧24','旧34','旧31','旧36 #135','旧36 #136','文章TRAIN監視','STAIR TRAIN監視','caption旧17','caption全32','開始18の保持','自然一文','自然二文'],data)]
    data=[]
    for arm,r in reports['optimizer'].items():
        data.append([arm,r['updates'],n(r['norm']),r['clip'],n(r['path']),r['nonpad'],n(r['cpu']),n(r['seconds']),r['max_rss_KiB']])
    sections+=['## 最適化',
        put(['条件','追加保持更新','平均grad norm','clip回数','更新L2経路長','非PAD入力','CPU秒','更新wall秒','最大RSS KiB'],data)]
    (ROOT/'TABLES.md').write_text('\n\n'.join(sections).rstrip()+'\n')

if __name__=='__main__':main()
