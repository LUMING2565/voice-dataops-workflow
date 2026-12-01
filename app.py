import json, tempfile, traceback
from pathlib import Path
import pandas as pd
import numpy as np
import streamlit as st
import plotly.express as px
from voicedataops import db, core, audio, knowledge_base as kb

st.set_page_config(page_title='VoiceDataOps',page_icon='🎙️',layout='wide')
db.configure_session(st.session_state)
db.init()
kb.init()
st.markdown('''<style>
.stApp {background:#f8fafc;color:#172b46} .block-container{padding-top:2rem;max-width:1500px}
[data-testid="stSidebar"] {background:#eef3f8} [data-testid="stMetric"]{background:white;padding:14px 16px;border:1px solid #e2e8f0;border-radius:8px}
h1,h2,h3 {color:#143357} [data-testid="stCaptionContainer"]{color:#5d718a}
.stButton>button[kind="primary"]{background:#174b82;border-color:#174b82}
.demo-label{color:#985200;background:#fff2dc;padding:3px 9px;border-radius:4px;font-size:.82rem;font-weight:600}
.real-label{color:#16633e;background:#e5f6ed;padding:3px 9px;border-radius:4px;font-size:.82rem;font-weight:600}
</style>''',unsafe_allow_html=True)
st.sidebar.title('🎙️ VoiceDataOps')
st.sidebar.caption('AI Speech Data Production & Evaluation Platform')
pages=['项目总览','客户需求管理','商业报价与成本估算','数据集管理','音频预处理','语音参数分析','AI 辅助标注','人工复核','数据质量管理','标注 SOP 管理','SOP 知识库','模型评测','Bad Case 分析','数据交付报告','Workflow 运行记录']
page=st.sidebar.radio('导航',pages)
projects=db.query('SELECT * FROM projects ORDER BY id')
selected=st.sidebar.selectbox('当前项目',projects,format_func=lambda x:x['name'])
pid=selected['id']
st.sidebar.warning('Demo Environment｜虚构业务数据 · 无须登录')
st.sidebar.caption('匿名体验数据仅在当前会话中使用，刷新或服务重启后可能丢失。')
st.title(page)
st.caption('VoiceDataOps / '+selected['name']+(' / 模拟项目' if selected['demo'] else ' / 会话项目'))
st.markdown('<span class="demo-label">Demo Environment · 模拟业务数据</span>　<span class="real-label">用户上传 · 本次会话计算</span>',unsafe_allow_html=True)

def frame(rows): return pd.DataFrame(rows)
def table(rows):
    if rows: st.dataframe(frame(rows).drop(columns=['path','sha256'],errors='ignore'),use_container_width=True,hide_index=True)
    else: st.info('暂无记录。')
def log(name,inp,proc,out,review,status='完成',err=''):
    db.log(pid,name,status,inp,proc,out,err,review)
def selector(rows,label,fmt):
    if not rows: st.info('暂无可用记录，请先完成上游步骤。'); return None
    return st.selectbox(label,rows,format_func=fmt)
def audio_rows(real=False): return db.query('SELECT * FROM audio WHERE project_id=?'+(' AND path != ""' if real else '')+' ORDER BY id DESC',(pid,))
def segments(): return db.query('SELECT s.*,a.filename,a.path FROM segments s JOIN audio a ON a.id=s.audio_id WHERE a.project_id=? ORDER BY s.id DESC',(pid,))
def annotations(): return db.query('SELECT n.*,s.audio_id,s.start,s.end,a.filename FROM annotations n JOIN segments s ON s.id=n.segment_id JOIN audio a ON a.id=s.audio_id WHERE a.project_id=? ORDER BY n.id DESC',(pid,))

def save_audio(upload,expected):
    return audio.save_uploaded_audio(pid,upload,expected)

