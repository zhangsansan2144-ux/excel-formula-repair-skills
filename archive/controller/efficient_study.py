"""Frozen 20-task, 3-arm, 2-repeat local study with checkpointed execution."""
import argparse
from collections import Counter
import contextlib
import fcntl
import hashlib
import itertools
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import time
import efficient_runner as r
import efficient_model_client as m

STUDY=r.ROOT/'efficient-20'
SEED='a9-formal20-v1-20261208'
LIMITS=dict(r.BUDGET,max_tool_calls=15,wall_seconds=300,max_result_chars=8000)
SKILLS={'bare':None,'v1':r.PROJECT/'skills/excel-formula-repair',
        'v2':r.PROJECT/'skills/excel-formula-repair-v2'}
GROUP_QUOTAS={'04':7,'06':6,'09':7}
CODE=['efficient_study.py','efficient_runner.py','efficient_model_client.py']


def digest(text):return hashlib.sha256(text.encode()).hexdigest()


def tree_hashes(path):
    return {str(p.relative_to(path)):r.sha(p) for p in sorted(path.rglob('*'))
            if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc'}


def candidates():
    entries=[x for x in r.split()['tasks'] if x['split']=='test']
    result=[]
    for x in entries:
        filename=Path(r.row_for(x['id'])['spreadsheet_path']).name
        category=filename.split(' - Corrupted')[0]
        if category=='Incorrect Index Match':category='Index Match'
        result.append({'id':x['id'],'group':x['workbook_group'],'category':category})
    return sorted(result,key=lambda x:x['id'])


def select_tasks(pool):
    """Metadata-only constrained selection, tie-broken by a seeded hash."""
    categories=set(x['category'] for x in pool)
    valid=[]
    for excluded in itertools.combinations(range(len(pool)),len(pool)-20):
        removed=set(excluded)
        kept=[x for i,x in enumerate(pool) if i not in removed]
        if dict(Counter(x['group'] for x in kept))!=GROUP_QUOTAS:continue
        counts=Counter(x['category'] for x in kept)
        if set(counts)!=categories or not all(2<=n<=3 for n in counts.values()):continue
        key=digest(SEED+':selection:'+','.join(x['id'] for x in kept))
        valid.append((key,kept))
    if not valid:raise ValueError('No subset meets the prespecified coverage constraints')
    key,selected=min(valid,key=lambda x:x[0])
    return selected,{'eligible_subsets':len(valid),'selected_subset_hash':key}


def schedule(tasks):
    permutations=list(itertools.permutations(SKILLS))
    ordered=sorted(tasks,key=lambda x:digest(SEED+':order:'+x['id']))
    jobs=[]
    for rep in [1,2]:
        for i,task in enumerate(ordered if rep==1 else list(reversed(ordered))):
            arms=permutations[(i+3*(rep-1))%6]
            for arm in arms:
                jobs.append({'key':f"{task['id']}-{arm}-r{rep}",'task_id':task['id'],'group':task['group'],
                             'category':task['category'],'arm':arm,'repeat':rep})
    return jobs


def freeze():
    STUDY.mkdir(parents=True,exist_ok=True)
    if (STUDY/'manifest.json').exists():raise ValueError('Already frozen; do not overwrite')
    # Preserve the original selection and disclose the paused Astra attempts.
    import dev_v2_study
    dev_v2_study.frozen()
    old=r.read(r.ROOT/'formal-20/manifest.json')
    assert r.sha(r.ROOT/'formal-20/manifest.json')==(r.ROOT/'formal-20/manifest.sha256').read_text().strip()
    pause=r.read(r.ROOT/'formal-20/pause.json');assert pause['model_process_closed']
    old_jobs=r.read(r.ROOT/'formal-20/checkpoint.json')['jobs']
    assert all(not (r.state_path(e['trial']).parent/'evaluation').exists() for e in old_jobs.values())
    pool,selected,selection=old['eligible_metadata'],old['tasks'],old['selection']
    pre=r.read(r.ROOT/'controller/efficient-model-preflight/report.json')
    assert pre['account_type']=='chatgpt'
    assert pre['thread']['model']=='gpt-6.1-sol' and pre['thread']['reasoningEffort']=='medium'
    assert not pre['thread']['instructionSources']
    provenance=r.read(r.ROOT/'provenance.json')
    upstream={p:h for p,h in provenance['files_sha256'].items() if p.startswith('local-validation/upstream/')}
    assert all(r.sha(r.PROJECT/p)==h for p,h in upstream.items())
    manifest={'study':'efficient-20-v1','created_at':time.time(),'seed':SEED,'budget':LIMITS,
              'model':'gpt-6.1-sol','reasoning_effort':'medium','service_tier':'default','engine':r.version(),
              'cli_version':subprocess.check_output([m.CLI,'--version'],text=True).strip(),
              'cli_sha256':r.sha(Path(m.CLI)),'tasks':selected,'eligible_metadata':pool,'selection':selection,
              'group_quotas':GROUP_QUOTAS,'selection_rule':'Among subsets with 7/6/7 workbook quotas and 2-3 items per category, choose minimum SHA256(seed:selection:sorted IDs).',
              'jobs':schedule(selected),'split_sha256':r.sha(r.ROOT/'split-v1.json'),
              'dataset_sha256':r.split()['dataset_sha256'],'code_sha256':{p:r.sha(r.ROOT/p) for p in CODE},
              'skill_sha256':{a:tree_hashes(s) for a,s in SKILLS.items() if s},'upstream_sha256':upstream,
              'protocol_sha256':r.sha(STUDY/'PROTOCOL.md'),
              'validation_sha256':r.sha(r.ROOT/'efficient-tests.json'),
              'preflight_sha256':r.sha(r.ROOT/'controller/efficient-model-preflight/report.json'),
              'selection_source_sha256':r.sha(r.ROOT/'formal-20/manifest.json'),
              'prior_paused_study':pause,
              'user_amendments':{'skip_development_calibration':True,'do_not_check_quota':True,'batch_size':6},
              'no_submission_policy':'Budget exhausted or normally finished without submission is task failure 0; no fabricated cell score.',
              'infrastructure_policy':'Stop on model/transport/config faults; preserve all attempts. No automatic model retry. Resume after a diagnosed infrastructure failure may create at most one explicit fresh replacement per job; never replace task failures.',
              'grading_policy':'No test references extracted until every planned model job has a terminal valid outcome; score only sealed artifacts. One logged fresh evaluator retry allowed for infrastructure errors.',
              'limitation':'20 task prompts from only 3 workbook groups; repeats are not new independent tasks. Local LibreOffice adaptation, not official environment.'}
    r.write(STUDY/'manifest.json',manifest)
    (STUDY/'manifest.sha256').write_text(r.sha(STUDY/'manifest.json')+'\n')
    archive=r.ROOT/'controller/efficient-20-source';archive.mkdir(exist_ok=True)
    for name in CODE:shutil.copy2(r.ROOT/name,archive/name)
    shutil.copy2(r.ROOT/'controller/efficient-model-preflight/report.json',archive/'preflight.json')
    r.write(STUDY/'checkpoint.json',{'phase':'frozen','jobs':{},'created_at':time.time()})
    print(json.dumps({'event':'frozen','tasks':len(selected),'planned_runs':len(manifest['jobs']),
                      'groups':dict(Counter(x['group'] for x in selected)),
                      'categories':dict(Counter(x['category'] for x in selected))}),flush=True)


def frozen(full=False):
    manifest=r.read(STUDY/'manifest.json')
    assert r.sha(STUDY/'manifest.json')==(STUDY/'manifest.sha256').read_text().strip(),'Manifest changed'
    for p,h in manifest['code_sha256'].items():assert r.sha(r.ROOT/p)==h,'Code changed: '+p
    for a,hashes in manifest['skill_sha256'].items():assert tree_hashes(SKILLS[a])==hashes,'Skill changed: '+a
    assert r.sha(STUDY/'PROTOCOL.md')==manifest['protocol_sha256'],'Protocol changed'
    assert r.sha(r.ROOT/'split-v1.json')==manifest['split_sha256'],'Split changed'
    assert r.sha(r.ROOT/'efficient-tests.json')==manifest['validation_sha256'],'Validation record changed'
    assert r.sha(r.ROOT/'controller/efficient-model-preflight/report.json')==manifest['preflight_sha256'],'Preflight changed'
    if full:
        assert r.sha(r.ARCHIVE)==manifest['dataset_sha256'],'Dataset changed'
        assert r.version()==manifest['engine'],'LibreOffice changed'
        assert r.sha(Path(m.CLI))==manifest['cli_sha256'],'CLI changed'
        for p,h in manifest['upstream_sha256'].items():assert r.sha(r.PROJECT/p)==h,'Grader changed: '+p
    return manifest


def authorize_task(task,arm,skill,budget):
    manifest=frozen()
    assert task in {x['id'] for x in manifest['tasks']},'Task not in frozen 20'
    assert budget==manifest['budget'],'Budget mismatch'
    assert arm in SKILLS,'Unknown condition'
    assert (Path(skill).resolve() if skill else None)==SKILLS[arm],'Skill condition mismatch'


def classify(trial):
    s=r.load_state(trial);report=r.read(r.state_path(trial).parent/'model/report.json')
    item={'trial':trial,'task_id':s['task_id'],'arm':s['arm'],'seconds':report.get('seconds'),
          'tool_calls':s['tool_calls'],'usage':report.get('usage'),'official_score':None,
          'model_error':report.get('error'),'model_run_verified':s['model_run_verified']}
    if (s.get('model'),s.get('reasoning_effort'))!=('gpt-6.1-sol','medium'):
        return dict(item,outcome='infrastructure_error',task_success=None)
    if report.get('error') and report.get('error_type')!='TimeoutError':
        return dict(item,outcome='infrastructure_error',task_success=None)
    if s['status'] in ['submitted','graded'] and s.get('model_process_closed'):
        return dict(item,outcome='submitted',task_success=None)
    if s['status']=='budget_exhausted':return dict(item,outcome='budget_exhausted_without_submission',task_success=0)
    if report.get('completed'):return dict(item,outcome='finished_without_submission',task_success=0)
    return dict(item,outcome='infrastructure_error',task_success=None)


def checkpoint(data):
    data['updated_at']=time.time();r.write(STUDY/'checkpoint.json',data)
    completed=sum(bool(j.get('result')) and j['result']['outcome']!='infrastructure_error' for j in data['jobs'].values())
    r.write(STUDY/'progress.json',{'phase':data['phase'],'completed_model_runs':completed,'planned_model_runs':120,
                                 'current_job':data.get('current_job'),'issue':data.get('issue'),'updated_at':data['updated_at']})


def stage(job,data):
    donor=next((entry['trial'] for entry in data['jobs'].values()
                if entry['task_id']==job['task_id'] and entry.get('trial')),None)
    prepared=r.prepare(job['task_id'],arm=job['arm'],skill=SKILLS[job['arm']],budget=LIMITS,input_from=donor)
    state=r.load_state(prepared['trial']);assert state['split']=='test' and not state['standard_answer_extracted_at_prepare']
    if donor:assert state['input_sha256']==r.load_state(donor)['input_sha256']
    return {**job,'trial':prepared['trial'],'input_sha256':state['input_sha256'],'result':None,'replaced_attempts':[]}


def run(batch_size=6):
    manifest=frozen(full=True);data=r.read(STUDY/'checkpoint.json')
    if data['phase']=='complete':print('Already complete');return
    if (STUDY/'STOP').exists():
        data.update(phase='paused_by_request',current_job=None);checkpoint(data);return
    runs=0
    for job in manifest['jobs']:
        entry=data['jobs'].get(job['key'])
        if entry and entry.get('result'):
            if entry['result']['outcome']=='infrastructure_error':
                raise RuntimeError('Resolve recorded infrastructure failure before continuing: '+job['key'])
            continue
        if runs>=batch_size:break
        if (STUDY/'STOP').exists():
            data.update(phase='paused_by_request',current_job=None);checkpoint(data);return
        if shutil.disk_usage(r.ROOT).free<1024**3:raise RuntimeError('Less than 1 GiB free; stopped before next inference')
        frozen(full=True)
        if not entry:
            entry=stage(job,data);data['jobs'][job['key']]=entry
        data.update(phase='models',current_job=job['key'],issue=None);checkpoint(data)
        ctl=r.state_path(entry['trial']).parent
        report=ctl/'model/report.json'
        if not report.exists():
            state=r.load_state(entry['trial'])
            if state['status']!='prepared' or state['tool_calls'] or (ctl/'model/events.jsonl').exists():
                raise RuntimeError('Interrupted attempt needs explicit reconciliation, not a silent restart: '+job['key'])
            print(json.dumps({'event':'model_start','job':job['key'],'completed':sum(bool(x.get('result')) for x in data['jobs'].values()),'total':120}),flush=True)
            with (ctl/'model-console.log').open('w') as log,contextlib.redirect_stdout(log):m.run(entry['trial'])
            runs+=1
        result=classify(entry['trial']);entry['result']=result;checkpoint(data)
        print(json.dumps({'event':'model_end','job':job['key'],'outcome':result['outcome'],'seconds':result['seconds'],'calls':result['tool_calls']}),flush=True)
        if result['outcome']=='infrastructure_error':
            data.update(phase='infrastructure_blocked',issue=result['model_error']);checkpoint(data)
            raise RuntimeError('Inference infrastructure failed; no automatic retry')
    valid=[e for e in data['jobs'].values() if e.get('result') and e['result']['outcome']!='infrastructure_error']
    if len(valid)==120:
        data.update(phase='ready_to_grade',current_job=None);checkpoint(data)
        grade_all(data,manifest)
    else:
        data.update(phase='batch_complete',current_job=None);checkpoint(data)
        print(json.dumps({'event':'batch_complete','completed':len(valid),'remaining':120-len(valid)}),flush=True)


def recover(job_key,reason):
    """Explicit replacement only for a recorded infrastructure failure, never a score."""
    manifest=frozen(full=True);data=r.read(STUDY/'checkpoint.json');old=data['jobs'][job_key]
    if not reason.strip():raise ValueError('Recovery reason required')
    assert old.get('result',{}).get('outcome')=='infrastructure_error','Only classified infrastructure faults may be replaced'
    assert not old.get('replaced_attempts'),'Maximum one replacement per planned job'
    assert r.load_state(old['trial']).get('model_process_closed'),'Original model must be closed'
    job=next(x for x in manifest['jobs'] if x['key']==job_key)
    fresh=stage(job,data)
    fresh['replaced_attempts']=[{'trial':old['trial'],'result':old['result'],'reason':reason,'replaced_at':time.time()}]
    data['jobs'][job_key]=fresh;data.update(phase='recovered',issue=None);checkpoint(data)
    print(json.dumps({'event':'explicit_infrastructure_replacement','job':job_key,'original':old['trial'],'replacement':fresh['trial']}),flush=True)


def grade_all(data,manifest):
    assert len(data['jobs'])==120
    assert all(e.get('result') and e['result']['outcome']!='infrastructure_error' for e in data['jobs'].values())
    assert all(r.load_state(e['trial']).get('model_process_closed') for e in data['jobs'].values())
    data.update(phase='grading',current_job=None);checkpoint(data)
    for job in manifest['jobs']:
        e=data['jobs'][job['key']];result=e['result'];trial=e['trial'];ctl=r.state_path(trial).parent
        if result.get('official_score') or result['task_success']==0:continue
        state=r.load_state(trial)
        if state['status']=='graded':
            score=r.read(ctl/'score.json');validate_score(score)
        else:
            attempts=e.setdefault('grading_attempts',[])
            while True:
                if len(attempts)>=2:raise RuntimeError('Repeated grading infrastructure fault: '+job['key'])
                if (ctl/'evaluation').exists():
                    shutil.move(str(ctl/'evaluation'),str(ctl/f'evaluation-failed-{len(attempts)}'))
                    state['status']='submitted';r.write(r.state_path(trial),state)
                try:
                    score=r.grade(trial);validate_score(score)
                    attempts.append({'ok':True,'time':time.time()});break
                except Exception as exc:
                    attempts.append({'ok':False,'error':str(exc),'time':time.time()});checkpoint(data)
                    print(json.dumps({'event':'grading_infrastructure_error','job':job['key'],'error':str(exc)}),flush=True)
        result.update(official_score=score,task_success=score['accuracy'],outcome='graded')
        checkpoint(data)
        print(json.dumps({'event':'graded','job':job['key'],'success':score['accuracy']}),flush=True)
    summaries={}
    for arm in SKILLS:
        items=[e['result'] for e in data['jobs'].values() if e['arm']==arm]
        summaries[arm]={'planned_runs':40,'valid_runs':len(items),'passes':sum(x['task_success'] for x in items),
                        'pass_rate':sum(x['task_success'] for x in items)/40,
                        'submitted':sum(x['official_score'] is not None for x in items),
                        'median_seconds':statistics.median(x['seconds'] for x in items if x['seconds'] is not None),
                        'total_tool_calls':sum(x['tool_calls'] for x in items),
                        'budget_exhausted':sum(x['outcome'].startswith('budget_exhausted') for x in items)}
    r.write(STUDY/'results.json',{'summary':summaries,'jobs':[data['jobs'][j['key']] for j in manifest['jobs']],
                                'limitation':manifest['limitation']})
    data.update(phase='complete',current_job=None);checkpoint(data)
    print(json.dumps({'event':'complete','summary':summaries}),flush=True)


def validate_score(score):
    if score.get('not_graded') or score.get('missing_outputs') or score.get('error_message'):
        raise RuntimeError('Scoring infrastructure returned missing/ungraded/error output')
    if score.get('accuracy') not in [0,1]:raise RuntimeError('Unexpected task score')


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['freeze','run','run-all','recover'])
    parser.add_argument('--batch-size',type=int,default=6);parser.add_argument('--job');parser.add_argument('--reason')
    args=parser.parse_args();STUDY.mkdir(exist_ok=True)
    with (STUDY/'.run.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            if args.command=='freeze':freeze()
            elif args.command=='run':run(args.batch_size)
            elif args.command=='run-all':
                while True:
                    run(args.batch_size)
                    if r.read(STUDY/'checkpoint.json')['phase'] in ['complete','paused_by_request']:break
            else:recover(args.job,args.reason or '')
        except BaseException as exc:
            r.write(STUDY/'last-error.json',{'command':args.command,'error':f'{type(exc).__name__}: {exc}',
                                           'time':time.time(),'automatic_model_retry':False})
            raise
