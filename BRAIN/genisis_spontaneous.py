"""Opt-in, local-only spontaneous generation laboratory. No operational memory writes."""
import argparse
from collections import Counter
import http.client
import json
import math
import os
from pathlib import Path
import re
import time
import uuid

MODEL = 'qwen3:0.6b'
MAX_BYTES = 32 * 1024 * 1024
MAX_LINE = 64 * 1024


def local_stream(payload, port):
    # Literal loopback; no redirects, proxy, external tools, or user context.
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=15)
    try:
        conn.request('POST', '/api/generate', json.dumps(payload),
                     {'Content-Type': 'application/json'})
        response = conn.getresponse()
        if response.status != 200:
            detail = response.read(2048).decode('utf-8', errors='replace')
            try:
                parsed = json.loads(detail)
                if isinstance(parsed, dict):
                    detail = str(parsed.get('error', detail))
            except ValueError:
                pass
            raise RuntimeError('HTTP_' + str(response.status) + ': ' + detail[:160])
        while True:
            line = response.readline(MAX_LINE + 1)
            if not line:
                break
            if len(line) > MAX_LINE:
                raise ValueError('ROW_TOO_LARGE')
            yield line.decode('utf-8')
    finally:
        conn.close()


def collect(path, *, port=11435, rounds=16, seconds=300, tokens=128,
            temperature=1.0, seed=42, stream=local_stream, clock=time.monotonic, regulated=False):
    if (type(port) is not int or port not in (11434, 11435)
            or type(rounds) is not int or not 1 <= rounds <= 100
            or type(seconds) is not int or not 1 <= seconds <= 3600
            or type(tokens) is not int or not 1 <= tokens <= 256
            or not math.isfinite(temperature) or not 0 <= temperature <= 2
            or type(seed) is not int or not 0 <= seed <= 2147483547):
        raise ValueError('INVALID_BUDGET')
    regulator = None
    if regulated:
        from genisis_regulation import SpontaneousRegulation
        regulator = SpontaneousRegulation()
    start = clock()
    tail = '\n'
    status = 'ROUND_LIMIT'
    empty = completed = size = 0
    error_detail = None
    with Path(path).open('xb') as file:
        def record(row, *, final=False):
            nonlocal size
            line = (json.dumps(row, ensure_ascii=True, separators=(',', ':'))+'\n').encode()
            if size + len(line) > MAX_BYTES - (0 if final else 1024):
                raise OverflowError('ARCHIVE_LIMIT')
            file.write(line)
            file.flush()
            size += len(line)
        record({'kind':'start', 'schema':'genisis.spontaneous.v1', 'model':MODEL,
                'trust':'UNVERIFIED_GENERATED', 'rounds':rounds, 'seconds':seconds,
                'tokens_per_round':tokens, 'temperature':temperature, 'seed':seed})
        try:
            for i in range(rounds):
                if clock()-start >= seconds:
                    status = 'TIME_LIMIT'
                    break
                payload = {'model':MODEL, 'prompt':tail, 'raw':True, 'stream':True,
                           'options':{'num_predict':tokens, 'num_ctx':2048,
                                      'temperature':temperature, 'seed':seed+i}}
                record({'kind':'request', 'round':i, 'payload':payload})
                text = ''
                done = False
                rows = stream(payload, port)
                try:
                    for raw in rows:
                        record({'kind':'response', 'round':i, 'raw':raw})
                        row = json.loads(raw)
                        if not isinstance(row, dict) or row.get('error'):
                            raise ValueError('INVALID_MODEL_RESPONSE')
                        part = row.get('response', '')
                        if not isinstance(part, str):
                            raise ValueError('INVALID_TEXT')
                        text += part
                        if row.get('done') is True:
                            done = True
                            break
                        if clock()-start >= seconds:
                            break
                finally:
                    close = getattr(rows, 'close', None)
                    if callable(close):
                        close()
                if not done:
                    status = 'TIME_LIMIT' if clock()-start >= seconds else 'INCOMPLETE_RESPONSE'
                    break
                completed += 1
                empty = empty+1 if not text.strip() else 0
                if empty >= 3:
                    status = 'NO_TEXT'
                    break
                if regulator is not None:
                    for receipt in regulator.observe(text):
                        record({'kind':'regulation', 'round':i, **receipt})
                    if regulator.quiet:
                        status = 'QUIESCENT'
                        break
                tail = (tail+text)[-1024:] or '\n'
        except KeyboardInterrupt:
            status = 'STOPPED'
        except OverflowError:
            status = 'ARCHIVE_LIMIT'
        except Exception as exc:
            status = 'ERROR_'+type(exc).__name__
            error_detail = ''.join(c if c.isprintable() and ord(c) < 128 else '?' for c in str(exc))[:160]
        record({'kind':'end', 'status':status, 'completed_rounds':completed,
                'seconds_elapsed':round(clock()-start,3), 'error_detail':error_detail}, final=True)
    return {'status':status, 'completed_rounds':completed, 'archive':str(path),
            'error_detail':error_detail}


