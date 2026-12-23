from a0v23 import *
for fmt in ('csr_matrix','csc_matrix'):
 f=D/('toy_'+fmt);f.mkdir();p=f/'test.h5ad';meta=f/'metadata.json';meta.write_text('{}')
 with h5py.File(p,'x')as h:
  g=h.create_group('X');g.attrs['shape']=np.array([16,16]);g.attrs['encoding-type']=fmt
  g.create_dataset('data',data=np.array([1,0,3,4,2]*16,dtype='i4'))
  g.create_dataset('indptr',data=np.arange(17,dtype='i8')*5)
  g.create_dataset('indices',data=np.array([7,2,1,7,3]*16,dtype='i4'))
  h.create_dataset('obsm/spatial',data=np.arange(32).reshape(16,2))
  for n in ('obs','var'):h.create_dataset(n+'/_index',data=np.array([str(i).encode()for i in range(16)]))
 a=work(f,dict(sample='toy',sha=sha(p),n=16,g=16),{'表达路径':str(p),'元数据路径':str(meta),'JSON摘要':sha(meta)})
 assert a['corrections']>0;save(f/'PASS.json',a);print(a)

