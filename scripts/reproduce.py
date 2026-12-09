#!/usr/bin/env python3
"""Recompute published tables from recorded scores and tool events. No model calls."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[1]
ARMS = ('bare', 'v1', 'v2')

def read(path):
    return json.loads(path.read_text())

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def csv_write(path, rows):
    with path.open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'reproduced')
    args = parser.parse_args()
    out = args.output; out.mkdir(parents=True, exist_ok=True)
    ev = ROOT / 'evaluation'
    for original, expected in read(ev / 'source-checksums.json')['original_workspace_files'].items():
        assert digest(ev / Path(original).name) == expected, original
    manifest = read(ev / 'manifest.json')
    assert digest(ev / 'manifest.json') == (ev / 'manifest.sha256').read_text().strip()
    assert digest(ev / 'split-v1.json') == (ev / 'split-v1.sha256').read_text().split()[0]
    for arm, dirname in [('v1', 'excel-formula-repair'), ('v2', 'excel-formula-repair-v2')]:
        for filename, expected in manifest['skill_sha256'][arm].items():
            assert digest(ROOT / 'skills' / dirname / filename) == expected, filename
    source = read(ev / 'results.json')
    jobs = source['jobs']; assert len(jobs) == 120
    assert {x['key'] for x in jobs} == {x['key'] for x in manifest['jobs']}
    assert len({x['key'] for x in jobs}) == len(jobs)
    assert Counter(x['arm'] for x in jobs) == dict.fromkeys(ARMS, 40)
    assert Counter(x['task_id'] for x in jobs) == {x['id']: 6 for x in manifest['tasks']}
    paired_inputs = defaultdict(set)
    recorded = {x['job']: x for x in read(ev / 'analysis.json')['rows']}
    traces = {x['job']: x for x in read(ev / 'tool-events.json')['runs']}
    assert set(traces) == set(recorded) == {x['key'] for x in jobs}
    rows = []; replay = []
    for job in jobs:
        result = job['result']; score = result['official_score']; t = traces[job['key']]
        paired_inputs[job['task_id']].add(job['input_sha256'])
        assert t['input_sha256'] == job['input_sha256']
        assert result['model_run_verified'] and result['task_success'] in (0, 1)
        if score is None:
            assert result['task_success'] == 0 and 'without_submission' in result['outcome']
        else:
            assert score['not_graded'] == score['missing_outputs'] == 0
            assert score['accuracy'] == result['task_success']
        events = t['calls']
        tool_seconds = round(sum(x['seconds'] for x in events), 3)
        python_errors = sum(x['exit_code'] not in (None, 0) for x in events)
        assert len(events) == result['tool_calls']
        assert tool_seconds == recorded[job['key']]['tool_execution_seconds']
        assert python_errors == recorded[job['key']]['python_errors']
        assert t['usage']['inputTokens'] == recorded[job['key']]['input_tokens']
        assert t['usage']['outputTokens'] == recorded[job['key']]['output_tokens']
        for flag in ('skill_read_observed', 'helper_use_observed'):
            assert any(x[flag] for x in events) == recorded[job['key']][flag]
        replay.append({'job': job['key'], 'arm': job['arm'], 'tool_calls': len(events),
                       'tool_execution_seconds': tool_seconds, 'python_errors': python_errors,
                       'elapsed_seconds': t['elapsed_seconds'],
                       'input_tokens': t['usage']['inputTokens'], 'output_tokens': t['usage']['outputTokens']})
        rows.append({'job': job['key'], 'task': job['task_id'], 'group': job['group'],
                     'category': job['category'], 'arm': job['arm'], 'repeat': job['repeat'],
                     'full_pass': int(result['task_success']), 'submitted': int(score is not None),
                     'target_pass': int(score is not None and score['modification_accuracy'] == 1
                                        and score['modification_failure_count'] == 0),
                     'target_score': score['modification_accuracy'] if score else 0,
                     'preservation_pass': int(score is not None and score['regression_accuracy'] == 1),
                     'preserved_incomplete': int(score is not None and score['regression_accuracy'] == 1
                                                and score['modification_accuracy'] < 1),
                     'budget_exhausted': int(result['outcome'].startswith('budget_exhausted')),
                     'seconds': result['seconds'], 'tool_calls': result['tool_calls']})
    assert len(paired_inputs) == 20 and all(len(v) == 1 for v in paired_inputs.values())
    summary = []
    for arm in ARMS:
        r = [x for x in rows if x['arm'] == arm]; n = len(r)
        summary.append({'arm': arm, 'runs': n, 'full_passes': sum(x['full_pass'] for x in r),
                        'full_pass_rate': sum(x['full_pass'] for x in r) / n,
                        'target_only_pass_rate': sum(x['target_pass'] for x in r) / n,
                        'mean_target_check_score': sum(x['target_score'] for x in r) / n,
                        'preservation_passes': sum(x['preservation_pass'] for x in r),
                        'preserved_incomplete_runs': sum(x['preserved_incomplete'] for x in r),
                        'submitted': sum(x['submitted'] for x in r),
                        'budget_exhausted': sum(x['budget_exhausted'] for x in r),
                        'median_seconds': statistics.median(x['seconds'] for x in r),
                        'total_tool_calls': sum(x['tool_calls'] for x in r)})
    supplemental = {x['arm']: x for x in read(ev / 'supplementary-metrics.json')['summary']}
    for s in summary:
        assert s['full_passes'] == source['summary'][s['arm']]['passes']
        assert s['target_only_pass_rate'] == supplemental[s['arm']]['target_only_complete_rate']
        assert abs(s['mean_target_check_score'] - supplemental[s['arm']]['target_score_macro_mean_all_runs_missing_as_zero']) < 1e-12
    csv_write(out / 'main_table.csv', summary); csv_write(out / 'per_run.csv', rows); csv_write(out / 'trace_metrics.csv', replay)
    grouped = []
    for dim in ('repeat', 'group', 'category'):
        for arm in ARMS:
            for key in sorted({str(x[dim]) for x in rows}):
                selected = [x for x in rows if x['arm'] == arm and str(x[dim]) == key]
                grouped.append({'dimension': dim, 'value': key, 'arm': arm, 'runs': len(selected),
                                'passes': sum(x['full_pass'] for x in selected),
                                'pass_rate': sum(x['full_pass'] for x in selected) / len(selected)})
    csv_write(out / 'grouped_results.csv', grouped)
    md = ['| Condition | Full-task success | Target-only pass | Mean target score | Preservation passes |',
          '|---|---:|---:|---:|---:|']
    for s in summary:
        md.append(f"| {s['arm']} | {s['full_passes']}/40 ({s['full_pass_rate']:.1%}) | {s['target_only_pass_rate']:.1%} | {s['mean_target_check_score']:.1%} | {s['preservation_passes']}/40 |")
    md.extend(['', 'Target-only metrics are post-hoc. All denominators are 40. Missing submissions count as zero in these aggregates.',
               'Preservation uses the upstream reported accuracy and its rounding/threshold behavior, not a claim of zero cell differences.',
               '20 tasks come from three workbook groups; 40 runs per arm are not 40 independent tasks.',
               'Local LibreOffice adaptation. Statistics replay performs no inference, recalculation or regrading.'])
    (out / 'main_table.md').write_text('\n'.join(md) + '\n')
    (out / 'verification.json').write_text(json.dumps({'runs': 120, 'tasks': 20, 'frozen_skill_hashes_match': True,
       'same_six_inputs_per_task': True, 'scores_match_recorded_summaries': True,
       'trace_metrics_match_recorded_analysis': True, 'model_calls': 0, 'regrading': False}, indent=2) + '\n')
    print('\n'.join(md)); print(f'\nWrote verified tables to {out}')

if __name__ == '__main__':
    main()
