"""Versioned, source-grounded SOP knowledge base. No generative model required."""
import hashlib
import io
import math
import re
import zipfile
from collections import Counter
from . import db

CATEGORIES = ['ASR 口语转写 SOP','TTS 语音质量评测 SOP','方言语音标注 SOP','实验语音学声学标注 SOP','音频文件质量检查 SOP','数据交付与验收 SOP']
# Explicit task boundaries; phonetics never leaks into commercial transcription.
TASK_CATEGORIES = {
    'ASR': [CATEGORIES[0], CATEGORIES[2], CATEGORIES[4], CATEGORIES[5]],
    'TTS': [CATEGORIES[1], CATEGORIES[4], CATEGORIES[5]],
    '方言': [CATEGORIES[2], CATEGORIES[0], CATEGORIES[4], CATEGORIES[5]],
    '实验语音学': [CATEGORIES[3], CATEGORIES[4], CATEGORIES[5]],
    '音频质检': [CATEGORIES[4]], '数据交付': [CATEGORIES[5]],
}
SCHEMA = '''
CREATE TABLE IF NOT EXISTS kb_documents (
 id INTEGER PRIMARY KEY, title TEXT NOT NULL, category TEXT NOT NULL, tags TEXT NOT NULL DEFAULT '',
 created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kb_versions (
 id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL REFERENCES kb_documents(id),
 version TEXT NOT NULL, filename TEXT NOT NULL, sha256 TEXT NOT NULL, content BLOB NOT NULL,
 status TEXT NOT NULL DEFAULT '草稿', created TEXT NOT NULL,
 UNIQUE(document_id, version));
CREATE TABLE IF NOT EXISTS kb_chunks (
 id INTEGER PRIMARY KEY, version_id INTEGER NOT NULL REFERENCES kb_versions(id),
 heading TEXT NOT NULL, locator TEXT NOT NULL, text TEXT NOT NULL, ordinal INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS kb_chunks_version ON kb_chunks(version_id);
'''

def init():
    with db.connect() as c: c.executescript(SCHEMA)

def parse(filename, data):
    """Return (heading, locator, text) sections; reject unreadable/empty documents."""
    ext=filename.rsplit('.',1)[-1].lower() if '.' in filename else ''
    blocks=[]
    if ext in ('txt','md','markdown'):
        try: text=data.decode('utf-8-sig')
        except UnicodeDecodeError as exc: raise ValueError('文本必须为 UTF-8 编码') from exc
        for i,line in enumerate(text.splitlines(),1): blocks.append((line, f'行 {i}', False))
    elif ext=='docx':
        # Bound DOCX ZIP expansion before python-docx parses XML.
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                infos=archive.infolist()
                if len(infos)>2000 or sum(i.file_size for i in infos)>30*1024*1024:
                    raise ValueError('DOCX 解压后过大')
        except zipfile.BadZipFile as exc:
            raise ValueError('DOCX 文件无效') from exc
        from docx import Document
        doc=Document(io.BytesIO(data))
        for i,p in enumerate(doc.paragraphs,1):
            blocks.append((p.text,f'段落 {i}',bool(p.style and p.style.name.lower().startswith(('heading','标题')))))
        # Preserve tables in document order only approximately; locator is explicit.
        for ti,table in enumerate(doc.tables,1):
            for ri,row in enumerate(table.rows,1): blocks.append((' | '.join(cell.text for cell in row.cells),f'表 {ti} 行 {ri}',False))
    elif ext=='pdf':
        from pypdf import PdfReader
        reader=PdfReader(io.BytesIO(data))
        if reader.is_encrypted: raise ValueError('加密 PDF 不支持解析')
        if len(reader.pages)>100: raise ValueError('PDF 超过 100 页限制')
        for page_no,page in enumerate(reader.pages,1):
            for line in (page.extract_text() or '').splitlines(): blocks.append((line,f'第 {page_no} 页',False))
    else: raise ValueError('仅支持 DOCX、PDF、TXT、Markdown')
    heading='正文'; output=[]; buf=[]; start=''
    def flush():
        nonlocal buf,start
        if buf:
            text='\n'.join(buf).strip()
            # Bound retrieval size without discarding text.
            for offset in range(0,len(text),1200): output.append((heading,start,text[offset:offset+1200]))
        buf=[]; start=''
    for line,locator,is_heading in blocks:
        line=line.strip()
        if not line:
            flush(); continue
        match=re.match(r'^(#{1,6})\s+(.+)$',line)
        numbered=re.match(r'^(?:第[一二三四五六七八九十百\d]+[章节条](?:[\s：:、.]|$)|\d+(?:\.\d+){0,3}[、. ])\s*\S',line)
        if is_heading or match or (numbered and len(line)<100):
            flush(); heading=(match.group(2) if match else line); continue
        if not buf: start=locator
        buf.append(line)
        if sum(map(len,buf))>=1200: flush()
    flush()
    if not output: raise ValueError('未提取到正文；扫描件 PDF 请先 OCR，或检查文档内容')
    return output

def create_document(title, category, tags=''):
    title=title.strip()
    if not title or category not in CATEGORIES: raise ValueError('请输入标题并选择有效分类')
    return db.execute('INSERT INTO kb_documents(title,category,tags,created) VALUES(?,?,?,?)',(title,category,tags.strip(),db.now()))