if page=='项目总览':
    a=audio_rows(); an=annotations()
    ins=db.query('SELECT i.*,a.demo AS source_demo,a.id AS source_audio FROM inspections i JOIN segments s ON i.segment_id=s.id JOIN audio a ON s.audio_id=a.id WHERE a.project_id=?',(pid,))
    bad=db.query('SELECT b.*,e.demo AS source_demo FROM badcases b LEFT JOIN evaluations e ON b.evaluation_id=e.id WHERE b.project_id=?',(pid,)); est=db.query('SELECT * FROM estimates WHERE project_id=? ORDER BY id DESC LIMIT 1',(pid,))
    qc=[x for x in ins if x['result'] in ('通过','不通过')]
    st.caption('项目视图含演示和会话记录；下方质检与样本数据按来源拆分，演示数值不代表真实业务。')
    metrics=[('项目总数',len(projects)),('音频总时长',f"{sum(x['duration'] or 0 for x in a)/3600:.2f} h"),('已处理音频',len([x for x in a if x['path']])),('已确认标注',len([x for x in an if x['status']=='已确认'])),('质检通过率',f"{sum(x['result']=='通过' for x in qc)/len(qc):.1%}" if qc else '暂无'),('待人工复核',len([x for x in an if x['status']!='已确认'])),('Bad Case',len(bad)),('项目成本估算',f"¥{json.loads(est[0]['results'])['total']:.2f}" if est else '暂无')]
    for i in range(0,8,4):
        for col,(label,val) in zip(st.columns(4),metrics[i:i+4]): col.metric(label,val)
    demo_count=sum(bool(x['demo']) for x in a); real_count=len(a)-demo_count
    st.info(f'模拟元数据 {demo_count} 条；本次上传 {real_count} 条。模拟音频无可播放录音，语音分析仅针对上传文件。')
    demo_qc=[x for x in qc if x['source_demo']]; real_qc=[x for x in qc if not x['source_demo']]
    source_cols=st.columns(2)
    for label,items,col in [('模拟检查',demo_qc,source_cols[0]),('本次会话检查',real_qc,source_cols[1])]:
        col.caption(label+'：'+(f"{sum(x['result']=='通过' for x in items)}/{len(items)} 通过" if items else '暂无记录'))
    st.subheader('数据生产进度')
    total=len(segments()); confirmed=sum(x['status']=='已确认' for x in an)
    st.progress(min(1.,confirmed/total) if total else 0., text=f'已确认 {confirmed} / {total} 个片段')
    st.caption('进度以已建立片段为分母；模拟数据用于界面演示。')
    left,right=st.columns(2)
    with left:
        st.subheader('数据质量趋势')
        if qc:
            q=frame(qc); q['日期']=q['created'].str[:10]; q['来源']=q['source_demo'].map({1:'模拟',0:'本次会话'}); q['通过']=q['result'].eq('通过').astype(int)
            trend=q.groupby(['日期','来源'],as_index=False)['通过'].mean(); st.plotly_chart(px.line(trend,x='日期',y='通过',color='来源',markers=True,labels={'通过':'检查事件通过率'}),use_container_width=True)
        else: st.caption('尚无质量检查记录。')
    with right:
        st.subheader('错误类型分布')
        if bad:
            cases=frame(bad); cases['来源']=cases['source_demo'].map({1:'模拟',0:'本次会话'}).fillna('未关联评测')
            st.plotly_chart(px.histogram(cases,x='category',color='来源',barmode='group',labels={'category':'错误类型'},color_discrete_map={'模拟':'#dc8c23','本次会话':'#2b8a5a'}),use_container_width=True)
        else: st.caption('尚无 Bad Case 记录。')
    st.subheader('各任务执行状态')
    table(db.query('SELECT name,status,created FROM workflows WHERE project_id=? ORDER BY id DESC LIMIT 10',(pid,)))
    st.subheader('各批次质检结果')
    batch_checks=db.query('SELECT a.batch, a.demo, i.result FROM inspections i JOIN segments s ON i.segment_id=s.id JOIN audio a ON s.audio_id=a.id WHERE a.project_id=? AND a.batch IS NOT NULL AND a.batch != ? AND i.result IN (?,?)',(pid,'','通过','不通过'))
    if batch_checks:
        b=frame(batch_checks); b['来源']=b['demo'].map({1:'模拟',0:'本次会话'}); b['通过']=b['result'].eq('通过').astype(int)
        b=b.groupby(['batch','来源'],as_index=False)['通过'].mean()
        st.plotly_chart(px.bar(b,x='batch',y='通过',color='来源',barmode='group',labels={'batch':'批次','通过':'检查事件通过率'},color_discrete_map={'模拟':'#dc8c23','本次会话':'#2b8a5a'}),use_container_width=True)
        st.caption('按检查事件统计，不代表去重后的样本合格率。')
    else: st.caption('暂无带批次的检查事件。')

