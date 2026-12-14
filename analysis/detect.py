from features import *
import joblib,pandas as pd,sys,os
from scipy.signal import resample_poly
from scipy.ndimage import binary_closing,label
def clock(ms):
 return pd.to_datetime(ms,unit='ms',utc=True).tz_convert(os.environ.get('WORKOUT_TZ','UTC')).strftime('%H:%M:%S')
def windows(d):
 t=d.aligned_unix_ms.to_numpy()
 sig=d.iloc[:,1:7].to_numpy()
 data=[];times=[];blocks=[]
 for k,idx in enumerate(np.split(np.arange(len(t)),np.flatnonzero(np.diff(t)>50)+1)):
  if len(idx)<1000:continue
  x=resample_poly(sig[idx],1,5,axis=0,padtype='line')
  for j in range(0,len(x)-199,20):
   data.append(x[j:j+200]);blocks.append(k);times.append(t[idx[5*j+500]])
 return np.array(times),np.array(blocks),np.array(data)
def run(d,out):
 t,b,x=windows(d)
 f,q,lag=batch(x)
 m=joblib.load(base/'exercise.joblib');g=joblib.load(base/'gym.joblib')
 p=m.predict_proba(f);gp=g.predict_proba(f)
 walk=np.maximum(p[:,list(m.classes_).index('Walking')],gp[:,list(g.classes_).index('Walking')])
 h=d.drop_duplicates('nearest_hr_unix_ms')
 def hr(a):return np.interp(a,h.nearest_hr_unix_ms,h.nearest_hr_bpm)
 rise=hr(t+16000)-hr(t-9000)
 for fusion in [False,True]:
  results=[]
  for k in np.unique(b):
   ii=np.where(b==k)[0]
   quality=q[ii]-.45*walk[ii]+(np.clip(rise[ii]/100,-.12,.13) if fusion else 0)
   mask=(quality>.43)&(f[ii,0]>.032)&(f[ii,5]>.09)&(q[ii]>.30)
   on=binary_closing(np.pad(mask,3),np.ones(5))[3:-3]
   labels,n=label(on)
   for j in range(1,n+1):
    a=ii[labels==j]
    if len(a)<6 or mask[labels==j].sum()<4:continue
    u=a[0];v=a[-1]
    start=t[u]-3000;end=t[v]+3000
    probs=np.average(p[a],axis=0,weights=q[a]+.01)
    best=probs.argsort()[::-1][:2]
    period=np.median(lag[a][q[a]>.30])/20
    results.append(dict(start_ms=start,end_ms=end,start=clock(start),end=clock(end),seconds=round((end-start)/1000),cycles=round((end-start)/1000/period),period_s=period,rhythm=round(q[a].mean(),2),closest=m.classes_[best[0]],vote=round(probs.max(),3),second=m.classes_[best[1]],gym_match=g.classes_[gp[a].mean(0).argmax()],hr_change=round(hr(end+12000)-hr(start))))
  frame=pd.DataFrame(results,columns='start_ms end_ms start end seconds cycles period_s rhythm closest vote second gym_match hr_change'.split())
  frame['selected']=(frame.seconds>=15)&(frame.period_s>=1.6)&(frame.closest!='Walking')
  if fusion:frame['selected'] &= (frame.hr_change>=8)|(frame.rhythm>=.65)
  frame['suggestion']=np.where((frame.gym_match=='ArmCurl')&((frame.closest=='Curl')|(frame.second=='Curl')),'Curl',np.where(frame.vote>=.40,frame.closest,'Unknown'))
  frame.to_csv(out/('fusion.csv' if fusion else 'motion.csv'),index=False)
  print('fusion',fusion,len(frame))
 if out.name=='work':np.savez(out/'windows.npz',t=t,b=b,q=q,lag=lag,f=f,walk=walk,rise=rise)
if __name__=='__main__':
 dest=Path(sys.argv[2]);dest.mkdir(exist_ok=True)
 run(pd.read_csv(sys.argv[1]),dest)

