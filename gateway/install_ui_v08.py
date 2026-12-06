#!/usr/bin/env python3
"""Install UI v0.8 on UNO Q while retaining the current service arguments."""
from pathlib import Path
import getpass, shlex, subprocess, sys, time, urllib.request
root=Path(__file__).resolve().parent
if getpass.getuser()!='arduino':sys.exit('Run on UNO Q as arduino, not on the laptop or with sudo python3.')
if not (root/'ui/out/index.html').is_file():sys.exit('Missing prebuilt UI.')
unit=subprocess.check_output(['systemctl','cat','roadtrust','--no-pager'],text=True)
backup=Path.home()/('roadtrust-before-ui-v08-'+time.strftime('%Y%m%d-%H%M%S')+'.txt')
backup.write_text(unit)
command=None
for line in unit.splitlines():
 if line.startswith('ExecStart='):
  value=line.partition('=')[2].strip()
  command=shlex.split(value) if value else None
if not command:sys.exit('Unable to resolve current ExecStart. No changes made.')
indices=[i for i,arg in enumerate(command) if arg.endswith('/app.py')]
if len(indices)!=1:sys.exit('Expected exactly one app.py argument. No changes made.')
command[indices[0]]=str(root/'app.py')
if any('\n' in a or '$' in a for a in command):sys.exit('Unexpected service argument. No changes made.')
def quote(a):return '"'+a.replace('\\','\\\\').replace('"','\\"').replace('%','%%')+'"'
content='[Service]\nWorkingDirectory='+quote(str(root))+'\nExecStart=\nExecStart='+' '.join(map(quote,command))+'\n'
dropin='/etc/systemd/system/roadtrust.service.d/zzzzz-ui-v08.conf'
print('Previous unit:',backup)
print('Keeping current CAN device, receiver, TLS and data directory arguments.')
subprocess.run(['sudo','mkdir','-p','/etc/systemd/system/roadtrust.service.d'],check=True)
subprocess.run(['sudo','tee',dropin],input=content,text=True,check=True,stdout=subprocess.DEVNULL)
subprocess.run(['sudo','systemctl','daemon-reload'],check=True)
subprocess.run(['sudo','systemctl','restart','roadtrust'],check=True)
port=command[command.index('--port')+1] if '--port' in command else '8101'
for _ in range(20):
 try:
  with urllib.request.urlopen('http://127.0.0.1:'+port+'/',timeout=2) as r:r.read()
  subprocess.run(['systemctl','show','roadtrust','-p','ExecStart','-p','MainPID','--no-pager'],check=True)
  print('UI ready. Refresh the dashboard. Look for PROTOTYPE 0.8.');break
 except Exception:time.sleep(1)
else:sys.exit('Health check failed. Run sudo journalctl -u roadtrust -n 30 --no-pager. See rollback below.')
print('Rollback: sudo rm '+dropin+' && sudo systemctl daemon-reload && sudo systemctl restart roadtrust')
