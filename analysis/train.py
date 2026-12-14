from features import *
import pickle,pandas as pd,zipfile,joblib
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.model_selection import GroupShuffleSplit
from sklearn.metrics import balanced_accuracy_score
from scipy.signal import resample_poly
X=[];Y=[];G=[]
def add(x,label,s):
 if len(x)<200:return
 for i in np.unique(np.linspace(0,len(x)-200,min(6,len(x)//100),dtype=int)):
  X.append(x[i:i+200]);Y.append(label);G.append(s)
for n,s,r,x in pickle.load(open(base/'cache/reco.pkl','rb')):
 label=n.split(' (')[0]
 if 'Curl' in n:label='Curl'
 if label.startswith('Pushup'):label='Pushup'
 if label.startswith('Sit-up'):label='Sit-up'
 if r>0 and 'spans both' not in n and len(x)/20/r>=.7:add(x,label,s)
with zipfile.ZipFile(base/'reference/PAMAP2-wrist-HR.zip') as z:
 for name in z.namelist():
  if 'Protocol' not in name:continue
  d=pd.read_csv(z.open(name))
  for _,b in d.groupby(d.activity_id.diff().ne(0).cumsum()):
   if b.activity_id.iloc[0]!=4 or len(b)<1100:continue
   a=b.iloc[:,3:].interpolate(limit_direction='both').to_numpy()
   if np.isfinite(a).all():add(resample_poly(a/np.array([9.80665]*3+[1]*3),1,5,axis=0),'Walking',100+int(name[-7:-4]))
def fit(key):
 f,_,_=batch(X); y=np.array(Y);groups=np.array(G)
 keep=pd.Series(y).map(pd.Series(y).value_counts()).values>=30
 f,y,groups=f[keep],y[keep],groups[keep]
 tr,te=next(GroupShuffleSplit(n_splits=1,test_size=.25,random_state=18).split(f,y,groups))
 m=ExtraTreesClassifier(n_estimators=150,min_samples_leaf=3,n_jobs=3,random_state=13,class_weight='balanced')
 m.fit(f[tr],y[tr]);p=m.predict(f[te])
 print(key,len(y),len(set(y)),len(set(groups[te])),len(te),(p==y[te]).mean(),balanced_accuracy_score(y[te],p),flush=True)
 m.fit(f,y);joblib.dump(m,base/(key+'.joblib'),compress=3)
fit('exercise')
X.clear();Y.clear();G.clear()
d=pd.read_csv(base/'reference/RecGym-wrist.zip')
for _,b in d.groupby(d[['Subject','Session','Workout']].ne(d[['Subject','Session','Workout']].shift()).any(axis=1).cumsum()):
 if len(b)<200:continue
 x=(b.iloc[:,3:9].to_numpy()-.5)*[16,16,16,35,35,35]
 add(x,b.Workout.iloc[0],b.Subject.iloc[0])
fit('gym')

