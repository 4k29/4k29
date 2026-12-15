from policy import *
import random
def pack(code,name,items):
    rows=[];mapping={}
    for i,(prompt,v,loc) in enumerate(items):
        uid=common.sha(f'{code}|{i}|{prompt}|{v["hex"]}'.encode())[:12]
        mapping[uid]=loc
        rows.append(dict(id=uid,prompt=prompt,text=bytes.fromhex(v['hex']).decode(errors='replace')))
    random.Random(154).shuffle(rows)
    sig=common.sha(json.dumps(rows,sort_keys=True).encode())
    panel=dict(code=code,name=name,sha=sig,rows=rows)
    payload=json.dumps(panel,ensure_ascii=False).replace('<',r'\u003c')
    html=(root/'rating.html').read_text().replace('__PAYLOAD__',payload)
    (root/(code+'.html')).write_text(html)
    save(code+'.key.json',dict(panel=sig,mapping=mapping))
if __name__=='__main__':
    pack('calibration','校正',[(v['prompt'],v,i) for i,v in enumerate(read(root/'CALIBRATION.json'))])
    pack('pilot','本採点（校正完了後）',[(v['prompt'],w,[i,j]) for i,v in enumerate(read(root/'PILOT.json.gz')) for j,w in enumerate(v['outputs'])])
