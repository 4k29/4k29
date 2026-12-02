"""Inputs and guarded atomic output for this study."""
import gzip
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
REPO = ROOT.parents[3]
sys.path[:0] = [str(BASE), str(BASE.parent)]
from new_tokenizer import Encoder as LegacyEncoder
from lexical import Encoder as LexicalEncoder

CORPUS = BASE / 'modern-corpus/next-foundation/corpus.jsonl.gz'

def output(name):
    path = (ROOT / name).resolve()
    if not path.is_relative_to(ROOT) or path == ROOT:
        raise ValueError('Output outside research directory')
    return path

def save(name, value):
    path = output(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode() + b'\n'
    if path.suffix == '.gz':
        data = gzip.compress(data, mtime=0)
    temp = output(str(path) + '.tmp')
    temp.write_bytes(data)
    temp.replace(path)

def read(path):
    raw = Path(path).read_bytes()
    return json.loads(gzip.decompress(raw) if Path(path).suffix == '.gz' else raw)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def source(path=CORPUS):
    with gzip.open(path, 'rt') as f:
        for row in map(json.loads, f):
            if row.get('split') == 'train' or (row.get('split') is None and row.get('source') == 'stair'):
                yield row

def tokenizer(arm):
    path = BASE / 'data/tokenizer.json' if arm == 'A' else ROOT / 'TOKENIZER-B.json'
    raw = path.read_bytes()
    spec = json.loads(raw)
    pieces = list(map(bytes.fromhex, spec['bytes']))
    assert len(pieces) == 3997 and all(not p for p in pieces[:6])
    assert pieces[6:262] == [bytes([i]) for i in range(256)]
    enc = LegacyEncoder(spec) if arm == 'A' else LexicalEncoder(spec)
    return enc, pieces, sha(raw)
