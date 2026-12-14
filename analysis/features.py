import numpy as np
from scipy.ndimage import gaussian_filter1d
from pathlib import Path
base=Path(__file__).parent
def features(x):
 x=np.asarray(x,float)
 a=x[:,:,:3];g=x[:,:,3:]
 mag=np.linalg.norm(a,axis=2,keepdims=True)
 blocks=[a,g,mag,np.linalg.norm(g,axis=2,keepdims=True)]
 feat=[];cors=[]
 for b in blocks:
  y=b-b.mean(1,keepdims=True)
  rms=np.sqrt((y*y).sum(2).mean(1))+1e-8
  e=np.linalg.eigvalsh(y.transpose(0,2,1)@y/200)
  feat.extend([rms,b.mean(1).__pow__(2).sum(1)**.5,np.max(np.linalg.norm(y,axis=2),1)/rms])
  if b.shape[2]==3:feat.extend([e[:,i]/rms**2 for i in (1,2)])
  sp=(abs(np.fft.rfft(y,axis=1))**2).sum(2)
  sp/=sp.sum(1,keepdims=True)+1e-10
  feat.extend([sp.max(1),sp.argmax(1),*(sp[:,l:r].sum(1) for l,r in [(1,3),(3,6),(6,9),(9,14),(14,25),(25,45),(45,101)])])
  if len(cors)<3:
   z=gaussian_filter1d(y,1.4,axis=1)
   ac=np.fft.irfft((abs(np.fft.rfft(z,400,axis=1))**2).sum(2),axis=1)[:,:101]
   sq=np.c_[np.zeros(len(x)),np.cumsum((z*z).sum(2),axis=1)]
   cors.append(2*ac/(sq[:,200:99:-1]+sq[:,[-1]]-sq[:,:101]+1e-9))
 ac=.33*cors[0]+.42*cors[1]+.25*cors[2]
 peaks=(ac[:,1:-1]>ac[:,:-2])&(ac[:,1:-1]>=ac[:,2:])
 val=np.where(peaks[:,14:90],ac[:,15:91],-1)
 lag=np.argmax(val-np.arange(76)*.0018,axis=1)+15
 score=np.maximum(0,ac[np.arange(len(x)),lag])
 score[val.max(1)<0]=0
 feat.extend([score,lag,*[ac[:,k] for k in range(5,86,5)]])
 return np.stack(feat,axis=1),score,lag
def batch(x):
 return [np.concatenate(a) for a in zip(*(features(x[i:i+400]) for i in range(0,len(x),400)))]
