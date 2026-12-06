import io,json,threading,unittest,urllib.request,urllib.error
from unittest.mock import patch
from http.server import ThreadingHTTPServer
import viewer
class Tests(unittest.TestCase):
 def test_readonly_routes_and_field_filter(self):
  server=ThreadingHTTPServer(('127.0.0.1',0),viewer.Handler)
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  url='http://127.0.0.1:'+str(server.server_port)
  try:
   for path,method,code in [('/api/link','POST',405),('/api/trace/load','POST',405),('/api/export/events','GET',404),('/api/state?x=1','GET',404)]:
    with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(urllib.request.Request(url+path,method=method))
    self.assertEqual(e.exception.code,code)
   sample={'mode':'physical','receiver_endpoint':'SECRET','events':[{'body':'PRIVATE'}],'detectors':{'D':{'state':'braking'}},'can':{'frames':123}}
   with patch.object(viewer.OPENER,'open',return_value=io.BytesIO(json.dumps(sample).encode())):
    with urllib.request.urlopen(url+'/api/state') as r: data=json.load(r)
   self.assertEqual(data['frames'],123);self.assertNotIn('receiver_endpoint',data);self.assertNotIn('events',data)
   with patch.object(viewer.OPENER,'open',side_effect=OSError('secret path')):
    with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(url+'/api/state')
    self.assertEqual(e.exception.code,503)
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':unittest.main()
