"""Explicit WAVES checkout regression; does not launch or deploy BRAINNET."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

TARGETS = tuple('BRAIN/'+name+'.py' for name in '''test_active_wave_field
test_episode_chat_recall
test_episode_multimodal
test_perceptual_continuity
test_perceptual_present
test_shared_episode_recall
test_situation_wave_shadow
test_temporal_evidence
test_wave_actuator_integration
test_wave_adaptive_codec
test_wave_associative_search
test_wave_attention
test_wave_auxiliary_budget
test_wave_batch_probe
test_wave_av_acquisition
test_wave_av_memory
test_audio_perception
test_visual_temporal
test_wave_concurrency
test_wave_expression_action
test_wave_episode_timeline
test_wave_functional_planner
test_wave_functional_recall
test_wave_multimodal_recall
test_wave_memory_outline
test_wave_multipolar
test_wave_packet_index
test_wave_packet_store
test_wave_perceptual_attention
test_wave_present_recall
test_wave_receipt_quality
test_wave_reconstruction
test_wave_scope
test_wave_shadow_recall
test_wave_source_memory
test_wave_supramodal_anchor
test_wave_supramodal_storage
test_wave_task_context
test_wave_w6f
test_waves'''.split())
PRODUCTION = tuple('BRAIN/'+name+'.py' for name in '''BRAINNET actuator_bridge
causal_trajectory episode_chat_recall shared_episode_recall temporal_evidence
audio_perception visual_temporal wave_av_acquisition wave_av_memory moac_conceptual_memory wave_concurrency wave_episode_timeline wave_expression_action wave_functional_recall wave_multimodal_recall wave_memory_outline
wave_perceptual_attention wave_supramodal_anchor wave_task_context'''.split())
OPT_INS = ('BRAINNET_WAVES_FUNCTIONAL_RECALL', 'BRAINNET_WAVES_PERCEPTUAL_ATTENTION',
           'BRAINNET_WAVES_SUPRAMODAL_RECALL', 'BRAINNET_WAVES_MULTIMODAL_RECALL',
           'BRAINNET_WAVES_MEMORY_OUTLINE', 'BRAINNET_WAVES_EPISODE_TIMELINE', 'BRAINNET_WAVES_AV_MEMORY',
           'BRAINNET_QFHRR_RECALL')


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], text=True, timeout=15).strip()


def preflight(root, expected):
    if not re.fullmatch('[0-9a-f]{40}', expected):
        raise ValueError('FULL_SHA_REQUIRED')
    if Path(git(root, 'rev-parse', '--show-toplevel')).resolve() != root.resolve():
        raise ValueError('REPOSITORY_ROOT_REQUIRED')
    if git(root, 'rev-parse', 'HEAD') != expected:
        raise ValueError('SHA_MISMATCH')
    if git(root, 'status', '--porcelain', '--untracked-files=all'):
        raise ValueError('DIRTY_CHECKOUT')
    tracked = set(git(root, 'ls-files').splitlines())
    for name in (*PRODUCTION, *TARGETS):
        path = root / name
        if name not in tracked or not path.is_file() or path.is_symlink():
            raise ValueError('MISSING_TRACKED_FILE: '+name)
        compile(path.read_bytes(), name, 'exec')


def test_environment(root):
    env = os.environ.copy()
    for key in (*OPT_INS, 'PYTEST_ADDOPTS', 'PYTEST_PLUGINS'):
        env.pop(key, None)
    env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD='1', PYTHONDONTWRITEBYTECODE='1',
               PYTHONPATH=str(root/'BRAIN'))
    return env


def read_results(path):
    counts = dict(passed=0, failed=0, error=0, skipped=0)
    represented = set()
    stems = {Path(p).stem for p in TARGETS}
    for case in ET.parse(path).getroot().iter('testcase'):
        status = next((s for s, tag in (('failed','failure'), ('error','error'), ('skipped','skipped'))
                       if case.find(tag) is not None), 'passed')
        counts[status] += 1
        represented.update(stems.intersection(case.get('classname','').split('.')))
    return counts, sorted(stems-represented)


def run(root, expected, output, timeout=300):
    root, output = root.resolve(), output.resolve()
    if output == root or root in output.parents:
        raise ValueError('REPORT_MUST_BE_OUTSIDE_CHECKOUT')
    if not 1 <= timeout <= 900:
        raise ValueError('INVALID_TIMEOUT')
    preflight(root, expected)
    output.mkdir(parents=True, exist_ok=False)
    xml = output/'junit.xml'
    result = {'schema':'waves.acceptance.v1', 'sha':expected, 'platform':sys.platform,
              'python':sys.version, 'targets':list(TARGETS), 'compiled':len(PRODUCTION)+len(TARGETS),
              'hardware_verified':False, 'deployment_authorized':False, 'full_regression_verified':False,
              'opt_ins_disabled':True, 'status':'ERROR', 'exit_code':None}
    cmd = [sys.executable, '-m', 'pytest', '-q', '--tb=short', '-p', 'no:cacheprovider',
           '--basetemp', str(output/'pytest-temp'), '--junitxml='+str(xml), *TARGETS]
    with (output/'pytest.log').open('w',encoding='utf-8') as log:
        try:
            result['exit_code'] = subprocess.run(cmd,cwd=root,env=test_environment(root),
                stdout=log,stderr=subprocess.STDOUT,timeout=timeout,check=False).returncode
        except subprocess.TimeoutExpired:
            result['status']='TIMEOUT'
    try:
        counts, missing = read_results(xml)
        result.update(counts=counts,missing_target_files=missing)
        if result['status']!='TIMEOUT':
            if result['exit_code']==0 and counts['passed']>0 and not any(counts[k] for k in ('failed','error','skipped')) and not missing:
                result['status']='FOCAL_PASS'
            elif result['exit_code'] in (0,1):
                result['status']='INCOMPLETE_OR_FAILED'
    except (OSError, ET.ParseError):
        result['report_error']='JUNIT_UNAVAILABLE'
    try:
        result['checkout_unchanged'] = (git(root,'rev-parse','HEAD')==expected
            and not git(root,'status','--porcelain','--untracked-files=all'))
    except (OSError, subprocess.SubprocessError):
        result['checkout_unchanged']=False
    if not result['checkout_unchanged']:
        result['status']='CHECKOUT_CHANGED'
    (output/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--expected-sha',required=True)
    p.add_argument('--report-dir',required=True,type=Path)
    p.add_argument('--timeout',type=int,default=300)
    args=p.parse_args()
    try:
        result=run(Path(__file__).resolve().parent.parent,args.expected_sha,args.report_dir,args.timeout)
    except (ValueError, SyntaxError, OSError, subprocess.SubprocessError) as exc:
        print('PREFLIGHT_FAILED:',exc,file=sys.stderr)
        return 2
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result['status']=='FOCAL_PASS' else 1


if __name__=='__main__':
    sys.exit(main())