elif page=='客户需求管理':
    with st.form('project'):
        name=st.text_input('项目名称'); c1,c2,c3=st.columns(3)
        client=c1.text_input('客户类型','企业'); task=c2.selectbox('任务类型',['ASR','TTS','语音大模型']); language=c3.text_input('语言','中文')
        dialect=c1.text_input('方言'); domain=c2.text_input('领域','日常会话'); hours=c3.number_input('目标时长（小时）',min_value=0.0,value=10.0)
        ann=st.text_input('标注类型','口语转写、时间轴、说话人标签'); c1,c2,c3=st.columns(3)
        diar=c1.checkbox('说话人分离'); align=c2.checkbox('时间轴对齐'); phon=c3.checkbox('语音学标注'); qc=st.slider('质检比例',0,100,20)/100
        delivery=st.text_input('交付格式','WAV + CSV'); deadline=st.date_input('截止日期'); submit=st.form_submit_button('创建项目')
    if submit:
        if not name.strip(): st.error('请输入项目名称。')
        else:
            new=db.execute('INSERT INTO projects(name,client_type,task_type,language,dialect,domain,hours,annotation_type,diarization,alignment,phonetic,qc_ratio,delivery,deadline,demo) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)',(name,client,task,language,dialect,domain,hours,ann,diar,align,phon,qc,delivery,str(deadline)))
            db.log(new,'Requirement Analysis Workflow','完成',name,'规则分析','项目已创建','','人工确认需求'); st.success('已创建项目，请从侧栏切换。')
    st.subheader('需求分析建议（规则草稿，需人工确认）')
    st.markdown(f"""- **摘要**：{selected['task_type']}，{selected['language']} / {selected['dialect'] or '未指定方言'}，目标 {selected['hours']} 小时；标注：{selected['annotation_type']}。
- **采集**：按场景和授权元数据规划覆盖度，明确知情同意、录音条件及样本来源。
- **标注**：建立转写与时间边界规则；{'人工或接入模型区分说话人' if selected['diarization'] else '按需记录说话人'}，疑难样本复核。
- **质量**：检查文件、标签与时间范围；按 {selected['qc_ratio']:.0%} 抽检并仲裁。
- **交付**：建议包含音频、UTF-8 标注、字段说明与版本清单（需求：{selected['delivery']}）。
- **风险**：方言覆盖不足、噪声与授权缺失；工期和采集配额需人工核验。""")

elif page=='商业报价与成本估算':
    st.info('以下单价和产能均为可编辑的模拟参数，不代表市场价格。')
    c1,c2,c3=st.columns(3); hours=c1.number_input('音频小时',0.0,value=float(selected['hours'])); count=c2.number_input('音频条数',0,value=100); complexity=c3.number_input('标注复杂度系数',0.1,value=1.0,step=.1)
    qc=st.slider('质检比例',0,100,int(selected['qc_ratio']*100))/100
    c=st.columns(3); rates={}
    for i,(key,label,val) in enumerate([('collection','采集 / 小时',100.),('processing','预处理 / 小时',20.),('per_file','预处理 / 条',.1),('annotation','标注 / 小时',80.),('inspection','质检 / 抽检小时',40.),('management','管理 / 小时',15.),('cloud','云服务 / 小时',5.)]): rates[key]=c[i%3].number_input(label,min_value=0.,value=val,key=key)
    c1,c2,c3=st.columns(3); prod=c1.number_input('每人工小时可处理音频小时数',.01,value=.25); work=c2.number_input('每日总人工小时（含多人）',.1,value=8.); margin=c3.slider('目标毛利率',0,90,20)/100
    if st.button('计算并保存报价'):
        res=core.estimate(hours,count,complexity,qc,rates,prod,work,margin); db.execute('INSERT INTO estimates(project_id,inputs,results,created) VALUES(?,?,?,?)',(pid,json.dumps({'hours':hours,'count':count,'complexity':complexity,'qc':qc,'rates':rates,'productivity':prod,'work_hours':work,'margin':margin}),json.dumps(res,ensure_ascii=False),db.now())); log('Commercial Estimation Workflow','可配置费率','成本分项求和，报价=成本/(1-毛利率)',res,'人工审核报价'); st.success(f"模拟成本 ¥{res['total']:.2f}；建议报价 ¥{res['quote']:.2f}；{res['person_hours']:.1f} 人时，约 {res['days']} 工作日（仅标注产能）")
    table(db.query('SELECT id,results,created FROM estimates WHERE project_id=? ORDER BY id DESC',(pid,)))

