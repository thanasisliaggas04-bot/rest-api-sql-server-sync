"""Local synthetic, append-only product change feed. No real company data."""
import argparse
import json
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs


def event(revision, product_id, active=True, price=None):
    return {"revision": revision, "id": product_id, "sku": f"SKU-{product_id:05}",
            "name": f"Demo product {product_id}", "price": price or f"{10 + product_id % 90}.00",
            "active": active, "updated_at": (datetime(2025, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=revision)).isoformat()}


def make_events():
    initial = [event(i, i) for i in range(1, 10001)]
    changes = [event(10000+i, i, active=i>20, price="123.45") for i in range(1,101)]
    changes += [event(10100+i, 10000+i) for i in range(1,11)]
    return initial, changes


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status); self.send_header('Content-Type','application/json')
        self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path); s = self.server
        if s.fail_next:
            status = s.fail_next.pop(0); return self.respond(status, {'error':'injected temporary failure'})
        if parsed.path == '/products/watermark':
            return self.respond(200, {'revision':len(s.events)})
        if parsed.path != '/products': return self.respond(404, {'error':'not found'})
        try:
            q = parse_qs(parsed.query)
            after, until, limit = (int(q[k][0]) for k in ('after','until','limit'))
            if not (0 <= after <= until <= len(s.events) and 1 <= limit <= 500): raise ValueError()
        except (ValueError, KeyError, IndexError): return self.respond(400, {'error':'invalid bounds'})
        rows = s.events[after:min(after+limit, until)]
        return self.respond(200, {'items':rows})

    def do_POST(self):
        if self.path != '/demo/advance': return self.respond(404, {'error':'not found'})
        if len(self.server.events)==10000: self.server.events.extend(self.server.changes)
        return self.respond(200, {'revision':len(self.server.events)})

    def log_message(self, *args): pass


def make_server(port=8765):
    server = ThreadingHTTPServer(('127.0.0.1',port), Handler)
    server.events, server.changes = make_events(); server.fail_next=[]
    return server

if __name__ == '__main__':
    p=argparse.ArgumentParser(); p.add_argument('--port',type=int,default=8765); a=p.parse_args()
    with make_server(a.port) as server:
        print(f'Mock API listening on http://127.0.0.1:{a.port}',flush=True); server.serve_forever()
