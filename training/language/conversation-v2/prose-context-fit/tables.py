from aggregate import *

def table(columns,rows):
    return ('| '+' | '.join(columns)+' |\n| '+' | '.join(['---']*len(columns))+' |\n'+
            ''.join('| '+' | '.join(str(x) for x in row)+' |\n' for row in rows)).rstrip()

def num(x):return f'{x:.5f}' if x is not None else '—'

def main():
    d=load(ROOT/'RESULTS.json')
    names=[f'HELDOUT-{a}' for a in ('start','A','B','C')]
    g=d['greedy']
    c=d['fit']
    free=[g[n]['context-fit-holdout'] for n in names]
    f=[c[n]['None'] for n in names]
    h=d['histories']
    columns=['指標','開始','A 通常CE','B 正例CE','C 順位損失']
    sections=['# 文脈適合性比較', '## 独立自由生成', table(columns,[
        ['正解履歴のNLL',*[num(x['nll']) for x in free]],
        *[[k,*[f"{x['counts'][j]}/{x['n']}" for x in free]] for k,j in
          [('自然な新規一文','one'),('つながる新規二文','two'),('話題維持','topic'),('有害反復','harmful'),
           ('空白・LFのみ','format_only'),('話題逸脱','drift'),('EOS到達','EOS'),('適切なEOS','proper_end')]],
        ['自己履歴NLL（共通位置）',*[num(x['self']) for x in h]],
        ['正解履歴との差（同位置）',*[num(x['gap']) for x in h]],
        ['共通採点位置',*[x['positions'] for x in h]],
        ['共通集計から除外（EOS）',*[x['excluded_eos'] for x in h]],
        ['共通集計から除外（予算）',*[x['excluded_budget'] for x in h]],
        *[[k,*[f'{x[j]*100:.2f}%' for x in free]] for k,j in [('LF','lf'),('ASCII空白','space'),('単独ASCII数字','digit')]]
    ]),'## 独立交差対',table(columns,[
        ['正例絶対NLL',*[num(x['positive_nll']) for x in f]],
        ['負例絶対NLL',*[num(x['negative_nll']) for x in f]],
        ['正負の平均差',*[num(x['gap']) for x in f]],
        ['入力内で正例が上位',*[f"{x['correct']}/{2*x['pairs']}" for x in f]],
        ['両方向を正解',*[f"{x['both']}/{x['pairs']}" for x in f]],
        ['同一候補・正しい入力での平均スコア差',*[num(x['contexts']) for x in f]],
        ['同一候補で正しい入力を優先',*[f"{x['correct_same_target']}/{2*x['pairs']}" for x in f]],
        ['BOSだけで正例を選択',*[f"{x['bos_correct']}/{2*x['pairs']}" for x in f]],
        ['BOS順位と文脈あり順位の一致',*[f"{x['bos_agreement']}/{2*x['pairs']}" for x in f]],
        ['BOSだけで両方向正解',*[f"{x['bos_both']}/{x['pairs']}" for x in f]],
        *[[f'先頭{n} token・{label}',*[num(c[k][str(n)][key]) for k in names]]
          for n in (1,4,8) for label,key in [('正例NLL','positive_nll'),('負例NLL','negative_nll'),('正負差','gap')]]
    ])]
    names_curve=['start-2935']+[f'{a}-{s}' for s in STAGES[1:] for a in 'ABC']
    rows=[]
    fixed=[]
    for name in names_curve:
        y=g[name]
        q=y['caption']
        fit=c.get(name,{}).get('None',{})
        rows.append([name,num(y['fixed']['nll']),num(y['extra']['nll']),num(fit.get('positive_nll')),
                     num(fit.get('negative_nll')),num(fit.get('rank')),q['keep17'],q['keep18'],q['counts']['caption'],
                     q['counts']['EOS'],num(y['short_monitor']['nll']),
                     sum(y[k]['counts']['one'] for k in ('fixed','extra')),sum(y[k]['counts']['two'] for k in ('fixed','extra'))])
        for k in ('LF1','LF8','LF16'):
            v=g['FIXED-'+name][k]
            fixed.append([name,k,num(v['nll']),f"{100*v['first_lf']:.2f}%",f"{100*v['first_space']:.2f}%",
                          f"{v['exit_count']}/{v['n']}",num(v['exit_position']),v['repeat_after_exit'],v['counts']['topic'],v['counts']['one'],v['counts']['harmful']])
    sections.extend(['## 既存資料による経過',
        table(['時点','固定18 NLL','追加7 NLL','監視対正例NLL','監視対負例NLL','順位損失','旧17保持',
               '開始18保持','caption全32','caption EOS','短文監視NLL','自然一文','自然二文'],rows),
        '## 固定履歴の回帰',table(['時点','履歴','本文NLL','次LF','次space','書式から離脱','離脱token位置','離脱後の4-gram再出現','話題維持','自然一文','有害反復'],fixed)])
    sections.extend(['## 既存25件の正解履歴と自己履歴',
        table(['追加学習の時点','条件','共通位置','正解履歴NLL','自己履歴NLL','差'],
              [[step,arm,hist['positions'],num(hist['teacher']),num(hist['self']),num(hist['gap'])]
                for step,points in d['legacy_histories'].items()
                for arm,hist in zip(('開始','A','B','C'),points,strict=True)])])
    optim=[]
    for arm,o in d['optimization'].items():
        optim.append([arm,o['main'],o['positive'],o['negative'],o['aux_calls'],o['updates'],o['forwards'],
                      num(o['norm']),o['clipped'],num(o['path']),num(o['seconds']),num(o['cpu'])])
    sections.extend(['## 最適化',table(['条件','通常教師','正例教師','負例採点位置','補助回','保持更新','保持時forward',
                                '平均grad norm','clip回数','実更新L2経路長','wall秒','CPU秒'],optim)])
    (ROOT/'TABLES.md').write_text('\n\n'.join(sections)+'\n')

if __name__=='__main__':main()
