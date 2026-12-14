"""Offline detection on an aligned WHOOP file using previously trained models."""
from detect import *
from cycles import peaks

def signature(x):
 return np.r_[x.mean(0),x.std(0),np.percentile(x,[10,90],axis=0).flatten(),np.corrcoef(x.T)[np.triu_indices(6,1)]]

if __name__=='__main__':
 d=pd.read_csv(sys.argv[1]);dest=Path(sys.argv[2])
 dest.mkdir(parents=True,exist_ok=False)
 run(d,dest)
 model=joblib.load(base/'personal.joblib')
 t=d.aligned_unix_ms.to_numpy()
 result=[]
 for a in pd.read_csv(dest/'fusion.csv').itertuples():
  if not a.selected:continue
  idx=np.flatnonzero((t>=a.start_ms)&(t<a.end_ms))
  assert np.diff(t[idx]).max()<50
  x=resample_poly(d.iloc[idx,1:7].to_numpy(),1,5,axis=0,padtype='line')
  pk=peaks(x,a.period_s)
  p=model.predict_proba([signature(x)])[0]
  result.append([a.start,a.end,len(pk),a.cycles,a.suggestion,model.classes_[p.argmax()],round(max(p),3),' '.join(f'{j/20:.2f}' for j in pk)])
 pd.DataFrame(result,columns='start end peak_count duration_count public_guess nearest_personal_class tree_vote peaks_s'.split()).to_csv(dest/'estimates.csv',index=False)
