"""Streamlit UI for the standalone versioned SOP knowledge base."""
import sqlite3
import streamlit as st
from . import db, knowledge_base as kb

DEMO = {
    kb.CATEGORIES[0]: '# ASR 口语转写演示\n\n## 疑难与仲裁\n无法确认词语时，标记为待复核并交人工仲裁。此规则仅为演示，使用前请审核。',
    kb.CATEGORIES[1]: '# TTS 演示\n\n## 发音不自然\n听到发音不自然时，可在演示流程中标为发音问题，并记录原始音频及理由供复核。',
    kb.CATEGORIES[2]: '# 方言演示\n\n## 方言词不确定\n方言词无法确认时，保留待确认标记并提交方言复核人员；不要猜测词形。',
    kb.CATEGORIES[3]: '# 实验语音学演示\n\n## CV 边界\nCV 边界结合波形、频谱和任务定义判定；记录声学依据，疑难边界由专业人员复核。此规则仅用于实验语音学任务。',
    kb.CATEGORIES[4]: '# 音频检查演示\n\n## 静音处理\n发现静音时记录起止时间并结合任务要求复核，不应未经审核直接删除。',
    kb.CATEGORIES[5]: '# 交付演示\n\n## 验收\n交付前人工核对文件清单、版本与标注字段，记录验收结论。',
}

def docs(): return db.query('SELECT * FROM kb_documents ORDER BY id DESC')
def versions(doc_id): return db.query('SELECT id,document_id,version,filename,sha256,status,created FROM kb_versions WHERE document_id=? ORDER BY id DESC',(doc_id,))
def render(pid, project):
    st.caption('独立知识库 · 已发布版本参与检索 · 上传内容和原文件保存在本地 SQLite')
    tabs=st.tabs(['检索与问答','文档与版本','创建文档','演示内容'])
    with tabs[0]:
        default='TTS' if project['task_type']=='TTS' else 'ASR'
        tasks=list(kb.TASK_CATEGORIES)
        with st.form('kb_search'):
            task=st.selectbox('任务类型（决定允许检索的 SOP 分类）',tasks,index=tasks.index(default))
            st.caption('任务范围：'+ '、'.join(kb.TASK_CATEGORIES[task]))
            question=st.text_area('问题或关键词',placeholder='例如：方言词无法确认时应该如何标注？')
            mode='关键词'
            path=''
            st.caption('公开 Demo 仅提供关键词检索；语义模型需由服务端安全配置。')
            go=st.form_submit_button('检索并回答')
        if go:
            try:
                result=kb.workflow_answer(pid,question,task,mode,path)
                st.info(result['answer'])
                for hit in result['sources']:
                    with st.expander(f"{hit['title']} · v{hit['version']} · {hit['heading']} · {hit['locator']}（相关度 {hit['score']:.2f}）",expanded=True):
                        st.write(hit['text'])
                        st.caption(f"来源：{hit['filename']}，{hit['category']}；文档 #{hit['document_id']} / 版本 #{hit['version_id']} / 片段 #{hit['id']}")
                if result['sources']: st.warning('检索相关度不等于规则正确性；请查看上下文，人工判断是否适用。')
            except Exception: st.error('检索失败，请检查输入或稍后重试。')
        st.caption('关键词采用中文双字词匹配；语义检索使用本地 embedding 的余弦相似度。回答为原文摘录，不调用生成模型。扫描版 PDF 需先 OCR。')
    with tabs[1]:
        all_docs=docs()
        if not all_docs: st.info('尚无文档，请先创建。')
        else:
            doc=st.selectbox('文档',all_docs,format_func=lambda d:f"#{d['id']} {d['title']} · {d['category']}")
            with st.form('kb_edit'):
                title=st.text_input('标题',doc['title']); category=st.selectbox('分类',kb.CATEGORIES,index=kb.CATEGORIES.index(doc['category'])); tags=st.text_input('标签（逗号分隔）',doc['tags']); save=st.form_submit_button('保存文档信息')
            if save:
                if not title.strip(): st.error('标题不能为空')
                else: db.execute('UPDATE kb_documents SET title=?,category=?,tags=? WHERE id=?',(title.strip(),category,tags.strip(),doc['id'])); st.success('已保存；分类修改立即影响检索范围。')
            with st.form('kb_upload_version'):
                version=st.text_input('新版本号',placeholder='例如 1.0'); uploaded=st.file_uploader('上传新版本',type=['docx','pdf','txt','md','markdown']); add=st.form_submit_button('解析并保存草稿')
            if add:
                try:
                    if uploaded is None: raise ValueError('请先选择文件')
                    vid=kb.add_version(doc['id'],version,uploaded.name,uploaded.getvalue()); db.log(pid,'SOP Knowledge Ingestion Workflow','完成',uploaded.name,'解析标题与章节',f'版本 #{vid}（草稿）','','人工审核后发布'); st.success(f'版本 #{vid} 已保存为草稿。')
                except Exception as e:
                    db.log(pid,'SOP Knowledge Ingestion Workflow','失败','上传文档', '解析文件','','解析或保存失败','检查文件、版本和解析内容'); st.error('解析或保存失败，请检查文件格式、内容和版本号。')
            vs=versions(doc['id'])
            if vs:
                v=st.selectbox('查看版本',vs,format_func=lambda x:f"v{x['version']} · {x['status']} · {x['filename']}")
                st.caption(f"SHA-256：{v['sha256']} · 创建时间：{v['created']}")
                chunks=db.query('SELECT heading,locator,text FROM kb_chunks WHERE version_id=? ORDER BY ordinal',(v['id'],))
                for chunk in chunks:
                    with st.expander(f"{chunk['heading']} · {chunk['locator']}"):
                        st.write(chunk['text'])
                blob=db.query('SELECT content FROM kb_versions WHERE id=?',(v['id'],))[0]['content']
                st.download_button('下载原始文件',blob,file_name=v['filename'])
                if v['status']!='已发布' and st.button('人工审核通过并发布此版本'):
                    kb.publish(v['id']); db.log(pid,'SOP Knowledge Ingestion Workflow','完成',f"版本 #{v['id']}",'人工发布并归档旧版本','已发布','','复核分类和适用范围'); st.success('已发布，旧版本已归档。'); st.rerun()
    with tabs[2]:
        with st.form('kb_new'):
            title=st.text_input('新文档标题'); category=st.selectbox('分类',kb.CATEGORIES); tags=st.text_input('标签，用逗号分隔'); create=st.form_submit_button('创建文档')
        if create:
            try: kb.create_document(title,category,tags); st.success('已创建，请在“文档与版本”上传版本。')
            except Exception: st.error('操作失败，请检查文档输入。')
    with tabs[3]:
        st.warning('以下是虚构演示草稿，不是行业标准。导入后仍须人工审阅并逐一发布，才可参与检索。')
        if st.button('导入六类演示草稿'):
            for category,content in DEMO.items():
                title='【演示草稿】'+category
                existing=db.query('SELECT id FROM kb_documents WHERE title=?',(title,))
                if not existing:
                    did=kb.create_document(title,category,'演示,待审核'); kb.add_version(did,'Demo 1.0','demo.md',content.encode('utf-8'))
            db.log(pid,'SOP Knowledge Ingestion Workflow','完成','六类演示草稿','创建演示文档与草稿','待人工审核','','审核并单独发布'); st.success('已导入；已有同名演示文档不会重复创建。')
