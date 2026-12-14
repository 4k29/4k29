from analysis import *
def table(head,rows):
    def line(row):return '|'+ '|'.join(f'{v:.5f}' if isinstance(v,float) else str(v) for v in row)+'|'
    return '\n'.join([line(head),line(['---']*len(head))]+[line(r) for r in rows])
def render():
    results=read(root/'RESULTS.json')
    old17={i for i,v in read(base/'prose-depth/REVIEW.json')['A-985'].items() if v['caption']}
    old21={v['id'] for v in read(base/'family-diversity/JUDGMENTS.json')['C-0'] if v['caption']}
    original=set(read(parent/'RESULTS.json')['points']['5476']['regression']['caption']['natural_caption'])
    labels=read(root/'REVIEW.json')
    sections=[['学習と評価',['系列','追加更新','教師','CE平均','UL固定','負例確率','首位率','本文BPB','履歴BPB','caption BPB','caption成功','反復'],[]],
        ['文脈と履歴',['系列','更新','正常','別話題','差','正例','負例','両方向','BOS一致','共通位置','bytes','正解','A履歴','B履歴'],[]],
        ['固定負例上の平均分布',['系列','更新','対象','別周期','EOS','LF','空白','数字','日本語字含有','entropy'],[]],
        ['実行コスト',['系列','更新','入力','UL位置','forward/backward各','CPU秒','wall秒','RSS KiB','clip回数','更新経路L2'],[]],
        ['固定batch勾配',['系列','更新','CE','UL','CE norm','UL norm','0.1 UL norm','合成','cos'],[]]]
    for v in results:
        a,k=v['arm'],v['k']
        d=read(root/f'{a}-{k}.json.gz')
        g=read(root/f'grad-{a}-{k}.json')
        good={w['id'] for w in d['caps'] if labels[key(w)]['caption']}
        v.update(overlap=[len(good&s) for s in [old17,old21,original]],lost=sorted(original-good),new=sorted(good-original),success=sorted(good))
        for tag in ['one','two','harmful','topic','validEOS']:
            v[tag]=sum(labels[key(w)][tag] for w in d['rows'])
        c=v['cost'];p=v['mass']
        sections[0][2].append([a,k,c['targets'],v['mean'].get('ce','—'),v['ul'],p['p'],v['greedy'],v['bpb'],v['hist'][int(a=='B')+1],v['caption'],len(good),v['harmful']])
        sections[1][2].append([a,k,v['bpb'],v['wrong'],v['wrong']-v['bpb'],v['positive'],v['negative'],v['crossBoth'],v['bos'],v['common'],v['byte'],*v['hist']])
        sections[2][2].append([a,k,*[p[f] for f in ['p','others','eos','lf','space','digits','content','entropy']]])
        sections[3][2].append([a,k,*[c[f] for f in ['inputs','n','passes','cpu','wall']],v['rss'],c['clip'],c['delta']])
        sections[4][2].append([a,k,*[g[f] for f in ['ce','ul','main','negative','weighted','total','cos']]])
    save('SCORED.json',results)
    (root/'TABLES.md').write_text('\n\n'.join('## '+title+'\n\n'+table(head,rows) for title,head,rows in sections)+'\n')
    print([(v['arm'],v['k'],len(v['success']),v['harmful']) for v in results])
if __name__=='__main__':render()
