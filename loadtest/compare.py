"""Compare k6 summary exports: python loadtest/compare.py <folder of before-N.json and after-N.json>."""
import json
import re
import sys
from pathlib import Path
from statistics import median

PAGE_METRIC = re.compile(r'^http_req_duration\{page:(\w+)\}$')


def read_run(path):
    metrics = json.loads(Path(path).read_text())['metrics']
    pages = {}
    for name, values in metrics.items():
        match = PAGE_METRIC.match(name)
        if match:
            page = match[1]
            pages[page] = {
                'med': values['med'], 'p95': values['p(95)'],
                'count': metrics[f'http_reqs{{page:{page}}}']['count'],
            }
    return {'pages': pages, 'failed': metrics['checks']['fails']}


def summarise(runs):
    """For each page, the middle run's figures and the range the medians covered."""
    pages = {}
    for page in runs[0]['pages']:
        results = [run['pages'][page] for run in runs]
        medians = [result['med'] for result in results]
        pages[page] = {
            'med': median(medians), 'low': min(medians), 'high': max(medians),
            'p95': median(result['p95'] for result in results),
            'count': median(result['count'] for result in results),
        }
    return {'pages': pages, 'failed': sum(run['failed'] for run in runs)}


def duration(milliseconds):
    return f'{milliseconds / 1000:.2f} s' if milliseconds >= 1000 else f'{milliseconds:.0f} ms'


def table(before, after):
    lines = [
        '| Page | Median before (range) | Median after (range) | p95 before | p95 after | Requests before | Requests after |',
        '| --- | --- | --- | --- | --- | --- | --- |',
    ]
    for page, old in before['pages'].items():
        new = after['pages'][page]
        spread = [f"{duration(r['med'])} ({duration(r['low'])} to {duration(r['high'])})" for r in (old, new)]
        cells = [page, *spread, duration(old['p95']), duration(new['p95']), str(old['count']), str(new['count'])]
        lines.append('| ' + ' | '.join(cells) + ' |')
    lines += ['', f"Failed requests: {before['failed']} before, {after['failed']} after."]
    return '\n'.join(lines)


def compare_directory(folder):
    sides = []
    for side in ('before', 'after'):
        files = sorted(Path(folder).glob(f'{side}-*.json'))
        if not files:
            raise ValueError(f'No {side}-*.json files in {folder}')
        sides.append(summarise([read_run(file) for file in files]))
    return table(*sides)


if __name__ == '__main__':
    print(compare_directory(sys.argv[1]))
