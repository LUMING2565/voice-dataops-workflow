from pathlib import Path
import hashlib, json
import numpy as np

def analyze(path, expected_sr=16000):
    import soundfile as sf
    import librosa
    info=sf.info(str(path)); y,sr=sf.read(str(path),always_2d=True,dtype='float32')
    if len(y)==0: raise ValueError('空音频')
    mono=y.mean(axis=1); peak=float(np.max(np.abs(y))); rms=float(np.sqrt(np.mean(mono**2))); clip=float(np.mean(np.abs(y)>=0.999)); frame=librosa.feature.rms(y=mono,frame_length=1024,hop_length=256)[0]; silent=float(np.mean(frame<0.01)); signal=float(np.percentile(frame,90)); noise=float(np.percentile(frame,10)); snr=float(20*np.log10(max(signal,1e-9)/max(noise,1e-9)))
    issues=[]
    if len(y)/sr<0.3 or len(y)/sr>600: issues.append('时长异常（<0.3 秒或 >600 秒）')
    if sr!=expected_sr: issues.append('采样率不符合要求')
    if peak>=.999: issues.append('疑似削波')
    if rms<.005 or rms>.5: issues.append('音量异常')
    return {'duration':len(y)/sr,'sr':sr,'channels':info.channels,'subtype':info.subtype,'size':Path(path).stat().st_size,'metrics':{'peak':peak,'rms':rms,'clipping_ratio':clip,'silence_ratio':silent,'snr_estimate_db':snr},'issues':issues}
def digest(data): return hashlib.sha256(data).hexdigest()
def vad(path, top_db=30, min_len=.3, min_silence=.3, padding=.1):
    import librosa
    y,sr=librosa.load(str(path),sr=None,mono=True)
    if not len(y): return []
    intervals=librosa.effects.split(y,top_db=top_db,frame_length=1024,hop_length=256)
    merged=[]
    for a,b in intervals:
        a=max(0,a/sr-padding); b=min(len(y)/sr,b/sr+padding)
        if merged and a-merged[-1][1] <= min_silence: merged[-1][1]=max(merged[-1][1],b)
        else: merged.append([a,b])
    return [(round(a,3),round(b,3)) for a,b in merged if b-a>=min_len]
def features(path,start,end,kind):
    import librosa
    y,sr=librosa.load(str(path),sr=None,mono=True,offset=float(start),duration=float(end-start))
    if len(y)<2048: raise ValueError('片段过短，无法稳定提取参数')
    rms=float(np.sqrt(np.mean(y*y))); spec=np.abs(librosa.stft(y)); freqs=librosa.fft_frequencies(sr=sr); mean=spec.mean(axis=1); centroid=float(librosa.feature.spectral_centroid(S=spec,sr=sr).mean()); f0=librosa.yin(y, fmin=65, fmax=min(500,sr/2-1),sr=sr)
    out={'duration_s':len(y)/sr,'rms':rms,'intensity_dbfs':20*np.log10(max(rms,1e-9)),'f0_hz_median_yin_unvoiced_unfiltered':float(np.median(f0)),'spectral_centroid_hz':centroid,'bandwidth_hz':float(librosa.feature.spectral_bandwidth(S=spec,sr=sr).mean()),'zcr':float(librosa.feature.zero_crossing_rate(y).mean())}
    if kind in ('擦音','塞擦音'):
        out.update({'cog_hz':float(np.sum(freqs*mean)/max(np.sum(mean),1e-12)),'spectral_peak_hz':float(freqs[np.argmax(mean)]),'frication_duration_s':len(y)/sr})
    return out

MAX_UPLOAD_BYTES=20*1024*1024
MAX_DURATION_SECONDS=120
MAX_SAMPLE_RATE=48000
MAX_CHANNELS=2
MAX_SESSION_FILES=20
MAX_SESSION_BYTES=100*1024*1024

def safe_filename(name):
    import re
    # Remove separators from both Windows and POSIX paths, then sanitize display name.
    name=str(name).replace('\\','/').split('/')[-1]
    name=re.sub(r'[^\w.\-\u4e00-\u9fff]', '_',name,flags=re.UNICODE).strip('. ')
    return (name[:100] or 'audio')

def save_uploaded_audio(project_id, upload, expected_sr=16000):
    """Validate metadata before decoding; persist only under the current session's temp dir."""
    from . import db
    import soundfile as sf
    import json
    from uuid import uuid4
    name=safe_filename(upload.name); ext=Path(name).suffix.lower()
    if ext not in ('.wav','.flac','.mp3','.ogg'): raise ValueError('不支持的文件格式')
    data=upload.getvalue()
    if not data or len(data)>MAX_UPLOAD_BYTES: raise ValueError('文件为空或超过 20 MB')
    totals=db.query('SELECT COUNT(*) AS n, COALESCE(SUM(size),0) AS total FROM audio WHERE path != ?',('',))[0]
    if totals['n']>=MAX_SESSION_FILES or totals['total']+len(data)>MAX_SESSION_BYTES:
        raise ValueError('当前会话最多 20 个文件且总计不超过 100 MB')
    sha=digest(data)
    if db.query('SELECT id FROM audio WHERE project_id=? AND sha256=?',(project_id,sha)): raise ValueError('该项目中已存在相同文件')
    target=db.upload_dir() / (uuid4().hex+ext)
    try:
        # Exclusive creation plus a random name prevents overwrites and traversal.
        with target.open('xb') as stream: stream.write(data)
        try: info=sf.info(str(target))
        except Exception as exc: raise ValueError('文件无法解码或已损坏') from exc
        allowed={'.wav':{'WAV','WAVEX','RF64'},'.flac':{'FLAC'},'.mp3':{'MPEG-1/2 Audio','MPEG'},'.ogg':{'OGG'}}
        if info.format not in allowed[ext]: raise ValueError('文件内容与扩展名不匹配')
        if info.frames<=0 or info.samplerate<=0 or info.channels<=0: raise ValueError('音频为空或格式无效')
        if info.duration>MAX_DURATION_SECONDS or info.samplerate>MAX_SAMPLE_RATE or info.channels>MAX_CHANNELS:
            raise ValueError('音频超过 120 秒、48 kHz 或双声道的限制')
        result=analyze(target,expected_sr)
        return db.execute('INSERT INTO audio(project_id,filename,path,sha256,duration,sr,channels,subtype,size,metrics,issues,demo,batch) VALUES(?,?,?,?,?,?,?,?,?,?,?,0,?)',(project_id,name,str(target),sha,result['duration'],result['sr'],result['channels'],result['subtype'],result['size'],json.dumps(result['metrics']),json.dumps(result['issues'],ensure_ascii=False),'用户测试（临时）'))
    except Exception:
        target.unlink(missing_ok=True)
        raise
