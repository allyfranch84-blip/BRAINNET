"""Bounded, opt-in statistical regulation for the quarantined GENESE laboratory."""
from collections import Counter, deque
from hashlib import blake2s
from math import log2
import re

BLOCK = 128
BUCKETS = 64
PATIENCE = 3


def _symbols(text):
    for match in re.finditer(r'\w+|[^\w\s]', text.casefold()):
        yield int.from_bytes(blake2s(match[0].encode('utf-8'), digest_size=2).digest(), 'little') % BUCKETS


def _loss(train, test):
    pairs = Counter(zip(train, train[1:]))
    contexts = Counter(train[:-1])
    return sum(-log2((pairs[a, b]+.5)/(contexts[a]+BUCKETS*.5))
               for a, b in zip(test, test[1:]))/(len(test)-1)


class SpontaneousRegulation:
    """Score unseen blocks before training; no semantic or operational memory writes."""
    def __init__(self):
        self._blocks = deque(maxlen=3)
        self._pending = []
        self._stagnant = 0
        self._index = 0
        self._last_loss = None
        self.quiet = False

    def observe(self, text):
        receipts = []
        if self.quiet:
            return receipts
        for symbol in _symbols(text):
            self._pending.append(symbol)
            if len(self._pending) < BLOCK:
                continue
            block, self._pending = self._pending, []
            self._index += 1
            row = {'block': self._index, 'samples': BLOCK, 'origin': 'UNVERIFIED_GENERATED',
                   'semantic_verified': False, 'action_authorized': False}
            if len(self._blocks) < 3:
                row['state'] = 'CALIBRATING'
            else:
                history = [v for b in self._blocks for v in b]
                recent = _loss(self._blocks[-1], block)
                accumulated = _loss(history, block)
                gain = recent-accumulated
                shift = self._last_loss is not None and accumulated-self._last_loss > 1.0
                if shift:
                    state = 'DISTRIBUTION_CHANGE_CANDIDATE'
                    self._stagnant = 0
                    self._blocks.clear()
                elif accumulated < .5:
                    state = 'REDUNDANT'
                    self._stagnant += 1
                elif (gain > .15 and accumulated < log2(BUCKETS)-.5
                      and (self._last_loss is None or self._last_loss-accumulated > .05)):
                    state = 'PREDICTIVE_GAIN'
                    self._stagnant = 0
                else:
                    state = 'NO_DEMONSTRATED_PROGRESS'
                    self._stagnant += 1
                self._last_loss = None if shift else accumulated
                row.update(state=state, recent_bits=round(recent, 6),
                           accumulated_bits=round(accumulated, 6), gain_bits=round(gain, 6),
                           stagnant_blocks=self._stagnant)
                self.quiet = self._stagnant >= PATIENCE
            self._blocks.append(block)
            row['quiet'] = self.quiet
            receipts.append(row)
            if self.quiet:
                break
        return receipts
