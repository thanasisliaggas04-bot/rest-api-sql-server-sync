"""Fetch a bounded change feed; atomically apply it to SQL Server."""
import argparse, json, os, time
from datetime import datetime, timezone
from decimal import Decimal
from urllib.request import urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError


class Api:
    def __init__(self, base, sleep=time.sleep): self.base=base.rstrip('/'); self.sleep=sleep; self.requests=0; self.retries=0
    def get(self,path):
        for attempt in range(4):
            self.requests+=1
            try:
                with urlopen(self.base+path,timeout=10) as response: return json.load(response)
            except HTTPError as e:
                if e.code not in (429,500,502,503,504) or attempt==3: raise
                delay=e.headers.get('Retry-After','')
                delay=int(delay) if delay.isdigit() else 2**attempt
            except (URLError,TimeoutError):
                if attempt==3: raise
                delay=2**attempt
            self.retries+=1; self.sleep(min(delay,30))


def validate(row):
    if type(row['id']) is not int or row['id'] <= 0 or type(row['revision']) is not int or row['revision'] <= 0: raise ValueError('Invalid identifier')
    if not isinstance(row['sku'],str) or not 1<=len(row['sku'])<=40 or not isinstance(row['name'],str) or not 1<=len(row['name'])<=200: raise ValueError('Invalid product text')
    price=Decimal(row['price'])
    if not price.is_finite() or not 0<=price<=Decimal('9999999999.99') or price!=price.quantize(Decimal('.01')): raise ValueError('Invalid price')
    if type(row['active']) is not bool: raise ValueError('Invalid active flag')
    stamp=datetime.fromisoformat(row['updated_at'])
    if stamp.tzinfo is None: raise ValueError('Timestamp must be timezone aware')
    return (row['id'],row['sku'],row['name'],price,row['active'],stamp.astimezone(timezone.utc).replace(tzinfo=None),row['revision'])


def synchronize(api,store,page_size=250):
    if not 1<=page_size<=500: raise ValueError('Page size out of range')
    start=store.checkpoint(); end=api.get('/products/watermark')['revision']
    if type(end) is not int or end<start: raise ValueError('Source watermark moved backwards')
    cursor=start; records=[]; pages=0
    while cursor<end:
        data=api.get('/products?'+urlencode({'after':cursor,'until':end,'limit':page_size}))['items']
        if not isinstance(data,list) or not data or len(data)>page_size: raise ValueError('Invalid or incomplete page')
        for row in data:
            record=validate(row)
            # Demo feed guarantees contiguous, unique, immutable revisions.
            if record[-1]!=cursor+1 or record[-1]>end: raise ValueError('Missing or unordered revision')
            cursor=record[-1]; records.append(record)
        pages+=1
    inserts,updates=store.apply(start,end,records)
    return {'checkpoint_before':start,'checkpoint_after':end,'events':len(records),'pages':pages,'inserted':inserts,'updated':updates,'api_requests':api.requests,'retries':api.retries}


class SqlStore:
    def __init__(self,connection_string):
        import pyodbc
        self.conn=pyodbc.connect(connection_string,autocommit=False)
    def checkpoint(self):
        try:
            value=self.conn.cursor().execute('SELECT Revision FROM dbo.SyncState WHERE Feed=?','products').fetchone()[0]
            self.conn.commit(); return value
        except Exception: self.conn.rollback(); raise
    def apply(self,start,end,records):
        cur=self.conn.cursor()
        try:
            actual=cur.execute('SELECT Revision FROM dbo.SyncState WITH (UPDLOCK,HOLDLOCK) WHERE Feed=?','products').fetchone()[0]
            if actual!=start: raise RuntimeError('Checkpoint changed: retry synchronization')
            # Multiple events for one product in a window collapse to the newest revision.
            latest={r[0]:r for r in records}
            cur.execute('CREATE TABLE #Stage (ProductID int PRIMARY KEY, SKU nvarchar(40), ProductName nvarchar(200), Price decimal(12,2), IsActive bit, UpdatedAt datetime2(0), Revision bigint)')
            if latest:
                cur.executemany('INSERT #Stage VALUES (?,?,?,?,?,?,?)',list(latest.values()))
            cur.execute('''UPDATE p SET SKU=s.SKU, ProductName=s.ProductName, Price=s.Price, IsActive=s.IsActive, UpdatedAt=s.UpdatedAt, Revision=s.Revision
                FROM dbo.Products p JOIN #Stage s ON s.ProductID=p.ProductID WHERE s.Revision>p.Revision''')
            updates=cur.rowcount
            cur.execute('''INSERT dbo.Products (ProductID,SKU,ProductName,Price,IsActive,UpdatedAt,Revision)
                SELECT s.ProductID,s.SKU,s.ProductName,s.Price,s.IsActive,s.UpdatedAt,s.Revision FROM #Stage s
                WHERE NOT EXISTS (SELECT 1 FROM dbo.Products p WHERE p.ProductID=s.ProductID)''')
            inserts=cur.rowcount
            cur.execute('UPDATE dbo.SyncState SET Revision=?, LastSuccessAt=SYSUTCDATETIME() WHERE Feed=?',end,'products')
            cur.execute('DROP TABLE #Stage'); self.conn.commit(); return inserts,updates
        except Exception: self.conn.rollback(); raise
    def close(self): self.conn.close()


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--url',default='http://127.0.0.1:8765'); p.add_argument('--page-size',type=int,default=250); a=p.parse_args()
    store=SqlStore(os.environ['SQL_CONNECTION_STRING'])
    try: print(json.dumps(synchronize(Api(a.url),store,a.page_size),indent=2))
    finally: store.close()
