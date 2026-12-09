"""Post-inference adapter: accept scored cell mismatches, retain genuine faults.

The frozen inference code, upstream evaluator, thresholds and submissions remain
unchanged. This entry point only grades existing artifacts; it cannot run models.
"""
import argparse
import fcntl
import shutil
import time
from pathlib import Path

import efficient_study as study


def validate_score(score):
    if score.get('not_graded') or score.get('missing_outputs'):
        raise RuntimeError('Missing or ungraded evaluation output')
    if score.get('accuracy') not in (0, 1):
        raise RuntimeError('Unexpected task score')
    message = score.get('error_message', '')
    if not message:
        return
    # Upstream cell_level_compare_with_classification emits these two labels.
    # Require recorded cell evidence as well; unknown errors still stop grading.
    for label, field in [('Regression', 'regression_failure_count'),
                         ('Modification', 'modification_failure_count')]:
        if message.startswith(label + ' error at ') and score.get(field, 0) > 0:
            return
    raise RuntimeError('Unrecognized evaluator error: ' + message[:500])


def self_test():
    base = dict(accuracy=0.0, not_graded=0, missing_outputs=0,
                regression_failure_count=1, modification_failure_count=1)
    for message in ['', 'Regression error at Sheet!B1: answer=1, output=2',
                    'Modification error at Sheet!B1: answer=1, output=2']:
        validate_score(dict(base, error_message=message))
    for changes in [dict(not_graded=1), dict(missing_outputs=1), dict(accuracy=None),
                    dict(error_message='Worker error: failed'),
                    dict(error_message='not graded: recalc failed'),
                    dict(error_message='Regression error at Sheet!B1', regression_failure_count=0)]:
        try:
            validate_score(dict(base, **changes))
        except RuntimeError:
            continue
        raise AssertionError(changes)
    print('Score classification checks passed; no model calls.', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--test', action='store_true')
    parser.add_argument('--analyze', action='store_true')
    args = parser.parse_args()
    self_test()
    if args.test:
        return
    with (study.STUDY / '.run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        manifest = study.frozen(full=True)
        data = study.r.read(study.STUDY / 'checkpoint.json')
        assert len(data['jobs']) == 120
        assert all(study.r.load_state(e['trial']).get('model_process_closed')
                   for e in data['jobs'].values())
        record = study.STUDY / 'grading-adapter.json'
        if not record.exists():
            shutil.copy2(study.STUDY / 'checkpoint.json',
                         study.STUDY / 'checkpoint-before-grading-adapter.json')
            study.r.write(record, {
                'created_at': time.time(), 'adapter_sha256': study.r.sha(Path(__file__)),
                'reason': 'Frozen wrapper incorrectly classified ordinary scored cell mismatches as infrastructure errors.',
                'change': 'Accept Regression/Modification error at messages only with corresponding cell failure evidence; retain missing, ungraded and unknown error checks.',
                'scope': 'All 115 submitted artifacts, same rule for all arms. No inference reruns. No changes to upstream scores or thresholds.',
                'original_errors_preserved': True, 'frozen_hashes_verified': True,
            })
        else:
            assert study.r.read(record)['adapter_sha256'] == study.r.sha(Path(__file__))
        study.validate_score = validate_score
        try:
            study.grade_all(data, manifest)
            if args.analyze:
                import analyze_efficient_study
                analyze_efficient_study.main()
        except BaseException as exc:
            study.r.write(study.STUDY / 'grading-adapter-error.json',
                          {'time': time.time(), 'error': repr(exc), 'model_called': False})
            raise


if __name__ == '__main__':
    main()
