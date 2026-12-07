"""Render the declared budget checkpoints, including the 2M main reference."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parent
points=json.loads((ROOT/'RESULTS.json').read_text())['points']
rows=list(points.values())
x=[r['targets']/1_000_000 for r in rows]
fig,axes=plt.subplots(2,1,figsize=(8,7),sharex=True,layout='constrained')
bpb,counts=axes
for label,series,color in (
    ('Fixed prose (18)', [r['regression']['fixed']['bpb'] for r in rows], '#22577a'),
    ('Independent prose (43)', [r['independent']['bpb'] for r in rows], '#8c3c14'),
):
    bpb.plot(x,series,'o-',color=color,label=label)
bpb.set_ylabel('Bits per byte (lower is better)')
for label,series,marker,color in (
    ('Natural caption / 32', [len(r['regression']['caption']['natural_caption']) for r in rows], 'o', '#22577a'),
    ('Natural new sentence / 43', [r['independent']['labels'].get('one',0) for r in rows], 's', '#8c3c14'),
    ('Connected new sentences / 43', [r['independent']['labels'].get('two',0) for r in rows], '^', '#556b2f'),
):
    counts.plot(x,series,marker=marker,lw=1.8,ms=6,label=label,color=color)
counts.set_ylabel('Successful inputs')
counts.set_xlabel('Cumulative optimizer targets (millions)')
counts.set_xticks([0,.5,1,2,4,6])
for ax in axes:
    ax.axvline(x[3],color='#999999',ls=':',lw=1.2)
    ax.grid(axis='y',alpha=.22)
    ax.spines[['right','top']].set_visible(False)
    ax.legend(frameon=False)
fig.suptitle('One-pass Japanese foundation training')
matplotlib.rcParams['svg.hashsalt']='one-pass-144'
fig.savefig(ROOT/'LEARNING_CURVE.svg',metadata={'Date':None})
svg=ROOT/'LEARNING_CURVE.svg'
svg.write_text('\n'.join(line.rstrip() for line in svg.read_text().splitlines())+'\n')
