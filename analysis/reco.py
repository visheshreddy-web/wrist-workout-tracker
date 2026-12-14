from pathlib import Path
import scipy.io as io,numpy as np,zlib,struct
from io import BytesIO
base=Path(__file__).parent
def cells():
 p=next((base/'reference').glob('*single*.mat'))
 names=io.loadmat(p,variable_names=['exerciseConstants'],simplify_cells=True)['exerciseConstants']['activities']
 with p.open('rb') as f:
  head=f.read(128)
  f.read(8)
  buf=bytearray()
  z=zlib.decompressobj()
  def take(n):
   while len(buf)<n:
    b=f.read(1048576)
    if not b:raise EOFError
    buf.extend(z.decompress(b))
   v=buf[:n];del buf[:n];return v
  pre=take(64);pre[32:40]=struct.pack('<II',1,1)
  for name in names:
   for sub in range(94):
    tag=take(8);typ,n=struct.unpack('<II',tag);assert typ==14
    data=take(n)
    if n<=48:continue
    pre[4:8]=struct.pack('<I',64+n)
    val=io.loadmat(BytesIO(head+pre+tag+data),squeeze_me=True,struct_as_record=False)['subject_data']
    for r in np.atleast_1d(val):yield name,sub,r


if __name__=='__main__':
 from scipy.signal import resample_poly
 import pickle
 records=[]
 for name,sub,r in cells():
  if name.startswith(('<','Non','Tap','Device','Note','Invalid','Unlisted','Arm Band','Rest')):continue
  a=r.data.accelDataMatrix;g=r.data.gyroDataMatrix
  if a.ndim!=2 or g.ndim!=2 or len(a)!=len(g) or not 400<=len(a)<=6000:continue
  x=np.c_[a[:,1:4],np.deg2rad(g[:,1:4])]
  if not np.isfinite(x).all():continue
  reps=str(r.activityReps)
  records.append((name,sub,int(reps) if reps.isdigit() else 0,resample_poly(x,2,5,padtype='line').astype('f')))
 print(len(records))
 (base/'cache').mkdir(exist_ok=True)
 pickle.dump(records,open(base/'cache/reco.pkl','wb'))