def predictability(text):
    """Held-out unigram vs bigram log loss; no semantic or consciousness claim."""
    words = re.findall(r'\w+|[^\w\s]', text.casefold())
    if len(words) < 40:
        return {'status':'INSUFFICIENT_DATA', 'tokens':len(words)}
    split = len(words)//2
    train, test = words[:split], words[split:]
    vocabulary = set(train)
    test = [w if w in vocabulary else None for w in test]
    v = len(vocabulary)+1
    counts = Counter(train)
    pairs = Counter(zip(train, train[1:]))
    contexts = Counter(train[:-1])
    unigram = sum(-math.log2((counts[w]+1)/(len(train)+v)) for w in test)/len(test)
    bigram = sum(-math.log2((pairs[a,b]+1)/(contexts[a]+v))
                 for a,b in zip(test,test[1:]))/(len(test)-1)
    return {'status':'MEASURED', 'tokens':len(words), 'vocabulary':len(vocabulary),
            'unigram_bits':round(unigram,6), 'bigram_bits':round(bigram,6),
            'predictive_gain_bits':round(unigram-bigram,6),
            'semantic_verified':False, 'learning_verified':False}


def analyze(path):
    if Path(path).stat().st_size > MAX_BYTES:
        raise ValueError('ARCHIVE_LIMIT')
    text = []
    end = None
    with Path(path).open(encoding='utf-8') as file:
        first = json.loads(next(file))
        if first.get('schema') != 'genisis.spontaneous.v1':
            raise ValueError('INVALID_ARCHIVE')
        for line in file:
            row = json.loads(line)
            if row.get('kind') == 'response':
                part = json.loads(row['raw']).get('response', '')
                if isinstance(part, str):
                    text.append(part)
            elif row.get('kind') == 'end':
                end = row.get('status')
    return {'archive_status':end or 'INCOMPLETE', 'trust':'UNVERIFIED_GENERATED',
            'statistics':predictability(''.join(text))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--analyze', type=Path)
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--regulated', action='store_true', help='Stop generation when predictive progress is not demonstrated.')
    parser.add_argument('--rounds', type=int, default=16)
    parser.add_argument('--seconds', type=int, default=300)
    parser.add_argument('--tokens', type=int, default=128)
    parser.add_argument('--port', type=int, default=11435)
    parser.add_argument('--temperature', type=float, default=1.0)
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    if args.analyze and not args.run:
        result = analyze(args.analyze)
    elif args.run and not args.analyze:
        root = Path(os.getenv('LOCALAPPDATA') or Path.home()/'.local'/'share')/'BRAINNET'/'genisis_lab'
        root.mkdir(parents=True, exist_ok=True)
        path = root/(uuid.uuid4().hex+'.jsonl')
        result = collect(path, port=args.port, rounds=args.rounds, seconds=args.seconds,
                         tokens=args.tokens, temperature=args.temperature, seed=args.seed, regulated=args.regulated)
        result['analysis'] = analyze(path)
    else:
        parser.error('Choose exactly one: --run or --analyze PATH')
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == '__main__':
    main()