elif page=='数据集管理':
    st.info('支持 WAV、FLAC、MP3、OGG；每个文件限 20 MB、120 秒、48 kHz、双声道。仅会话临时存储，具体解码能力取决于 libsndfile。')
    files=st.file_uploader('批量导入音频',type=['wav','flac','mp3','ogg'],accept_multiple_files=True); sr=st.number_input('目标采样率 Hz',8000,192000,16000)
    if st.button('导入并检查'):
        for f in files:
            try:
                aid=save_audio(f,sr); log('Audio Preprocessing Workflow',f.name,'解码、哈希、质量检查',f'音频 ID {aid}','处理异常需复核'); st.success(f'{f.name} 已导入')
            except Exception as e: log('Audio Preprocessing Workflow',f.name,'解码、哈希、质量检查','', '人工检查源文件','失败',type(e).__name__); st.error(f'{f.name}: 导入失败，请检查文件格式与大小。')
    listed=audio_rows()
    if listed:
        for row in listed:
            row['来源']='模拟元数据' if row['demo'] else '本次会话上传'
            row['格式']=Path(row['filename']).suffix.lower().lstrip('.')
        st.dataframe(frame(listed)[['id','来源','batch','filename','格式','duration','sr','channels','subtype','issues']],use_container_width=True,hide_index=True)
    else: st.info('暂无音频。')
    st.subheader('数据 / 模型版本')
    with st.form('version'):
        dataset=st.text_input('数据集版本','v1'); model=st.text_input('模型版本','baseline'); note=st.text_input('说明 / 验收关联'); ok=st.form_submit_button('记录版本')
    if ok: db.execute('INSERT INTO versions(project_id,dataset,model,note,created) VALUES(?,?,?,?,?)',(pid,dataset,model,note,db.now())); st.success('已记录')
    table(db.query('SELECT * FROM versions WHERE project_id=? ORDER BY id DESC',(pid,)))

