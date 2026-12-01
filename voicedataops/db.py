from pathlib import Path
import sqlite3, json, datetime, random, tempfile, contextvars
ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / 'data' / 'voicedataops.db'
_SESSION_DIR = contextvars.ContextVar('voicedataops_session_dir', default=None)

def configure_session(state):
    """Assign a private temporary workspace on every Streamlit rerun."""
    if '_voice_tempdir' not in state:
        state['_voice_tempdir'] = tempfile.TemporaryDirectory(prefix='voicedataops-')
    folder = Path(state['_voice_tempdir'].name)
    _SESSION_DIR.set(folder)
    return folder

def upload_dir():
    folder = _SESSION_DIR.get()
    if folder is None:
        raise RuntimeError('上传必须使用隔离会话')
    target = folder / 'uploads'
    target.mkdir(exist_ok=True)
    return target

def clear_session_context():
    _SESSION_DIR.set(None)
SCHEMA = '''
CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY, name TEXT NOT NULL, client_type TEXT, task_type TEXT, language TEXT, dialect TEXT, domain TEXT, hours REAL, annotation_type TEXT, diarization INTEGER, alignment INTEGER, phonetic INTEGER, qc_ratio REAL, delivery TEXT, deadline TEXT, demo INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS audio(id INTEGER PRIMARY KEY, project_id INTEGER, filename TEXT, path TEXT, sha256 TEXT, duration REAL, sr INTEGER, channels INTEGER, subtype TEXT, size INTEGER, metrics TEXT, issues TEXT, demo INTEGER DEFAULT 0, batch TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS segments(id INTEGER PRIMARY KEY, audio_id INTEGER, start REAL, end REAL, speaker TEXT DEFAULT '', kind TEXT DEFAULT 'speech', features TEXT DEFAULT '{}');
CREATE TABLE IF NOT EXISTS annotations(id INTEGER PRIMARY KEY, segment_id INTEGER UNIQUE, original TEXT DEFAULT '', ai TEXT DEFAULT '', human TEXT DEFAULT '', final TEXT DEFAULT '', tags TEXT DEFAULT '', confidence REAL, status TEXT DEFAULT '待复核', annotator TEXT DEFAULT '', seconds REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS inspections(id INTEGER PRIMARY KEY, segment_id INTEGER, level TEXT, result TEXT, reviewer TEXT, note TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS sops(id INTEGER PRIMARY KEY, project_id INTEGER, title TEXT, version TEXT, content TEXT, status TEXT);
CREATE TABLE IF NOT EXISTS evaluations(id INTEGER PRIMARY KEY, project_id INTEGER, model TEXT, dataset TEXT, kind TEXT, reference TEXT, hypothesis TEXT, metrics TEXT, scene TEXT, demo INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS badcases(id INTEGER PRIMARY KEY, project_id INTEGER, evaluation_id INTEGER, category TEXT, root_cause TEXT, gap TEXT, plan TEXT, regression INTEGER DEFAULT 0, status TEXT DEFAULT '待采集');
CREATE TABLE IF NOT EXISTS estimates(id INTEGER PRIMARY KEY, project_id INTEGER, inputs TEXT, results TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS workflows(id INTEGER PRIMARY KEY, project_id INTEGER, name TEXT, status TEXT, input TEXT, processing TEXT, output TEXT, error TEXT, review TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS versions(id INTEGER PRIMARY KEY, project_id INTEGER, dataset TEXT, model TEXT, note TEXT, created TEXT);
'''
class ClosingConnection(sqlite3.Connection):
    def __exit__(self, exc_type, exc, tb):
        try: return super().__exit__(exc_type, exc, tb)
        finally: self.close()

def connect():
    folder = _SESSION_DIR.get()
    target = folder / 'session.db' if folder is not None else DB
    target.parent.mkdir(parents=True, exist_ok=True)
    c=sqlite3.connect(target, timeout=30, factory=ClosingConnection); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c

def query(sql, args=()):
    with connect() as c: return [dict(x) for x in c.execute(sql,args).fetchall()]
def execute(sql, args=()):
    with connect() as c:
        cur=c.execute(sql,args); return cur.lastrowid

def now(): return datetime.datetime.now().isoformat(timespec='seconds')
def log(project_id,name,status,inputs='',processing='',output='',error='',review=''):
    execute('INSERT INTO workflows(project_id,name,status,input,processing,output,error,review,created) VALUES(?,?,?,?,?,?,?,?,?)',(project_id,name,status,str(inputs),processing,str(output),str(error),review,now()))
def init():
    with connect() as c:
        c.executescript(SCHEMA)
        if 'batch' not in [x[1] for x in c.execute('PRAGMA table_info(audio)')]:
            c.execute("ALTER TABLE audio ADD COLUMN batch TEXT DEFAULT ''")
    if not query('SELECT id FROM projects'):
        pid=execute('INSERT INTO projects(name,client_type,task_type,language,dialect,domain,hours,annotation_type,diarization,alignment,phonetic,qc_ratio,delivery,deadline,demo) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',('【模拟】河南中原官话 ASR 数据项目','虚构客户','ASR','中文','河南中原官话','日常会话',10,'口语转写、时间轴、说话人标签',1,1,0,.2,'WAV + CSV','演示计划',1))
        # Metadata only: no synthetic audio or fabricated transcript is presented as an actual recording.
        with connect() as c:
            for i in range(100):
                c.execute('INSERT INTO audio(project_id,filename,path,duration,sr,channels,size,metrics,issues,demo,batch) VALUES(?,?,?,?,?,?,?,?,?,1,?)',(pid,f'demo_metadata_{i+1:03}.wav','',360,16000,1,0,'{}',json.dumps(['演示元数据，无音频文件'],ensure_ascii=False), f'模拟批次 {i%3+1}'))
        execute('INSERT INTO sops(project_id,title,version,content,status) VALUES(?,?,?,?,?)',(pid,'ASR 口语转写 SOP（模拟）','Demo 1.0','保留口语词与语气词；不清晰处标记 [不清晰]；时间轴使用原始音频秒数；说话人 ID 仅依据授权信息或人工区分。','草稿'))
        log(pid,'Requirement Analysis Workflow','完成','模拟项目','规则生成摘要','演示项目已建立','','人工确认需求')
        from .demo import seed_demo_records
        seed_demo_records(pid)
