import math, re

def estimate(hours, count, complexity, qc, rates, productivity, work_hours, margin):
    if min(hours,count,complexity,qc,productivity,work_hours) < 0 or productivity == 0 or work_hours == 0 or not 0 <= qc <= 1 or not 0 <= margin < 1: raise ValueError('参数超出范围')
    costs={'采集':hours*rates['collection'], '预处理':hours*rates['processing']+count*rates['per_file'], '标注':hours*rates['annotation']*complexity, '质检':hours*qc*rates['inspection'], '项目管理':hours*rates['management'], '云服务':hours*rates['cloud']}
    total=sum(costs.values()); return {'costs':costs,'total':total,'quote':total/(1-margin),'person_hours':hours*complexity/productivity,'days':math.ceil(hours*complexity/productivity/work_hours)}

def edit_counts(ref,hyp):
    # Dynamic programming includes deterministic S/D/I backtrace.
    n,m=len(ref),len(hyp); dp=[[(0,0,0,0) for _ in range(m+1)] for _ in range(n+1)]
    for i in range(1,n+1): dp[i][0]=(i,0,i,0)
    for j in range(1,m+1): dp[0][j]=(j,0,0,j)
    for i in range(1,n+1):
        for j in range(1,m+1):
            if ref[i-1]==hyp[j-1]: dp[i][j]=dp[i-1][j-1]
            else:
                a=dp[i-1][j-1]; b=dp[i-1][j]; c=dp[i][j-1]
                dp[i][j]=min((a[0]+1,a[1]+1,a[2],a[3]),(b[0]+1,b[1],b[2]+1,b[3]),(c[0]+1,c[1],c[2],c[3]+1), key=lambda x:x[0])
    return dp[n][m]
def asr_metrics(reference,hypothesis):
    chars=lambda s:list(re.sub(r'\s+','',s))
    words=lambda s:s.split()
    result={}
    for label,fn in [('CER',chars),('WER',words)]:
        r,h=fn(reference),fn(hypothesis); d,s,delete,insert=edit_counts(r,h)
        result[label]={'rate': d/len(r) if r else None,'S':s,'D':delete,'I':insert,'reference_length':len(r)}
    return result

def sample_ids(rows, n, mode, seed=42):
    import random
    rng=random.Random(seed); rows=list(rows); n=min(max(0,n),len(rows))
    if mode=='随机': return rng.sample(rows,n)
    # Round robin among strata gives a transparent, reproducible allocation.
    key={'按批次':'audio_id','按标注员':'annotator','分层':'status'}[mode]; groups={}
    for row in rows: groups.setdefault(str(row.get(key) or '未指定'),[]).append(row)
    for group in groups.values(): rng.shuffle(group)
    result=[]
    while len(result)<n:
        for group in groups.values():
            if group and len(result)<n: result.append(group.pop())
    return result
