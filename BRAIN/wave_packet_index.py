"""Experimental scoped reference catalog for a dedicated BNWV directory.
All writers must use this catalog. Payload quota is not a filesystem quota.
No HMEM/MOAC/P-DAG migrations or automatic forgetting.
"""
from contextlib import contextmanager, closing
from hashlib import sha256
import sqlite3
import time
from wave_packet_store import WavePacketStore, _scope, _key, _encode


MAX_REFERENCES = 100000
MAX_FILES = 100000


def _label(value):
    if not isinstance(value,str) or not 1<=len(value)<=256 or not value.strip() or any(ord(c)<32 for c in value):
        raise ValueError('INVALID_REFERENCE')
    return value


class WavePacketIndex:
    def __init__(self,directory,*,quota_bytes=256*1024*1024,cache_bytes=8*1024*1024,read_only=False):
        if type(read_only) is not bool:raise ValueError('INVALID_READ_POLICY')
        self.read_only=read_only
        if type(quota_bytes) is not int or not 1<=quota_bytes<=1024**4:
            raise ValueError('INVALID_QUOTA')
        self.store=WavePacketStore(directory,cache_bytes=cache_bytes)
        self.path=self.store.root/'bnwv-index.sqlite3'
        self.quota_bytes=quota_bytes
        with self._transaction() as con:
            version=con.execute('PRAGMA user_version').fetchone()[0]
            if version==0:
                if self.read_only:raise ValueError('UNINITIALIZED_INDEX')
                if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' LIMIT 1").fetchone():
                    raise ValueError('UNRECOGNIZED_INDEX')
                con.execute('CREATE TABLE policy (quota INTEGER NOT NULL)')
                con.execute('INSERT INTO policy VALUES (?)',(quota_bytes,))
                con.execute('''CREATE TABLE refs (scope BLOB NOT NULL, reference TEXT NOT NULL,
                    anchor TEXT NOT NULL, packet TEXT NOT NULL, created REAL NOT NULL,
                    PRIMARY KEY(scope,reference))''')
                con.execute('CREATE INDEX by_anchor ON refs(scope,anchor,reference)')
                con.execute('CREATE INDEX by_packet ON refs(packet)')
                con.execute('PRAGMA user_version=1')
            elif version!=1:
                raise ValueError('UNSUPPORTED_INDEX_VERSION')
            policy=con.execute('SELECT quota FROM policy').fetchall()
            if self.read_only:
                if (len(policy)!=1 or type(policy[0][0]) is not int
                        or not 1<=policy[0][0]<=1024**4):
                    raise ValueError('INVALID_QUOTA_POLICY')
                self.quota_bytes=policy[0][0]
            elif policy!=[(quota_bytes,)]:
                raise ValueError('QUOTA_POLICY_MISMATCH')

    @contextmanager
    def _transaction(self):
        # Serialize catalog writers across instances; filesystem and SQL are
        # not one atomic transaction. Interrupted admission may leave an orphan.
        if self.read_only:
            # Never create a catalog or acquire a writer reservation for recall.
            with closing(sqlite3.connect(self.path.resolve().as_uri()+'?mode=ro',
                                         uri=True,timeout=.1,isolation_level=None)) as con:
                con.execute('PRAGMA query_only=ON')
                con.execute('BEGIN')
                try:
                    yield con
                finally:
                    con.execute('ROLLBACK')
            return
        with closing(sqlite3.connect(self.path,timeout=2.,isolation_level=None)) as con:
            con.execute('BEGIN IMMEDIATE')
            try:
                yield con
                con.execute('COMMIT')
            except BaseException:
                con.execute('ROLLBACK')
                raise

    def _usage(self):
        size=count=0
        for p in self.store.root.iterdir():
            if p.suffix!='.bnwv' and not p.name.startswith('.bnwv-'):
                continue
            if p.is_symlink() or not p.is_file():
                raise ValueError('INVALID_PACKET_DIRECTORY')
            size+=p.stat().st_size
            count+=1
            if count>MAX_FILES:
                raise ValueError('FILE_LIMIT')
        return size,count

    def put(self,scope,reference,anchor,values,*,allow_lossy=False,phase8=False):
        if self.read_only:raise PermissionError('READ_ONLY_INDEX')
        ident=_scope(scope); reference=_label(reference); anchor=_label(anchor)
        data,codec,metrics=_encode(values,ident,allow_lossy,phase8=phase8)
        key=sha256(data).hexdigest()
        with self._transaction() as con:
            prior=con.execute('SELECT anchor,packet FROM refs WHERE scope=? AND reference=?',(ident,reference)).fetchone()
            if prior is not None and prior!=(anchor,key):
                raise ValueError('REFERENCE_CONFLICT')
            path=self.store._path(key)
            used,count=self._usage()
            if not path.exists() and (used+len(data)>self.quota_bytes or count>=MAX_FILES):
                raise ValueError('DISK_QUOTA')
            if prior is None and con.execute('SELECT COUNT(*) FROM refs').fetchone()[0]>=MAX_REFERENCES:
                raise ValueError('REFERENCE_LIMIT')
            result=self.store._publish(data,codec,metrics)
            if prior is None:
                con.execute('INSERT INTO refs VALUES (?,?,?,?,?)',(ident,reference,anchor,key,time.time()))
        return {**result,'reference':reference,'anchor':anchor,'deduplicated_reference':prior is not None}

    def find(self,scope,anchor,*,limit=16):
        if type(limit) is not int or not 1<=limit<=64:
            raise ValueError('INVALID_LIMIT')
        with self._transaction() as con:
            rows=con.execute('SELECT reference,packet FROM refs WHERE scope=? AND anchor=? ORDER BY reference LIMIT ?',(_scope(scope),_label(anchor),limit+1)).fetchall()
        return {'status':'TRUNCATED' if len(rows)>limit else 'CANDIDATES' if rows else 'NO_MATCH',
                'references':[{'reference':r,'key':k} for r,k in rows[:limit]],
                'identity_verified':False,'action_authorized':False}

    def scan_prefix(self,scope,prefix,*,limit=32):
        """Bounded reference metadata only, stable order within one scope."""
        if (not isinstance(prefix,str) or not 2<=len(prefix)<=128 or not prefix.isascii()
                or not prefix.endswith(':') or any(ord(c)<33 for c in prefix)
                or type(limit) is not int or not 1<=limit<=64):
            raise ValueError('INVALID_SCAN')
        with self._transaction() as con:
            rows=con.execute('SELECT reference FROM refs WHERE scope=? AND reference>=? AND reference<? ORDER BY reference LIMIT ?',
                             (_scope(scope),prefix,prefix[:-1]+';',limit+1)).fetchall()
        return {'references':[r[0] for r in rows[:limit]],'truncated':len(rows)>limit}

    def get(self,scope,reference,*,verify=True):
        with self._transaction() as con:
            row=con.execute('SELECT packet FROM refs WHERE scope=? AND reference=?',(_scope(scope),_label(reference))).fetchone()
            if row is None:
                raise KeyError('REFERENCE_NOT_FOUND')
            return self.store.get(scope,row[0],verify=verify)

    def get_for_scoring(self,scope,reference):
        with self._transaction() as con:
            row=con.execute('SELECT packet FROM refs WHERE scope=? AND reference=?',
                            (_scope(scope),_label(reference))).fetchone()
            if row is None:
                raise KeyError('REFERENCE_NOT_FOUND')
            return self.store.get_for_scoring(scope,row[0])

    def release(self,scope,reference):
        """Unlink one derived reference explicitly; never delete source memory."""
        if self.read_only:raise PermissionError('READ_ONLY_INDEX')
        with self._transaction() as con:
            n=con.execute('DELETE FROM refs WHERE scope=? AND reference=?',(_scope(scope),_label(reference))).rowcount
        return bool(n)

    def reclaim(self,key):
        """Explicit host maintenance of a named, unreferenced derived packet."""
        if self.read_only:raise PermissionError('READ_ONLY_INDEX')
        path=self.store._path(_key(key))
        with self._transaction() as con:
            if con.execute('SELECT 1 FROM refs WHERE packet=? LIMIT 1',(key,)).fetchone():
                raise ValueError('PACKET_REFERENCED')
            if path.is_symlink():
                raise ValueError('INVALID_PACKET_DIRECTORY')
            if not path.exists():
                return False
            path.unlink()
            self.store.clear_cache()
        return True

    def snapshot(self):
        with self._transaction() as con:
            used,count=self._usage()
            refs=con.execute('SELECT COUNT(*) FROM refs').fetchone()[0]
        return {'schema':'waves.packet_index.v1','payload_bytes':used,'quota_bytes':self.quota_bytes,
                'payload_files':count,'references':refs,'cache':self.store.snapshot(),
                'action_authorized':False}
