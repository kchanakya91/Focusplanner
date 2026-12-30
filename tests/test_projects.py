import unittest, tempfile, json, urllib.request, urllib.error
from unittest.mock import patch
from pathlib import Path
from engine import Engine
from server import start_server
class ProjectTest(unittest.TestCase):
 def setUp(self):
    self.tmp=tempfile.TemporaryDirectory()
    self.root=Path(self.tmp.name)
    self.e=Engine(self.tmp.name)
    self.s=start_server(self.e,port=49793)
 def tearDown(self):
    self.s.shutdown()
    self.s.server_close()
    self.tmp.cleanup()
 def call(self,data=None,path='api/workspace',token=True):
    req=urllib.request.Request('http://127.0.0.1:'+str(self.s.server_port)+'/'+path,headers={'X-FP':'1'} if token else {},data=json.dumps(data).encode() if data is not None else None)
    try:
        with urllib.request.urlopen(req) as r:
            raw=r.read()
            return json.loads(raw) if path.startswith('api') else raw
    except urllib.error.HTTPError as ex:
        ex.close()
        return ex.code
 def test_storage(self):
    self.assertEqual(self.call(),{})
    first=dict(version=1,rev=1,projects=[],active='')
    self.assertEqual(self.call(first,token=False),403)
    self.assertTrue(self.call(first)['ok'])
    self.assertEqual(self.call(first),409)
    with patch('server.os.replace',side_effect=OSError('simulated disk failure')):
        self.assertEqual(self.call(dict(first,rev=2)),500)
    self.assertEqual(self.call(),first)
    self.assertTrue(self.call(dict(first,rev=2))['ok'])
    self.assertEqual(json.loads((self.root/'projects-v1.previous.json').read_text()),first)
 def test_personal_isolation(self):
    d='2027-01-25'
    t=dict(date=d,title='Check result',action='add',start=600,end=650,checkOverlap=True)
    self.assertTrue(self.call(t,'api/task')['ok'])
    self.assertFalse(self.call(t,'api/task')['ok'])
    self.call(dict(name='Read',days=[1]),'api/habit/add')
    before={f:f.read_bytes() for f in self.root.glob('*.json')}
    self.assertTrue(before)
    self.call(dict(version=1,rev=1,projects=[],active=''))
    for f,raw in before.items():self.assertEqual(f.read_bytes(),raw)
    self.assertEqual(len(Engine(self.tmp.name).tasks(d)),1)
    self.assertEqual(self.call(path="device.js"),b"// Desktop API")
    self.assertIn(b'projects.html' ,self.call(path=''))
    for f in ['projects.html','projects.css','projects.js','scrum.js']:
        self.assertIsInstance(self.call(path=f),bytes)
