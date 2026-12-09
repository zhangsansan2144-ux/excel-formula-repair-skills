"""Descriptive analysis after all formal inference and scoring are complete."""
from collections import Counter,defaultdict
import csv
import json
import statistics
import efficient_study as f
from summarize_dev_v1 import audit


def aggregate(rows):
    return {'runs':len(rows),'passed':sum(x['task_success'] for x in rows),
            'pass_rate':sum(x['task_success'] for x in rows)/len(rows),
            'submitted':sum(x['submitted'] for x in rows),
            'budget_exhausted':sum(x['outcome'].startswith('budget_exhausted') for x in rows),
            'median_seconds':statistics.median(x['seconds'] for x in rows if x['seconds'] is not None),
            'total_tool_calls':sum(x['tool_calls'] for x in rows),
            'reported_input_tokens':sum(x['input_tokens'] or 0 for x in rows),
            'reported_output_tokens':sum(x['output_tokens'] or 0 for x in rows),
            'usage_missing':sum(x['input_tokens'] is None for x in rows)}


def main():
    manifest=f.frozen(full=True);results=f.r.read(f.STUDY/'results.json');jobs=results['jobs']
    assert len(jobs)==120 and f.r.read(f.STUDY/'checkpoint.json')['phase']=='complete'
    rows=[];inputs=defaultdict(set);last_model_end=0;grading_starts=[]
    for job in jobs:
        trial=job['trial'];ctl=f.r.state_path(trial).parent;ws=f.r.workspace(trial);s=f.r.load_state(trial)
        assert s['split']=='test' and s['task_id'] in {x['id'] for x in manifest['tasks']}
        assert s.get('model_process_closed')
        assert s['budget']==manifest['budget'] and s['model']==manifest['model'] and s['reasoning_effort']==manifest['reasoning_effort']
        assert f.r.sha(ws/'input.xlsx')==s['input_sha256']
        assert f.r.sha(ws/'TASK.md')==s['prompt_sha256']
        assert all(f.r.sha(ws/p)==h for p,h in s['skill_sha256'].items())
        inputs[s['task_id']].add(s['input_sha256'])
        report=f.r.read(ctl/'model/report.json');last_model_end=max(last_model_end,(ctl/'model/report.json').stat().st_mtime)
        result=job['result'];score=result['official_score'] or {};usage=report.get('usage') or {}
        if score:
            f.validate_score(score)
            assert f.r.sha(ctl/'submission/output.xlsx')==s['submission_sha256']
            grading_starts.append((ctl/'evaluation').stat().st_birthtime)
        else:assert result['task_success']==0
        detail=audit(trial)
        row={'job':job['key'],'task':job['task_id'],'group':job['group'],'category':job['category'],'arm':job['arm'],'repeat':job['repeat'],
             'outcome':result['outcome'],'task_success':result['task_success'],'submitted':bool(score),
             'seconds':result['seconds'],'tool_calls':result['tool_calls'],
             'input_tokens':usage.get('inputTokens'),'output_tokens':usage.get('outputTokens'),
             'usage_complete_turn':report.get('completed'),
             'regression_accuracy':score.get('regression_accuracy'),'modification_accuracy':score.get('modification_accuracy'),
             'regression_failures':score.get('regression_failure_count'),'regression_failures_overflow':score.get('regression_failures_overflow'),
             'modification_failures':score.get('modification_failure_count'),
             'infrastructure_replacements':len(job.get('replaced_attempts',[])),**detail}
        rows.append(row)
    assert len(inputs)==20 and all(len(h)==1 for h in inputs.values())
    assert not grading_starts or min(grading_starts)>=last_model_end
    grouped={}
    for dimension in ['arm','repeat','group','category']:
        groups=defaultdict(list)
        for row in rows:groups[(row['arm'],str(row[dimension]))].append(row)
        grouped[dimension]=[{'arm':arm,'value':value,**aggregate(items)} for (arm,value),items in sorted(groups.items())]
    paired=[]
    for task in manifest['tasks']:
        successes={a:sum(x['task_success'] for x in rows if x['task']==task['id'] and x['arm']==a) for a in f.SKILLS}
        paired.append({**task,'passes_out_of_two':successes,'v1_minus_bare_mean':(successes['v1']-successes['bare'])/2,
                       'v2_minus_v1_mean':(successes['v2']-successes['v1'])/2,'v2_minus_bare_mean':(successes['v2']-successes['bare'])/2})
    stability={a:dict(Counter(int(p['passes_out_of_two'][a]) for p in paired)) for a in f.SKILLS}
    integrity={'frozen_protocol_code_skills_data_versions_verified':True,'all_120_models_closed':True,
               'exactly_20_heldout_tasks':True,'same_six_input_copies_per_task':True,
               'input_prompt_skill_submission_hashes_verified':True,'scoring_after_all_inference':True,
               'missing_submission_is_failure_without_fabricated_cell_score':True}
    f.r.write(f.STUDY/'integrity.json',integrity)
    f.r.write(f.STUDY/'analysis.json',{'summary':results['summary'],'grouped':grouped,'paired_tasks':paired,
                                     'stability_passes_out_of_two':stability,'rows':rows,'limitation':manifest['limitation']})
    fields=[k for k,v in rows[0].items() if not isinstance(v,(dict,list))]
    with (f.STUDY/'results.csv').open('w',newline='') as out:
        writer=csv.DictWriter(out,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(rows)
    print(json.dumps({'summary':results['summary'],'stability':stability,'integrity':integrity},indent=2))


if __name__=='__main__':main()
