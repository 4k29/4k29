"""Align inherited windows by source coordinate; add history without new targets."""
import bisect
from collections import Counter, defaultdict
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PARENT = ROOT.parent / 'prose-tokenizer'
sys.path.insert(0, str(PARENT))
import common

common.ROOT = ROOT

def freeze():
    docs = common.read(PARENT / 'TRAIN.json.gz')
    schedule = common.read(PARENT / 'SCHEDULE.json.gz')
    spec = common.read(ROOT.parent / 'data/tokenizer.json')
    pieces = [bytes.fromhex(v) for v in spec['bytes']]
    grouped = defaultdict(list)
    for batch in schedule:
        for ident, offset, size, tokens, _ in batch['rows']:
            grouped[ident].append((offset,size,tokens))
    plans = {}
    totals = defaultdict(Counter)
    lengths = []
    sentence_counts = []
    for ident, windows in grouped.items():
        document = docs[ident]
        raw = document['text'].encode()
        assert common.sha(raw) == document['sha']
        source = document['source']
        ct = totals[source]
        ct['records'] += 1
        ct['split_records'] += len(windows)>1
        ct['windows'] += len(windows)
        prior = []
        end = 0
        sentence_ends = [len(document['text'][:m.end()].encode()) for m in re.finditer('[。！？]',document['text'])]
        sentence_counts.append(len(sentence_ends))
        ct['sentence_boundaries'] += len(sentence_ends)
        for offset,size,tokens in windows:
            assert offset == end
            end += size
            assert b''.join(pieces[t] for t in tokens)==raw[offset:end]
            assert tokens[0]==1 and (2 not in tokens or end==len(raw))
            lengths.append(len(tokens)-1)
            ct['teacher'] += len(tokens)-1
            ct['teacher_bytes'] += size
            ct['lost_left_windows'] += offset>0
            ct['split_sentences'] += 0<offset<len(raw) and offset not in sentence_ends
            at = offset
            missing = []
            for token in tokens[1:]:
                j = bisect.bisect_right(sentence_ends,at)-1
                start = sentence_ends[j-1] if j>0 else 0
                eligible = j>=0 and token!=2
                ct['previous_complete_available'] += eligible and start>=offset
                ct['previous_complete_missing'] += eligible and start<offset
                ct['no_previous_sentence_in_record'] += not eligible and token!=2
                missing.append(start if eligible and start<offset else None)
                at += len(pieces[token])
            if prior:
                missing_starts = [m for m in missing if m is not None]
                if missing_starts:
                    # Retain all original-window body tokens in addition to the
                    # bounded source suffix. Split only the current target block.
                    n = min(96, len(prior), 257-min(128,len(tokens)-1))
                    p = prior[-n:]
                    at = offset - sum(len(pieces[t]) for t in p)
                    first = min(257-n, len(tokens)-1)
                    if at <= max(missing_starts):
                        recovered = sum(m is not None and at<=m for m in missing[:first])
                        if recovered:
                            plans[(ident,offset)] = [p, first]
                            ct['new_complete'] += recovered
                            ct['changed_targets'] += first
                            ct['added_prior_input'] += n
            prior.extend(t for t in tokens[1:] if t!=2)
        assert end==len(raw)
    common.save('CONTEXT.json.gz',[[i,o,p,n] for (i,o),(p,n) in plans.items()])
    common.save('AUDIT.json',dict(source=totals, total_records=len(grouped), records_with_unique_family=len({d['family'] for d in docs.values()}),mean_window=statistics.mean(lengths), median_window=statistics.median(lengths),mean_sentences=statistics.mean(sentence_counts),median_sentences=statistics.median(sentence_counts),
        scope='One certified corpus record. No stitching of records or unobserved source history. Sentence ends use Japanese full stops and exclamation/question marks.'))
    print(dict(totals),len(plans))

if __name__=='__main__':
    freeze()
