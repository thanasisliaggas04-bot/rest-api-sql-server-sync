import threading, unittest
from urllib.request import Request,urlopen
from mock_api import make_server
from sync import Api,synchronize

class MemoryStore:
    """Test double: not a SQL Server substitute or proof of SQL transaction behavior."""
    def __init__(self): self.revision=0; self.rows={}; self.fail=False
    def checkpoint(self): return self.revision
    def apply(self,start,end,records):
        if self.revision!=start: raise RuntimeError('Concurrent checkpoint')
        staged=self.rows.copy(); inserts=updates=0
        for row in {r[0]:r for r in records}.values():
            if row[0] not in staged: inserts+=1; staged[row[0]]=row
            elif staged[row[0]][-1]<row[-1]: updates+=1; staged[row[0]]=row
        if self.fail: raise RuntimeError('Injected write failure')
        self.rows=staged; self.revision=end; return inserts,updates

class Tests(unittest.TestCase):
    def setUp(self):
        self.server=make_server(0); self.thread=threading.Thread(target=self.server.serve_forever,daemon=True); self.thread.start()
        self.url=f'http://127.0.0.1:{self.server.server_port}'; self.store=MemoryStore()
    def tearDown(self): self.server.shutdown(); self.server.server_close(); self.thread.join()
    def sync(self): return synchronize(Api(self.url,sleep=lambda _:None),self.store)
    def advance(self):
        with urlopen(Request(self.url+'/demo/advance',method='POST')): pass
    def test_initial_incremental_and_noop(self):
        first=self.sync(); self.assertEqual((first['inserted'],first['pages'],first['checkpoint_after']),(10000,40,10000)); print('INITIAL',first)
        self.advance(); second=self.sync(); self.assertEqual((second['inserted'],second['updated'],second['pages']),(10,100,1)); self.assertEqual(sum(not r[4] for r in self.store.rows.values()),20); print('INCREMENTAL',second)
        third=self.sync(); self.assertEqual((third['events'],third['inserted'],third['updated'],len(self.store.rows)),(0,0,0,10010)); print('NO-OP',third)
    def test_transient_retry(self):
        self.server.fail_next=[429,503]; result=self.sync(); self.assertEqual(result['retries'],2); self.assertEqual(len(self.store.rows),10000)
    def test_exhausted_retry(self):
        self.server.fail_next=[503]*4
        with self.assertRaises(Exception): self.sync()
        self.assertEqual((len(self.store.rows),self.store.revision),(0,0))
    def test_write_failure_and_recovery(self):
        self.store.fail=True
        with self.assertRaises(RuntimeError): self.sync()
        self.assertEqual((len(self.store.rows),self.store.revision),(0,0)); self.store.fail=False; self.assertEqual(self.sync()['inserted'],10000)
    def test_invalid_page(self):
        self.server.events[2]['revision']=5
        with self.assertRaises(ValueError): self.sync()
        self.assertEqual(self.store.revision,0)

if __name__=='__main__': unittest.main(verbosity=2)
