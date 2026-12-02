"""Deterministic small Japanese lexicon with lossless UTF-8 byte fallback."""
from collections import Counter
import math
import re

SPECIALS = {'pad': 0, 'bos': 1, 'eos': 2, 'speaker_a': 3, 'speaker_b': 4, 'reserved_turn': 5}
SIZE = 3997
HAN = re.compile(r'[一-龯々〆]')
KANA = re.compile(r'[ァ-ヺー]')
JAPANESE = re.compile(r'[一-龯々〆ぁ-ゖァ-ヺー]+')

def fit(texts):
    chars, counts = Counter(), Counter()
    for text in texts:
        chars.update(text)
        for run in JAPANESE.findall(text):
            for width in range(2, 7):
                counts.update(run[i:i + width] for i in range(len(run) - width + 1))
    glyphs = [c for c, _ in sorted(chars.items(), key=lambda item: (-item[1], item[0]))
              if len(c.encode()) > 1][:2350]
    bands = [[], [], []]
    for word, n in counts.items():
        if n < 4:
            continue
        han, kana = HAN.fullmatch(word[0]), KANA.fullmatch(word[0])
        if han and HAN.fullmatch(word[-1]) and all(HAN.fullmatch(c) for c in word):
            band = 0
        elif kana and all(KANA.fullmatch(c) for c in word):
            band = 1
        else:
            if len(word) > 4:
                continue
            band = 2
        # A longer fragment must recur in its own right. Penalize fragments
        # ubiquitous inside a single more frequent extension.
        extension = max((counts[word + c] for c in ('の', 'に', 'を', 'と', 'し', 'る', 'た', 'て')), default=0)
        score = n * math.log2(len(word) + 1) * (1 - .35 * extension / n)
        bands[band].append((-score, word))
    nlex = SIZE - 262 - len(glyphs)
    vocab, used = [], set()
    for group, quota in zip(bands, (nlex * 45 // 100, nlex * 20 // 100, nlex), strict=True):
        for _, word in sorted(group)[:min(quota, nlex - len(vocab))]:
            vocab.append(word)
            used.add(word)
    if len(vocab) < nlex:
        vocab.extend(word for _, word in sorted(sum(bands, [])) if word not in used)
    pieces = [b''] * 6 + [bytes([i]) for i in range(256)]
    pieces.extend(x.encode() for x in glyphs + vocab[:nlex])
    assert len(pieces) == SIZE and len(set(pieces[6:])) == SIZE - 6
    return dict(schemaVersion=1, specials=SPECIALS, bytes=[p.hex() for p in pieces],
                segmentation='longest Unicode lexicon match; character then UTF-8 bytes', glyphs=len(glyphs))

class Encoder:
    def __init__(self, spec):
        self.pieces = list(map(bytes.fromhex, spec['bytes']))
        self.by_initial = {}
        for i, piece in enumerate(self.pieces[262:], 262):
            word = piece.decode()
            self.by_initial.setdefault(word[0], {})[word] = i
        self.widths = {key: max(map(len, words)) for key, words in self.by_initial.items()}

    def __call__(self, text):
        out = []
        i = 0
        while i < len(text):
            c = text[i]
            words = self.by_initial.get(c, {})
            for width in range(min(self.widths.get(c, 0), len(text) - i), 0, -1):
                token = words.get(text[i:i + width])
                if token is not None:
                    out.append(token)
                    i += width
                    break
            else:
                out.extend(6 + n for n in c.encode())
                i += 1
        return out
