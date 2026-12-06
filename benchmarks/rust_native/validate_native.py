"""Isolated build + mandatory native parity; never imports BRAIN or deploys."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


SOURCE_FILES = (
    'Cargo.toml', 'pyproject.toml', 'src/lib.rs', 'adapter.py', 'phase_codec.py',
    'paged_probe.py', 'adaptive_probe.py', 'compare.py', 'test_experiment.py',
    'test_paged_probe.py', 'test_adaptive_probe.py', 'test_failure_isolation.py',
    'test_native_parity.py',
)


def check_tools():
    return {name: shutil.which(name) for name in ('rustc', 'cargo')}


def assert_native_measurements(report):
    counts = report['measurements']['native']['backends']
    if counts.get('rust', 0) <= 0:
        raise ValueError('no real Rust execution: ' + json.dumps(counts))
    if any(name not in ('rust', 'numpy_uncertain') for name in counts):
        raise ValueError('unexpected native fallback: ' + json.dumps(counts))
    return counts


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-only', action='store_true', help='check prerequisites without installing or building')
    args = parser.parse_args()
    stage = 'prerequisites'
    tools = check_tools()
    print(json.dumps({'stage': stage, 'python': sys.version, 'tools': tools}), flush=True)
    if not all(tools.values()):
        print(json.dumps({'status': 'BLOCKED', 'stage': stage, 'missing': [k for k, v in tools.items() if not v]}), flush=True)
        return 2
    if args.check_only:
        print(json.dumps({'status': 'PREREQUISITES_PRESENT', 'native_validated': False}), flush=True)
        return 0
    source = Path(__file__).resolve().parent
    env = dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', PYTHONNOUSERSITE='1')
    env.pop('PYTHONPATH', None)
    env.pop('PYTHONHOME', None)
    def command(argv, cwd, capture=False):
        print(json.dumps({'stage': stage, 'command': [str(a) for a in argv]}), flush=True)
        result = subprocess.run([str(a) for a in argv], cwd=cwd, env=env, check=True, text=True, stdout=subprocess.PIPE if capture else None)
        return result.stdout
    try:
        with tempfile.TemporaryDirectory(prefix='brainnet-native-validation-') as tmp:
            root = Path(tmp); code = root / 'source'; code.mkdir()
            stage = 'copy_source'
            for name in SOURCE_FILES:
                target = code / name; target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / name, target)
            env['CARGO_TARGET_DIR'] = str(root / 'target')
            env['CARGO_HOME'] = str(root / 'cargo-home')
            env['PIP_NO_CACHE_DIR'] = '1'
            env['PIP_DISABLE_PIP_VERSION_CHECK'] = '1'
            stage = 'toolchain_versions'
            for name in ('rustc', 'cargo'):
                command([tools[name], '--version'], code)
            stage = 'create_venv'
            command([sys.executable, '-m', 'venv', root / 'venv'], code)
            python = root / 'venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
            maturin = python.parent / ('maturin.exe' if os.name == 'nt' else 'maturin')
            stage = 'install_build_dependencies'
            command([python, '-m', 'pip', 'install', 'numpy==2.3.5', 'pytest>=8,<10', 'maturin>=1.9,<2'], code)
            command([python, '-m', 'pip', 'freeze'], code)
            stage = 'baseline_without_extension'
            command([python, '-c', "import importlib.util; assert importlib.util.find_spec('brainnet_native_experiment') is None"], code)
            command([python, '-m', 'pytest', '-q', '-rs'], code)
            stage = 'build_wheel'
            command([maturin, 'build', '--release', '--interpreter', python, '--out', root / 'dist'], code)
            stage = 'install_wheel'
            wheels = list((root / 'dist').glob('*.whl'))
            if len(wheels) != 1:
                raise ValueError(f'expected one wheel, found {len(wheels)}')
            command([python, '-m', 'pip', 'install', '--no-deps', wheels[0]], code)
            stage = 'require_native_import'
            command([python, '-c', 'import brainnet_native_experiment as n; assert n.API_VERSION == 1; print(n.__file__)'], code)
            env['BRAINNET_REQUIRE_NATIVE'] = '1'
            stage = 'native_parity'
            command([python, '-m', 'pytest', '-q', '-rs'], code)
            stage = 'native_benchmarks'
            receipts = []
            for fraction in ('.05', '.2', '.8'):
                output = command([python, 'compare.py', '--fraction', fraction], code, capture=True)
                report = json.loads(output)
                counts = assert_native_measurements(report)
                print(json.dumps(report), flush=True)
                receipts.append({'fraction': fraction, 'backends': counts})
            print(json.dumps({'status': 'PASS', 'native_validated_in_tested_cases': True, 'receipts': receipts, 'deployment': False}), flush=True)
            return 0
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError) as error:
        print(json.dumps({'status': 'FAILED', 'stage': stage, 'error': str(error), 'returncode': getattr(error, 'returncode', None)}), flush=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(run())
