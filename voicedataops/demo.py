"""Explicitly synthetic business records; never a real model result or recording."""
import json
from . import db
from .core import asr_metrics

def seed_demo_records(pid):
    with db.connect() as c:
        rows=c.execute('SELECT id FROM audio WHERE project_id=? AND demo=1 ORDER BY id LIMIT 15',(pid,)).fetchall()
        for i,row in enumerate(rows):
            sid=c.execute('INSERT INTO segments(audio_id,start,end,speaker,kind) VALUES(?,?,?,?,?)',(row['id'],0,3,'虚拟说话人','演示片段（无音频）')).lastrowid
            status=['已确认','待复核','返工'][i%3]; text='【模拟标注示例】今天去哪里。'
            c.execute('INSERT INTO annotations(segment_id,original,ai,human,final,tags,status,annotator,seconds) VALUES(?,?,?,?,?,?,?,?,?)',(sid,'【虚构文本示例】今天去那里。','',text,text if status=='已确认' else '', ['同音词','遗漏','时间边界'][i%3],status,f'虚拟标注员 {i%5+1}',30+i))
            c.execute('INSERT INTO inspections(segment_id,level,result,reviewer,note,created) VALUES(?,?,?,?,?,?)',(sid,'L3','不通过' if i%3==2 else '通过','虚拟质检员','模拟质量等级：'+['A','B','待返工'][i%3],db.now()))
        # Explicitly invented text pairs; edit metrics are calculated, not model inference.
        for ref,hyp,category in [('今天 去 哪里','今天 去 那里','同音词错误'),('这是 示例 句子','这是 例子','方言识别错误'),('天气 很 好','天气 好','噪声干扰')]:
            eid=c.execute('INSERT INTO evaluations(project_id,model,dataset,kind,reference,hypothesis,metrics,scene,demo) VALUES(?,?,?,?,?,?,?,?,1)',(pid,'【模拟】人工构造输出','Demo v1','ASR',ref,hyp,json.dumps(asr_metrics(ref,hyp),ensure_ascii=False),'模拟场景')).lastrowid
            c.execute('INSERT INTO badcases(project_id,evaluation_id,category,root_cause,gap,plan,regression,status) VALUES(?,?,?,?,?,?,?,?)',(pid,eid,category,'模拟根因，需人工验证','模拟数据覆盖缺口','模拟采集与复核计划',1,'待采集'))
        c.execute('INSERT INTO versions(project_id,dataset,model,note,created) VALUES(?,?,?,?,?)',(pid,'Demo v1','虚构示例版本','模拟版本；无真实模型推理',db.now()))
        results={'costs':{'采集':1000,'预处理':200,'标注':800,'质检':80,'项目管理':150,'云服务':50},'total':2280,'quote':2850,'person_hours':40,'days':5}
        c.execute('INSERT INTO estimates(project_id,inputs,results,created) VALUES(?,?,?,?)',(pid,json.dumps({'note':'模拟参数'}),json.dumps(results,ensure_ascii=False),db.now()))
        for name in ['Commercial Estimation Workflow','Audio Preprocessing Workflow','AI Annotation Workflow','Quality Inspection Workflow','Model Evaluation Workflow','Bad Case Feedback Workflow']:
            c.execute('INSERT INTO workflows(project_id,name,status,input,processing,output,error,review,created) VALUES(?,?,?,?,?,?,?,?,?)',(pid,name,'模拟待处理','虚构演示输入','示例工作流节点','无真实处理结果','','人工审核',db.now()))
