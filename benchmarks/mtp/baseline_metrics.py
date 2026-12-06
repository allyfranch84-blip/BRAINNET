"""Offline numeric receipt for an Ollama terminal response; no inference or storage."""
import json
import sys


class InvalidReceipt(ValueError):
    pass


def measure_terminal(receipt):
    """Use server-reported counts/durations only. Missing measurements stay None."""
    if not isinstance(receipt, dict) or receipt.get('done') is not True or 'error' in receipt:
        raise InvalidReceipt('expected successful terminal receipt')

    def number(key):
        value = receipt.get(key)
        if value is None:
            return None
        if type(value) is not int or value < 0:
            raise InvalidReceipt('invalid numeric field: ' + key)
        return value

    def rate(count, duration):
        return count * 1e9 / duration if count is not None and duration else None

    generated = number('eval_count')
    evaluated = number('prompt_eval_count')
    total = number('total_duration')
    load = number('load_duration')
    prompt = number('prompt_eval_duration')
    generation = number('eval_duration')
    if total is not None and any(v is not None and v > total for v in (load, prompt, generation)):
        raise InvalidReceipt('stage duration exceeds total')
    return {
        'output_tokens': generated,
        'prompt_tokens_reported': evaluated,
        'total_ns': total,
        'load_ns': load,
        'prompt_ns': prompt,
        'generation_ns': generation,
        'generation_tokens_per_s': rate(generated, generation),
        'end_to_end_tokens_per_s': rate(generated, total),
        'ttft_ns': None,
        'speculative_acceptance': None,
    }


if __name__ == '__main__':
    # Accept only a small, already captured terminal receipt on stdin.
    raw = sys.stdin.read(65537)
    if len(raw) > 65536:
        raise SystemExit('receipt exceeds size limit')
    try:
        result = measure_terminal(json.loads(raw))
    except (ValueError, OverflowError):
        raise SystemExit('invalid receipt') from None
    print(json.dumps(result, allow_nan=False))
