"""Validation-runner contract tests; fixture checkout is not BRAINNET."""
import subprocess
from pathlib import Path
import pytest
import waves_acceptance as w


def fixture_repo(tmp_path):
    root=tmp_path/'checkout'; root.mkdir()
    def git(*args):
        return subprocess.check_output(['git','-C',str(root),*args],text=True).strip()
    git('init','-q'); git('config','user.email','fixture@example.invalid'); git('config','user.name','Fixture')
    for name in w.PRODUCTION+w.TARGETS:
        p=root/name; p.parent.mkdir(exist_ok=True)
        p.write_text('def test_fixture():\n    assert True\n' if name in w.TARGETS else 'x=1\n')
    git('add','.'); git('commit','-qm','fixture')
    return root,git('rev-parse','HEAD'),git


def test_preflight_refuses_dirty_and_wrong_sha(tmp_path):
    root,sha,_=fixture_repo(tmp_path)
    w.preflight(root,sha)
    with pytest.raises(ValueError,match='SHA_MISMATCH'): w.preflight(root,'0'*40)
    (root/'untracked').touch()
    with pytest.raises(ValueError,match='DIRTY_CHECKOUT'): w.preflight(root,sha)


def test_preflight_refuses_missing_tracked_target(tmp_path):
    root,_,git=fixture_repo(tmp_path)
    git('rm',w.TARGETS[0]);git('commit','-qm','remove')
    with pytest.raises(ValueError,match='MISSING_TRACKED_FILE'): w.preflight(root,git('rev-parse','HEAD'))


def test_environment_and_report_location(tmp_path,monkeypatch):
    root,sha,_=fixture_repo(tmp_path)
    for key in w.OPT_INS: monkeypatch.setenv(key,'1')
    monkeypatch.setenv('PYTEST_ADDOPTS','--collect-only')
    env=w.test_environment(root)
    assert not set(w.OPT_INS)&set(env) and 'PYTEST_ADDOPTS' not in env
    with pytest.raises(ValueError,match='REPORT_MUST_BE_OUTSIDE_CHECKOUT'): w.run(root,sha,root/'report')


def test_real_subprocess_fixture_report_and_skip(tmp_path):
    root,sha,git=fixture_repo(tmp_path)
    first=w.run(root,sha,tmp_path/'pass',30)
    assert first['status']=='FOCAL_PASS' and first['counts']['passed']==len(w.TARGETS)
    assert not first['full_regression_verified'] and not first['deployment_authorized']
    (root/w.TARGETS[0]).write_text('import pytest\n@pytest.mark.skip\ndef test_fixture(): pass\n')
    git('add','.');git('commit','-qm','skip')
    second=w.run(root,git('rev-parse','HEAD'),tmp_path/'skip',30)
    assert second['status']=='INCOMPLETE_OR_FAILED' and second['counts']['skipped']==1


def test_missing_junit_target_is_reported(tmp_path):
    p=tmp_path/'junit.xml'
    p.write_text('<testsuite><testcase classname="test_waves" name="test_fixture"/></testsuite>')
    counts,missing=w.read_results(p)
    assert counts['passed']==1 and len(missing)==len(w.TARGETS)-1