def add_version(document_id, version, filename, data):
    if not version.strip(): raise ValueError('请输入版本号')
    if len(data)>20*1024*1024: raise ValueError('文件超过 20 MB 限制')
    totals=db.query('SELECT COUNT(*) AS n,COALESCE(SUM(LENGTH(content)),0) AS size FROM kb_versions')[0]
    if totals['n']>=20 or totals['size']+len(data)>100*1024*1024: raise ValueError('知识库版本数量或总大小超过会话限制')
    if not db.query('SELECT id FROM kb_documents WHERE id=?',(document_id,)): raise ValueError('文档不存在')
    chunks=parse(filename,data)
    with db.connect() as c:
        cur=c.execute('INSERT INTO kb_versions(document_id,version,filename,sha256,content,status,created) VALUES(?,?,?,?,?,?,?)',(document_id,version.strip(),filename,hashlib.sha256(data).hexdigest(),data,'草稿',db.now()))
        vid=cur.lastrowid
        c.executemany('INSERT INTO kb_chunks(version_id,heading,locator,text,ordinal) VALUES(?,?,?,?,?)',[(vid,h,l,t,i) for i,(h,l,t) in enumerate(chunks)])
    return vid

def publish(version_id):
    # Atomic promotion; only a single current version is searchable per document.
    with db.connect() as c:
        row=c.execute('SELECT document_id FROM kb_versions WHERE id=?',(version_id,)).fetchone()
        if row is None: raise ValueError('版本不存在')
        c.execute("UPDATE kb_versions SET status='已归档' WHERE document_id=? AND status='已发布'",(row['document_id'],))
        c.execute("UPDATE kb_versions SET status='已发布' WHERE id=?",(version_id,))

def tokens(text):
    # Character bigrams make keyword search useful without external Chinese tokenizer.
    text=text.lower(); words=re.findall(r'[a-z0-9]+|[\u4e00-\u9fff]+',text); out=[]
    for word in words:
        if re.fullmatch(r'[\u4e00-\u9fff]+',word): out.extend(word[i:i+2] for i in range(len(word)-1))
        else: out.append(word)
    return out

def _candidates(task):
    if task not in TASK_CATEGORIES: raise ValueError('请选择有效任务类型')
    categories=TASK_CATEGORIES[task]; placeholders=','.join('?' for _ in categories)
    return db.query(f"SELECT c.id,c.heading,c.locator,c.text,c.ordinal,v.version,v.filename,v.id AS version_id,d.id AS document_id,d.title,d.category,d.tags FROM kb_chunks c JOIN kb_versions v ON c.version_id=v.id JOIN kb_documents d ON v.document_id=d.id WHERE v.status='已发布' AND d.category IN ({placeholders}) ORDER BY c.id",categories)

def search(question,task,mode='关键词',model_path='',limit=5):
    if not question.strip(): raise ValueError('请输入检索问题')
    rows=_candidates(task)
    if not rows: return []
    if mode=='语义':
        if not model_path.strip(): raise ValueError('语义检索需要配置本地 sentence-transformers 模型目录')
        from sentence_transformers import SentenceTransformer
        # Never download a model or transmit the query/document to a hosted service.
        model=SentenceTransformer(model_path,local_files_only=True)
        vectors=model.encode([question]+[r['heading']+'\n'+r['text'] for r in rows],normalize_embeddings=True)
        scores=[float(vectors[0] @ x) for x in vectors[1:]]
        # A similarity threshold is a filter, not a factual guarantee.
        threshold=.45
    elif mode=='关键词':
        q=Counter(tokens(question)); scores=[]
        for r in rows:
            candidate=set(tokens(' '.join([r['title'],r['heading'],r['tags'],r['text']]))); scores.append(sum(n for t,n in q.items() if t in candidate)/max(sum(q.values()),1))
        threshold=.18
    else: raise ValueError('不支持的检索方式')
    matches=[]
    for row,score in zip(rows,scores):
        if score>=threshold: matches.append(dict(row,score=score))
    return sorted(matches,key=lambda x:(-x['score'],x['id']))[:max(1,min(limit,20))]

def answer(question,task,mode='关键词',model_path='',limit=5):
    hits=search(question,task,mode,model_path,limit)
    if not hits: return {'answer':'未在该任务允许使用的已发布 SOP 中找到充分依据，请人工查阅或补充规范。','sources':[]}
    # Extractive only: never invent a rule or imply a generative synthesis.
    return {'answer':'以下为检索到的 SOP 原文摘录，是否适用于当前样本须由人工确认：', 'sources':hits}

def workflow_answer(project_id,question,task,mode='关键词',model_path=''):
    """Public workflow entry point; logs inputs, outcome, failure, and review point."""
    try:
        result=answer(question,task,mode,model_path)
        db.log(project_id,'SOP Knowledge Retrieval Workflow','完成',f'{task}: {question}',f'{mode}检索已发布版本',f"{len(result['sources'])} 个来源；片段 ID：{[x['id'] for x in result['sources']]}",'', '人工核对来源与适用范围')
        return result
    except Exception as exc:
        db.log(project_id,'SOP Knowledge Retrieval Workflow','失败',f'{task}: {question}',f'{mode}检索','',str(exc),'人工排查及核对规范')
        raise
