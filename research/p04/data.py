"""Authenticated local data, exposed only up to the requested phase boundary."""
from dataclasses import dataclass
from decimal import Decimal
import hashlib
from itertools import islice
import json
from pathlib import Path

from research.p03.engine import FRAMES, Historical, SYMBOLS, START

STEP = 1800
DAY = 86400
EVAL = START + 100 * DAY
DEVELOPMENT_END = EVAL + 10512 * STEP
VALIDATION_END = DEVELOPMENT_END + 3504 * STEP
ARCHIVE = 'ff220f74984355489e20ee57f39be8fee21bd578f972bd8764864c1bf678a45e'


@dataclass(frozen=True)
class Partition:
    start: int
    end: int

    def decisions(self):
        return range(self.start+STEP, self.end-24*STEP, STEP)

    def contains_trade(self, opened, hours):
        return self.start <= opened and opened+hours*3600 < self.end


def partition(name):
    if name == 'development':
        return Partition(EVAL, DEVELOPMENT_END)
    if name == 'validation':
        return Partition(DEVELOPMENT_END, VALIDATION_END)
    raise ValueError('PHASE_NOT_AUTHORIZED')


class Bars:
    def __init__(self, rows, step):
        self.step = step
        self.rows = tuple(tuple(row) for row in rows)
        self.first = self.rows[0][0] if self.rows else 0
        if any(row[0] != self.first+i*step for i,row in enumerate(self.rows)):
            raise ValueError('BAR_GRID')
        columns = list(zip(*(row[1:6] for row in self.rows)))
        self.o, self.h, self.l, self.c, self.v = (
            tuple(map(Decimal,col)) for col in columns) if columns else ((),)*5

    def index(self, end):
        i, extra = divmod(end-self.first,self.step)
        if extra or not 0 <= i < len(self.rows):
            return None
        return i

    def window(self, end):
        i = self.index(end)
        if i is None or i < 599:
            return []
        return self.rows[i-599:i+1]

    def bar(self, opened):
        i = self.index(opened+self.step)
        if i is not None:
            return self.o[i], self.h[i], self.l[i], self.c[i]


def load(root, archive, phase):
    end = partition(phase).end
    with Path(archive).open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest() != ARCHIVE:
            raise ValueError('ARCHIVE_HASH')
    source = Historical(root)
    result = {}
    for symbol in SYMBOLS:
        frames = {}
        for step,name in FRAMES.items():
            label = f'canonical/{symbol}/{name}.jsonl'
            path = (source.root/label).resolve()
            if not path.is_relative_to(source.root):
                raise ValueError('SOURCE_PATH')
            count = (end-START)//step
            # Verify all bytes, then decode only the permitted prefix from the same file.
            with path.open('rb') as stream:
                if hashlib.file_digest(stream,'sha256').hexdigest() != source.artifacts[label]:
                    raise ValueError('CANONICAL_HASH')
                stream.seek(0)
                rows = [json.loads(line) for line in islice(stream,count)]
            if len(rows) != count or rows[0][0] != START+step or rows[-1][0] != end:
                raise ValueError('PREFIX_COVERAGE')
            frames[step] = Bars(rows,step)
        result[symbol] = frames
    return result
