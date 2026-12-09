"""Post-hoc descriptive metrics from sealed results; no inference or grading.

Keeps the frozen primary endpoint intact. Target-only success deliberately omits
regression preservation and must never be labeled official benchmark success.
"""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STUDY = ROOT / 'efficient-20'


def main():
    source = STUDY / 'results.json'
    source_bytes = source.read_bytes()
    data = json.loads(source_bytes)
    rows = []
    for arm in ('bare', 'v1', 'v2'):
        jobs = [j for j in data['jobs'] if j['arm'] == arm]
        assert len(jobs) == 40
        scores = [j['result']['official_score'] for j in jobs
                  if j['result']['official_score'] is not None]
        assert all(s['not_graded'] == 0 and s['missing_outputs'] == 0 for s in scores)
        target_passes = sum(s['modification_accuracy'] == 1.0
                            and s['modification_failure_count'] == 0 for s in scores)
        rows.append({
            'arm': arm, 'planned_runs': len(jobs), 'submitted_runs': len(scores),
            'primary_passes': sum(j['result']['task_success'] for j in jobs),
            'primary_pass_rate': sum(j['result']['task_success'] for j in jobs) / len(jobs),
            'target_only_complete_runs': target_passes,
            'target_only_complete_rate': target_passes / len(jobs),
            'target_score_macro_mean_all_runs_missing_as_zero':
                sum(s['modification_accuracy'] for s in scores) / len(jobs),
            'target_score_macro_mean_submitted_runs':
                sum(s['modification_accuracy'] for s in scores) / len(scores),
        })
    result = {
        'analysis_type': 'post_hoc_supplementary_descriptive',
        'source_results_sha256': hashlib.sha256(source_bytes).hexdigest(),
        'model_calls': 0, 'regrading': False, 'primary_endpoint_unchanged': True,
        'definitions': {
            'primary_pass_rate': 'Frozen local-adaptation benchmark score, unchanged; 40 planned runs per arm.',
            'target_only_complete_rate': 'Target modification score is 1 and zero modification failures; ignores regression preservation. Added post hoc; NOT official full-task pass rate.',
            'target_score_macro_mean_all_runs_missing_as_zero': 'Mean per-run modification score across 40 runs; four bare and one v2 non-submissions receive zero for this derived aggregate only. Their raw cell scores remain null.',
            'target_score_macro_mean_submitted_runs': 'Mean per-run modification score conditional on submission; denominators differ across arms.',
        },
        'limitations': [
            'Modification checks include dependent values and sometimes labels or structural cells; they are not counts of independently repaired root formulas.',
            'Per-run modification ratios are upstream rounded values.',
            '20 tasks from three workbook groups, each repeated twice; 40 runs are not 40 independent tasks.',
            'Target-only success omits collateral damage and cannot replace the frozen primary endpoint.',
        ],
        'summary': rows,
    }
    (STUDY / 'supplementary-metrics.json').write_text(json.dumps(result, indent=2) + '\n')
    with (STUDY / 'supplementary-metrics.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    assert source.read_bytes() == source_bytes
    print(json.dumps(rows, indent=2))


if __name__ == '__main__':
    main()
