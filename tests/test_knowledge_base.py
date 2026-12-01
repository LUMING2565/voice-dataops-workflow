import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from voicedataops import db, knowledge_base as kb

class KnowledgeBaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir='work'); self.old=db.DB; db.DB=Path(self.tmp.name)/'test.db'; db.init(); kb.init()
    def tearDown(self): db.DB=self.old; self.tmp.cleanup()
    def add(self,cat,text,version='1'):
        did=kb.create_document('测试文档',cat,'测试'); vid=kb.add_version(did,version,'rules.md',text.encode()); return did,vid
    def test_sections_and_utf8(self):
        chunks=kb.parse('rules.md','# 章节\n\n第一条规则\n\n## 子章节\n第二条规则'.encode())
        self.assertEqual(chunks,[('章节','行 3','第一条规则'),('子章节','行 6','第二条规则')])
        with self.assertRaises(ValueError): kb.parse('scan.pdfx',b'abc')
        with self.assertRaises(ValueError): kb.parse('empty.txt',b' ')
    def test_docx(self):
        from docx import Document
        d=Document(); d.add_heading('边界',level=1); d.add_paragraph('边界由人工确认。'); stream=io.BytesIO(); d.save(stream)
        chunks=kb.parse('a.docx',stream.getvalue()); self.assertEqual(chunks[0][0],'边界'); self.assertIn('人工确认',chunks[0][2])
    def test_pdf(self):
        from reportlab.pdfgen import canvas
        stream=io.BytesIO(); c=canvas.Canvas(stream); c.drawString(40,800,'Check silence manually.'); c.save()
        chunks=kb.parse('a.pdf',stream.getvalue()); self.assertEqual(chunks[0][1],'第 1 页'); self.assertIn('silence',chunks[0][2])
    def test_publish_version_and_scope(self):
        did,v1=self.add(kb.CATEGORIES[3],'# CV 边界\n\nCV 边界需要查看频谱。'); self.assertFalse(kb.search('CV 边界频谱','实验语音学'))
        kb.publish(v1); self.assertEqual(len(kb.search('CV 边界频谱','实验语音学')),1); self.assertFalse(kb.search('CV 边界频谱','ASR'))
        v2=kb.add_version(did,'2','new.txt','新版本：边界需要复核。'.encode()); kb.publish(v2)
        statuses=db.query('SELECT version,status FROM kb_versions WHERE document_id=? ORDER BY id',(did,)); self.assertEqual([x['status'] for x in statuses],['已归档','已发布'])
        self.assertEqual(kb.search('边界需要复核','实验语音学')[0]['version'],'2')
    def test_no_evidence_and_logging(self):
        result=kb.workflow_answer(1,'未知规则','ASR'); self.assertIn('未在',result['answer']); self.assertEqual(result['sources'],[])
        with self.assertRaises(ValueError): kb.workflow_answer(1,'','ASR')
        logs=db.query("SELECT * FROM workflows WHERE name='SOP Knowledge Retrieval Workflow' ORDER BY id"); self.assertEqual([x['status'] for x in logs],['完成','失败']); self.assertIn('输入',logs[-1]['error'])
    def test_duplicate_version_rolls_back(self):
        did,_=self.add(kb.CATEGORIES[0],'# 规范\n\n标注原文')
        with self.assertRaises(Exception): kb.add_version(did,'1','dup.md',b'new text')
        self.assertEqual(len(db.query('SELECT * FROM kb_versions WHERE document_id=?',(did,))),1)
    def test_semantic_with_local_encoder(self):
        import sys, types
        import numpy as np
        _,v=self.add(kb.CATEGORIES[0],'# 转写\n\n方言词待人工确认。'); kb.publish(v)
        class FakeEncoder:
            def __init__(self,path,local_files_only=False):
                self.path=path; self.local=local_files_only
                if not local_files_only: raise AssertionError('必须禁止下载')
            def encode(self,texts,normalize_embeddings=False):
                return np.array([[1.,0.]]*len(texts))
        with patch.dict(sys.modules,{'sentence_transformers':types.SimpleNamespace(SentenceTransformer=FakeEncoder)}):
            result=kb.search('方言词待确认','ASR','语义','local-model')
        self.assertEqual(result[0]['score'],1.0)
        self.assertEqual(result[0]['heading'],'转写')
        self.assertEqual(result[0]['locator'],'行 3')
    def test_semantic_without_model_is_explicit(self):
        _,v=self.add(kb.CATEGORIES[0],'# 规范\n\n原文规则'); kb.publish(v)
        with self.assertRaisesRegex(ValueError,'本地'): kb.search('规则','ASR','语义')

if __name__=='__main__': unittest.main()