elif page=='音频预处理':
    a=selector(audio_rows(True),'音频',lambda x:f"{x['id']} · {x['filename']}")
    if a:
        st.audio(a['path']); st.write('质量指标',json.loads(a['metrics'])); st.write('检查结果',json.loads(a['issues']))
        st.caption('静音比：1024 点帧 RMS < 0.01 的帧比例；SNR：帧 RMS 的 90 / 10 分位数之比（dB），仅为粗略动态范围代理，非真实信噪比；音乐、非平稳噪声和无静音录音不适用。')
        import librosa
        y,sr=librosa.load(a['path'],sr=None,mono=True); step=max(1,len(y)//10000); st.plotly_chart(px.line(x=np.arange(0,len(y),step)/sr,y=y[::step],labels={'x':'时间（秒）','y':'振幅'},title='波形'),use_container_width=True)
        spec=librosa.amplitude_to_db(np.abs(librosa.stft(y)),ref=np.max); st.plotly_chart(px.imshow(spec,origin='lower',aspect='auto',labels={'x':'帧','y':'频率 bin','color':'dB'},title='频谱图（相对 dB）'),use_container_width=True)
        c1,c2,c3,c4=st.columns(4); threshold=c1.slider('相对静音阈值 dB',10,60,30); minimum=c2.number_input('最短片段（秒）',.05,value=.3); gap=c3.number_input('合并间隔（秒）',0.,value=.3); pad=c4.number_input('前后缓冲（秒）',0.,value=.1)
        st.warning('能量阈值 VAD 仅识别活动区间，并非语义句子或说话人边界；请人工核对。')
        if st.button('运行 VAD 并追加片段'):
            try:
                spans=audio.vad(a['path'],threshold,minimum,gap,pad)
                for start,end in spans: db.execute('INSERT INTO segments(audio_id,start,end) VALUES(?,?,?)',(a['id'],start,end))
                log('Audio Preprocessing Workflow',a['filename'],'能量 VAD、填充及间隔合并',f'{len(spans)} 段','检查边界和说话人'); st.success(f'已追加 {len(spans)} 个片段；重复运行会产生重复记录。')
            except Exception as e: log('Audio Preprocessing Workflow',a['filename'],'VAD','', '检查文件','失败',type(e).__name__); st.error('处理失败，请检查输入文件和参数。')
    table(segments())

elif page=='语音参数分析':
    st.caption('RMS：均方根幅度；强度：20log10(RMS)，dBFS，非校准声压级；F0：YIN 中位数 Hz，未过滤清浊音，仅供候选值。质心及带宽为幅度谱加权均值，Hz；ZCR 为过零率。CoG 为片段平均幅度谱的频率重心；谱峰为最大幅度频率，Hz；摩擦时长采用人工选定擦音区间的时长，秒。仅对明确标记的擦音 / 塞擦音计算后三项。共振峰需元音稳态及可靠工具，本 MVP 不自动估计。')
    st.info('仅本次会话中上传并已切分的音频可进行真实参数提取；模拟元数据没有录音。')
    s=selector([x for x in segments() if x['path']],'片段',lambda x:f"#{x['id']} {x['filename']} {x['start']:.2f}–{x['end']:.2f}s")
    if s:
        kind=st.selectbox('人工指定片段类型',['speech','擦音','塞擦音','元音']); speaker=st.text_input('人工指定 speaker_id',s['speaker'])
        if st.button('保存类型并提取'):
            try:
                f=audio.features(s['path'],s['start'],s['end'],kind); db.execute('UPDATE segments SET kind=?,speaker=?,features=? WHERE id=?',(kind,speaker,json.dumps(f),s['id'])); log('Speech Parameter Extraction Workflow',f"segment {s['id']}",'提取适用声学参数',f,'人工确认清浊音、边界及适用性'); st.json(f)
            except Exception as e: log('Speech Parameter Extraction Workflow',s['id'],'参数提取','','人工排查','失败',type(e).__name__); st.error('处理失败，请检查输入文件和参数。')
    rows=segments(); table(rows)
    if rows: st.download_button('导出参数 CSV',frame(rows).drop(columns=['path'],errors='ignore').to_csv(index=False).encode('utf-8-sig'),'segments.csv','text/csv')
    praat=st.file_uploader('导入 Praat 导出 CSV（供对照，不覆盖平台参数）',type=['csv'])
    if praat:
        try: st.dataframe(pd.read_csv(praat),use_container_width=True)
        except Exception as e: st.error('CSV 读取失败，请检查文件格式。')

elif page=='AI 辅助标注':
    st.warning('当前仅提供 Mock 接口：不会虚构 ASR、对齐或说话人识别结果。请人工输入或接入真实服务。不得仅凭声音推断民族、宗教等敏感身份。')
    s=selector(segments(),'选择片段',lambda x:f"#{x['id']} {x['filename']} {x['start']:.2f}–{x['end']:.2f}s")
    if s:
        existing=db.query('SELECT * FROM annotations WHERE segment_id=?',(s['id'],)); x=existing[0] if existing else {}
        with st.form('annotate'):
            original=st.text_area('原始结果（可为空）',x.get('original','')); ai=st.text_area('AI 建议结果（Mock 默认空；仅填写真实来源）',x.get('ai','')); human=st.text_area('人工修改结果',x.get('human','')); tags=st.text_input('标签（方言、语气、非语言、不清晰等）',x.get('tags','')); annotator=st.text_input('标注员',x.get('annotator','')); seconds=st.number_input('处理时间（秒）',0.,value=float(x.get('seconds',0))); ok=st.form_submit_button('保存并送人工复核')
        if ok:
            db.execute('INSERT INTO annotations(segment_id,original,ai,human,tags,annotator,seconds,status) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(segment_id) DO UPDATE SET original=excluded.original,ai=excluded.ai,human=excluded.human,tags=excluded.tags,annotator=excluded.annotator,seconds=excluded.seconds,status=excluded.status,final=""',(s['id'],original,ai,human,tags,annotator,seconds,'待复核')); log('AI Annotation Workflow',f"segment {s['id']}",'Mock 无自动识别；人工编辑','待复核','人工确认'); st.success('已进入人工复核队列')
    with st.expander('查询已发布 SOP（标注工作流）'):
        task_options=list(kb.TASK_CATEGORIES)
        task=st.selectbox('SOP 任务范围',task_options,key='annotation_kb_task')
        question=st.text_input('标注疑问',key='annotation_kb_question')
        if st.button('查询标注规范',key='annotation_kb_search'):
            try:
                result=kb.workflow_answer(pid,question,task)
                st.info(result['answer'])
                for hit in result['sources']:
                    st.markdown(f"**{hit['title']} · v{hit['version']} · {hit['heading']} · {hit['locator']}**")
                    st.write(hit['text'])
            except Exception as e: st.error('SOP 查询失败，请检查输入。')
    st.subheader('标注记录与处理状态')
    table(annotations())

elif page=='人工复核':
    a=selector(annotations(),'标注',lambda x:f"#{x['id']} {x['filename']} · {x['status']}")
    if a:
        st.write('原始 / AI / 人工',a['original'],a['ai'],a['human']); final=st.text_area('最终确认结果',a['final'] or a['human']); status=st.selectbox('处理结果',['已确认','返工','争议仲裁','待复核']); reviewer=st.text_input('复核人'); note=st.text_input('复核意见')
        if st.button('提交复核'):
            if status=='已确认' and not final.strip(): st.error('最终结果不能为空')
            else:
                db.execute('UPDATE annotations SET final=?,status=? WHERE id=?',(final if status=='已确认' else '',status,a['id'])); db.execute('INSERT INTO inspections(segment_id,level,result,reviewer,note,created) VALUES(?,?,?,?,?,?)',(a['segment_id'],'L3','通过' if status=='已确认' else '不通过',reviewer,note,db.now())); log('Quality Inspection Workflow',a['id'],'L3 人工复核',status,'争议样本仲裁或返工'); st.success('复核记录已保存')

elif page=='数据质量管理':
    st.info('L1 文件检查 → L2 规则检查 → L3 人工复核 → L4 交付验收。各指标仅根据已记录事件计算，缺少依据时显示暂无。')
    anns=annotations(); segs=segments(); ins=db.query('SELECT i.* FROM inspections i JOIN segments s ON s.id=i.segment_id JOIN audio a ON a.id=s.audio_id WHERE a.project_id=? ORDER BY i.id DESC',(pid,)); c=st.columns(4)
    verdict=[x for x in ins if x['result'] in ('通过','不通过')]; c[0].metric('已记录检查通过率',f"{sum(x['result']=='通过' for x in verdict)/len(verdict):.1%}" if verdict else '暂无'); c[1].metric('任务完成率',f"{sum(x['status']=='已确认' for x in anns)/len(segs):.1%}" if segs else '暂无'); c[2].metric('平均处理时间',f"{sum(x['seconds'] for x in anns)/len(anns):.1f} 秒" if anns else '暂无'); c[3].metric('当前返工率',f"{sum(x['status']=='返工' for x in anns)/len(anns):.1%}" if anns else '暂无')
    st.caption('标注准确率、一致性和一次通过率需要独立金标准、双人标注或完整轮次记录；本 MVP 不凭现有记录推算。抽检不合格率需限定抽检批次，查看下方抽样与检查记录。')
    mode=st.selectbox('抽样方式',['随机','分层','按批次','按标注员']); n=st.number_input('抽样数',1,value=5); seed=st.number_input('随机种子',0,value=42)
    if st.button('生成抽样清单'): table(core.sample_ids(anns,n,mode,seed))
    s=selector(segs,'检查片段',lambda x:f"#{x['id']} {x['filename']}")
    if s:
        level=st.selectbox('质检级别',['L1','L2','L3','L4']); result=st.selectbox('结论',['通过','不通过','待仲裁']); reviewer=st.text_input('检查人'); note=st.text_input('问题 / 仲裁 / 返工说明')
        if st.button('记录检查'):
            db.execute('INSERT INTO inspections(segment_id,level,result,reviewer,note,created) VALUES(?,?,?,?,?,?)',(s['id'],level,result,reviewer,note,db.now())); log('Quality Inspection Workflow',s['id'],level,result,'不通过需返工，争议需仲裁'); st.success('已记录')
    table(ins)

elif page=='标注 SOP 管理':
    templates={'ASR 口语转写':'字段：文本、起止秒、说话人。\n规则：保留语气词；不清晰标 [不清晰]；边界覆盖实际发声。\n正例：嗯，我知道。\n反例：删除全部语气词。\n疑难：重叠说话提交仲裁。','TTS 语音质量评测':'字段：样本 ID、评分人、自然度、发音、韵律、参考音频。\n规则：独立盲评，1–5 分；音色相似度必须有适当参考。\n正例：记录评分条件。\n反例：无参考音频评相似度。\n疑难：发音差异提交语言专家。','实验语音学 CV 层级标注':'字段：词、音节、辅音 C、元音 V、起止秒。\n规则：结合波形和频谱确定边界；记录音系与声学判据。\n正例：记录擦音噪声起止。\n反例：仅按固定时长分段。\n疑难：塞擦音释放及摩擦边界需复核。'}
    t=st.selectbox('模板',list(templates)); title=st.text_input('规范名称',t); version=st.text_input('版本','1.0'); content=st.text_area('规范草稿（标签体系、字段、边界、正反例、疑难）',templates[t]+f"\n项目需求：{selected['annotation_type']}；语言：{selected['language']}。",height=260); status=st.selectbox('状态',['草稿','人工确认'])
    if st.button('保存新版本'): db.execute('INSERT INTO sops(project_id,title,version,content,status) VALUES(?,?,?,?,?)',(pid,title,version,content,status)); st.success('已保存版本')
    table(db.query('SELECT * FROM sops WHERE project_id=? ORDER BY id DESC',(pid,)))

elif page=='SOP 知识库':
    from voicedataops.kb_ui import render
    render(pid, selected)

elif page=='模型评测':
    kind=st.radio('评测类型',['ASR','TTS'],horizontal=True); model=st.text_input('模型版本','baseline'); dataset=st.text_input('数据集版本','v1'); scene=st.text_input('场景','日常会话')
    if kind=='ASR':
        ref=st.text_area('参考文本'); hyp=st.text_area('模型输出文本'); st.caption('CER 忽略空白；WER 按空格分词，中文请先按一致的分词规则输入。空参考的错误率不定义。')
        if st.button('计算并保存评测'):
            m=core.asr_metrics(ref,hyp); db.execute('INSERT INTO evaluations(project_id,model,dataset,kind,reference,hypothesis,metrics,scene) VALUES(?,?,?,?,?,?,?,?)',(pid,model,dataset,kind,ref,hyp,json.dumps(m,ensure_ascii=False),scene)); log('Model Evaluation Workflow',f'{model} / {dataset}','编辑距离：替换、删除、插入',m,'检查参考文本及分词'); st.json(m)
    else:
        st.caption('人工评分 1–5；MOS 需汇总独立听评者及样本，本表单记录一次听评，不自动冒充总体 MOS。')
        c=st.columns(4); scores={k:c[i].slider(k,1,5,3) for i,k in enumerate(['自然度','发音准确性','韵律','总体听感'])}; has_ref=st.checkbox('有适当参考音频并已试听'); similarity=st.slider('音色相似度',1,5,3) if has_ref else None; evaluator=st.text_input('听评人')
        if st.button('保存人工听评'):
            scores.update({'音色相似度':similarity,'听评人':evaluator}); db.execute('INSERT INTO evaluations(project_id,model,dataset,kind,reference,hypothesis,metrics,scene) VALUES(?,?,?,?,?,?,?,?)',(pid,model,dataset,kind,'有参考' if has_ref else '无参考','',json.dumps(scores,ensure_ascii=False),scene)); log('Model Evaluation Workflow',f'{model} / {dataset}','人工听评',scores,'独立评分并核验参考'); st.success('已保存单次听评')
    rows=db.query('SELECT * FROM evaluations WHERE project_id=? ORDER BY id DESC',(pid,))
    st.subheader('模型版本对比')
    comparison=[]
    for row in rows:
        if row['kind']!='ASR': continue
        try:
            m=json.loads(row['metrics']); comparison.append({'模型版本':row['model'],'数据集版本':row['dataset'],'场景':row['scene'],'来源':'模拟示例' if row['demo'] else '本次计算','CER':m['CER']['rate'],'WER':m['WER']['rate']})
        except (KeyError,TypeError,ValueError): continue
    if comparison:
        st.caption('每行对应一条评测记录，模拟结果与用户计算分别标记；不同文本集的错误率不可直接视为公平模型比较。')
        st.dataframe(frame(comparison),use_container_width=True,hide_index=True)
    else: st.info('尚无 ASR 评测记录。')
    table(rows)
    if rows: st.download_button('导出评测记录 CSV',frame(rows).to_csv(index=False).encode('utf-8-sig'),'evaluations.csv')

elif page=='Bad Case 分析':
    evs=db.query('SELECT * FROM evaluations WHERE project_id=? ORDER BY id DESC',(pid,)); ev=selector(evs,'关联评测',lambda x:f"#{x['id']} {x['model']} / {x['dataset']} / {x['scene']}")
    if ev:
        category=st.selectbox('错误类型',['方言识别错误','同音词错误','噪声干扰','语速问题','时间轴对齐错误','发音错误','韵律问题','音色偏离','其他']); root=st.text_input('根因分析'); gap=st.text_input('数据缺口'); plan=st.text_area('补充采集 / 标注计划'); regression=st.checkbox('纳入回归测试集'); status=st.selectbox('回流状态',['待采集','采集中','标注中','质量验收','已入数据集','已重新评测'])
        if st.button('保存回流记录'):
            db.execute('INSERT INTO badcases(project_id,evaluation_id,category,root_cause,gap,plan,regression,status) VALUES(?,?,?,?,?,?,?,?)',(pid,ev['id'],category,root,gap,plan,regression,status)); log('Bad Case Feedback Workflow',ev['id'],'分类、根因和数据缺口',plan,'确认采集方案和回归集'); st.success('已保存')
    cases=db.query('SELECT * FROM badcases WHERE project_id=? ORDER BY id DESC',(pid,)); table(cases)
    if cases:
        st.plotly_chart(px.histogram(frame(cases),x='category',title='错误类别分布'),use_container_width=True)
        case=selector(cases,'更新回流状态',lambda x:f"#{x['id']} {x['category']} · {x['status']}"); state=st.selectbox('新状态',['待采集','采集中','标注中','质量验收','已入数据集','已重新评测'])
        if st.button('更新状态'): db.execute('UPDATE badcases SET status=? WHERE id=?',(state,case['id'])); st.success('已更新；请在数据集管理记录对应数据和模型版本。')

elif page=='数据交付报告':
    a=audio_rows(); an=annotations(); cases=db.query('SELECT * FROM badcases WHERE project_id=?',(pid,)); ev=db.query('SELECT * FROM evaluations WHERE project_id=?',(pid,)); ins=db.query('SELECT i.* FROM inspections i JOIN segments s ON s.id=i.segment_id JOIN audio a ON a.id=s.audio_id WHERE a.project_id=?',(pid,)); versions=db.query('SELECT * FROM versions WHERE project_id=?',(pid,))
    report=f"""# VoiceDataOps 交付报告（{'模拟项目' if selected['demo'] else '用户项目'}）

生成时间：{db.now()}  
项目：{selected['name']}  
本报告使用演示数据生成，仅用于产品功能展示，不代表真实业务交付结果。
说明：用户会话数据如有混入，将与模拟数据一起汇总；请先核对明细。

## 数据清单
音频记录：{len(a)}；其中模拟元数据：{sum(x['demo'] for x in a)}；实际上传文件：{sum(bool(x['path']) for x in a)}；记录时长：{sum(x['duration'] or 0 for x in a)/3600:.2f} 小时。

## 标注与质检
标注记录：{len(an)}；已确认：{sum(x['status']=='已确认' for x in an)}；检查事件：{len(ins)}。未经人工确认的内容不应视为验收完成。

## 评测和回流
评测记录：{len(ev)}；Bad Case：{len(cases)}。详细记录见平台 CSV。

## 版本记录
{chr(10).join('- '+x['dataset']+' / '+x['model']+'：'+(x['note'] or '') for x in versions) or '暂无版本记录'}
"""
    st.markdown(report)
    # Streamlit callbacks run before the script rebinds the session database context.
    # Record report preparation during the normal script run, never in a callback.
    report_log_key=f'report_prepared_{pid}'
    if not st.session_state.get(report_log_key):
        log('Delivery Report Workflow','项目记录','汇总数据、标注、评测及版本','Markdown 报告已生成','人工检查交付内容')
        st.session_state[report_log_key]=True
    st.download_button('下载 Markdown 报告',report.encode('utf-8'),'delivery_report.md','text/markdown')
    for label,rows in [('音频清单',a),('标注清单',an),('质检记录',ins),('评测记录',ev),('Bad Case',cases)]:
        if rows: st.download_button('下载'+label+' CSV',frame(rows).drop(columns=['path','sha256'],errors='ignore').to_csv(index=False).encode('utf-8-sig'),label+'.csv','text/csv')

elif page=='Workflow 运行记录':
    st.caption('每条记录保存输入、处理、输出、状态、失败原因和人工审核点。')
    table(db.query('SELECT * FROM workflows WHERE project_id=? ORDER BY id DESC',(pid,)))
