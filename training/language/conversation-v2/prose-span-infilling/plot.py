"""Create a reproducible SVG of the shared training curves."""
import html

from study import ROOT, common

def chart(points,title,x_label,x_field,y_label,upper):
    left,top,width,height=60,34,385,188
    colors={'A':'#1e59a4','B':'#a44a14'}
    xmax=max(p[x_field] for data in points.values() for p in data)
    out=[f'<text x="{left}" y="19" font-size="15" font-weight="bold">{html.escape(title)}</text>',
         f'<text x="15" y="{top+height/2}" font-size="10" transform="rotate(-90 15 {top+height/2})">{html.escape(y_label)}</text>']
    for i in range(5):
        y=top+height*(1-i/4)
        out.extend((f'<path d="M {left} {y} h {width}" stroke="#dce2e8"/>',
                    f'<text x="{left-10}" y="{y+3}" text-anchor="end" font-size="10">{upper*i/4:g}</text>'))
    for i in range(5):
        x=left+width*i/4
        out.append(f'<text x="{x}" y="{top+height+17}" text-anchor="middle" font-size="10">{xmax*i/4:,.1f}</text>')
    out.append(f'<text x="{left+width/2}" y="{top+height+37}" text-anchor="middle" font-size="11">{html.escape(x_label)}</text>')
    for arm,data in points.items():
        coord=[(left+width*p[x_field]/xmax,top+height*(1-p['y']/upper)) for p in data]
        xy=' '.join(f'{x:.2f},{y:.2f}' for x,y in coord)
        color=colors[arm]
        out.append(f'<polyline points="{xy}" fill="none" stroke="{color}" stroke-width="2"/>')
        out.extend(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3" fill="{color}"/>' for x,y in coord)
    return ''.join(out)

def main():
    arms=common.read(ROOT/'RESULTS.json')['groups']
    panels=[]
    for i,(title,field,x_label,key,y_label,upper) in enumerate((
        ('独立本文の予測精度','teachers','累積教師数（百万）','bpb','bits per byte',5),
        ('独立本文の予測精度','cpu','累積CPU時間（分）','bpb','bits per byte',5),
        ('短文の自然な補完','teachers','累積教師数（百万）','caption','自然caption件数',32),
        ('欠落語句の復元教師予測','teachers','累積教師数（百万）','restore','bits per byte',5),
    )):
        points={}
        for arm,rows in arms.items():
            points[arm]=[
                dict(teachers=r['cost']['teachers']/1e6,cpu=r['cost']['cpu']/60,
                     y=r['new']['bpb'] if key=='bpb' else
                       len(r['fixed']['caption']['caption_ids']) if key=='caption' else r['restoration']['all']['conditions']['correct']['bpb'])
                for _,r in sorted(rows.items(),key=lambda x:int(x[0]))
            ]
        if key in ('bpb','restore'):
            upper=max(upper,max(p['y'] for data in points.values() for p in data))
        x=20+470*(i%2)
        y=43+275*(i//2)
        panels.append(f'<g transform="translate({x} {y})">{chart(points,title,x_label,field,y_label,upper)}</g>')
    title='通常CEと文単位マスク復元を組み込んだ学習曲線'
    common.output('LEARNING_CURVE.svg').write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="600" viewBox="0 0 960 600">'
        f'<title>{title}</title><rect width="960" height="600" fill="white"/>'
        f'<g font-family="sans-serif" fill="#17202a"><text x="22" y="26" font-size="18">{title}</text>'
        '<text x="675" y="26" font-size="14" fill="#1e59a4">● A 通常CE</text>'
        '<text x="780" y="26" font-size="14" fill="#a44a14">● B 復元併用</text>'
        + ''.join(panels)+'</g></svg>\n')

if __name__=='__main__':
    main()
