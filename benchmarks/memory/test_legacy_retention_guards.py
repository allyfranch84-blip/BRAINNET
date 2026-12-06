"""Isolated execution of the three guarded methods, without importing Win32 REM."""
import ast
import sqlite3
from pathlib import Path
from types import SimpleNamespace
import textwrap

import pytest

ROOT = Path(__file__).resolve().parents[2] / 'BRAIN'
CASES = [
    ('hmem_engine.py', 'HMemEngine', 'compress_episodes_to_schema', ('tree', 0)),
    ('memory_consolidator.py', 'MemoryConsolidator', 'consolidate_long_term_memory', (0,)),
    ('rem_sleep_engine.py', 'REMSleepEngine', 'prune_hmem_nodes', (0,)),
]


def method(filename, cls_name, name):
    source = (ROOT / filename).read_text(encoding='utf-8')
    cls = next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == cls_name)
    fn = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == name)
    code = textwrap.dedent('\n'.join(source.splitlines()[fn.lineno-1:fn.end_lineno]))
    namespace = {}
    exec(compile(code, filename, 'exec'), namespace)
    return namespace[name]


@pytest.mark.parametrize('filename,cls,name,args', CASES)
def test_no_episodic_deletion(filename, cls, name, args, tmp_path):
    path = tmp_path / 'hmem_test.db'
    with sqlite3.connect(path) as conn:
        conn.execute('CREATE TABLE hmem_nodes(node_id TEXT, timestamp REAL, concept_label TEXT, is_permanent INTEGER)')
        conn.executemany('INSERT INTO hmem_nodes VALUES(?,?,?,?)', [('old', 1, 'tree', 0), ('pinned', 2, 'tree', 1)])
        before = list(conn.iterdump())
        instance = SimpleNamespace(_conn=conn, db_path=str(path), hmem_db_path=str(path))
        with pytest.warns(RuntimeWarning, match='no episodes removed'):
            assert method(filename, cls, name)(instance, *args) == 0
        assert before == list(conn.iterdump())
    with sqlite3.connect(path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM hmem_nodes').fetchone()[0] == 2


@pytest.mark.parametrize('filename,cls,name,args', CASES)
def test_no_database_access(filename, cls, name, args):
    class NoAccess:
        def __getattr__(self, name):
            raise AssertionError('unexpected database or engine access: ' + name)
    with pytest.warns(RuntimeWarning, match='no episodes removed'):
        assert method(filename, cls, name)(NoAccess(), *args) == 0
