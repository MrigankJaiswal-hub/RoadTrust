"""Append-only operator observations; original CAN evidence remains unchanged."""
import sqlite3,json,time,uuid,threading
from datetime import datetime
from pathlib import Path
from cause_ranking import rank_causes,CHECKS
class Workbench:
 def __init__(self,path):
  self.lock=threading.RLock();self.db=sqlite3.connect(str(path),check_same_thread=False)
  self.db.execute('CREATE TABLE IF NOT EXISTS withdrawals (record_id TEXT PRIMARY KEY, reason TEXT NOT NULL, recorded_at TEXT NOT NULL)')
  self.db.execute('CREATE TABLE IF NOT EXISTS checks (id TEXT PRIMARY KEY,event_id TEXT,session_id TEXT,event_json TEXT,observation_json TEXT,created REAL)');self.db.commit()
 def history(self,eid):
  with self.lock:
   rows=self.db.execute('SELECT id,event_json,observation_json,created FROM checks WHERE event_id=? ORDER BY created,id',(eid,)).fetchall()
   withdrawn={r[0]:dict(reason=r[1],recorded_at=r[2]) for r in self.db.execute('SELECT record_id,reason,recorded_at FROM withdrawals')}
  return [dict(id=r[0],event=json.loads(r[1]),observation=json.loads(r[2]),created_at_unix=r[3],status='withdrawn' if r[0] in withdrawn else 'active',withdrawal=withdrawn.get(r[0])) for r in rows]
 def get(self,event,eid):
  history=self.history(eid)
  if event is None:
   if not history:raise ValueError('Event not retained and no diagnostic history exists')
   event=history[0]['event']
  original=dict(event);original.pop('diagnostic_observations',None)
  enriched={**original,'diagnostic_observations':[h['observation'] for h in history if h['status']=='active']}
  return dict(event=original,baseline=rank_causes(original),revised=rank_causes(enriched),history=[{k:v for k,v in h.items() if k!='event'} for h in history],version='0.8.4',scope='Operator-declared checks, separate from original CAN event; no hardware control executed.')
 def record(self,event,body):
  if event is None:raise ValueError('Select a retained event')
  if body.get('action')=='withdraw':return self.withdraw(event,body)
  cid=body.get('check_id');outcome=body.get('outcome')
  if cid not in CHECKS or outcome not in CHECKS[cid][2]:raise ValueError('Unsupported check or outcome')
  for k in ('source','notes','observed_at'):
   if not isinstance(body.get(k),str) or not body[k].strip() or len(body[k])>2000:raise ValueError('Provide source, notes and observation time')
  if body.get('event_id')!=event.get('event_id') or body.get('session_id')!=event.get('session_id'):raise ValueError('Event/session mismatch')
  try:
   observed=datetime.fromisoformat(body['observed_at'].replace('Z','+00:00'))
   if observed.utcoffset() is None:raise ValueError()
  except ValueError:raise ValueError('Observation time must be ISO 8601 with timezone')
  current=self.get(event,event['event_id'])
  available=[current['revised'].get('next_check')]+current['revised'].get('alternative_checks',[])
  if cid not in [c['id'] for c in available if c]:raise ValueError('Check is not currently applicable or is already recorded')
  obs=dict(check_id=cid,outcome=outcome,event_id=event['event_id'],session_id=event['session_id'],source=body['source'].strip(),notes=body['notes'].strip(),observed_at=body['observed_at'],recorded_at=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),verification='operator_declared')
  oid=str(uuid.uuid4())
  with self.lock:
   # Prevent concurrent duplicate submissions for the same event/check.
   if any(h['observation']['check_id']==cid and h['status']=='active' for h in self.history(event['event_id'])):raise ValueError('Check already recorded; original record retained')
   self.db.execute('INSERT INTO checks VALUES (?,?,?,?,?,?)',(oid,event['event_id'],event['session_id'],json.dumps(current['event']),json.dumps(obs),time.time()));self.db.commit()
  return self.get(event,event['event_id'])

 def withdraw(self,event,body):
  if body.get('event_id')!=event.get('event_id') or body.get('session_id')!=event.get('session_id'):raise ValueError('Event/session mismatch')
  reason=body.get('reason')
  if not isinstance(reason,str) or not reason.strip() or len(reason)>2000:raise ValueError('Provide a withdrawal reason (maximum 2000 characters)')
  with self.lock:
   record=next((h for h in self.history(event['event_id']) if h['id']==body.get('record_id')),None)
   if not record:raise ValueError('Record does not belong to selected event')
   if record['status']=='withdrawn':raise ValueError('Record already withdrawn')
   if record['observation']['session_id']!=event['session_id']:raise ValueError('Event/session mismatch')
   self.db.execute('INSERT INTO withdrawals VALUES (?,?,?)',(record['id'],reason.strip(),time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())))
   self.db.commit()
  return self.get(event,event['event_id'])
