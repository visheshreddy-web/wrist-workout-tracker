from features import *
from scipy.signal import find_peaks
def peaks(x,period):
 # principal wrist rotation or translation with the clearest repeat at the estimated period
 lag=round(period*20)
 options=[]
 for a in (x[:,:3],x[:,3:]):
  a=gaussian_filter1d(a,2,axis=0)
  a-=a.mean(0)
  y=a@np.linalg.eigh(a.T@a)[1][:,-1]
  amp=np.percentile(abs(y),85)
  if amp<1e-6:continue
  for sign in [-1,1]:
   idx,props=find_peaks(sign*y,prominence=.58*amp,distance=max(1,round(lag*.63)))
   if len(idx)<2:continue
   reg=np.median(abs(np.diff(idx)/lag-1))
   corr=2*(y[lag:]@y[:-lag])/(sum(y[lag:]**2)+sum(y[:-lag]**2)+1e-8)
   options.append((corr-reg,idx))
 return max(options,key=lambda o:o[0])[1] if options else np.array([],int)
if __name__=='__main__':
 import pickle,pandas as pd
 rows=[]
 for n,s,r,x in pickle.load(open(base/'cache/reco.pkl','rb')):
  if not 4<=r<=40 or len(x)<240 or 'spans both' in n:continue
  _,q,l=features([x[j:j+200] for j in range(0,len(x)-199,40)])
  if (q>.3).sum()<2:continue
  period=np.median(l[q>.3])/20
  if period<1.6:continue
  rows.append((n,s,r,round(len(x)/20/period),len(peaks(x,period))))
 d=pd.DataFrame(rows,columns=['exercise','subject','actual','duration_est','peak_est'])
 d.to_csv(base/'rep-benchmark.csv',index=False)
 for k in ['duration_est','peak_est']:
  err=abs(d.actual-d[k]);print(k,len(d),err.mean(),(err<=1).mean(),err.median())
