'use client';
import {useEffect,useState} from 'react';
import {ArrowUpRight,ArrowDownToLine,Radio,ShieldCheck,Database,Cloud,Activity,ChevronRight,Cpu,RefreshCw,FileText,FlaskConical,Pause,Play} from 'lucide-react';
import MCUStatus from './mcu-status';

const n=value=>typeof value==='number'?value.toLocaleString('en-US',{maximumFractionDigits:2}):'—';
const names={high_temperature:'High temperature',speed_inconsistency:'Speed disagreement',state_inputs_unreliable:'Inputs cannot support a reliable state'};
const signalNames={speed_kmh:'Reported speed',wheel_kmh:'Wheel speed',accel_mps2:'Acceleration',brake:'Brake',temperature_c:'Temperature'};
const nice=value=>{
  if(names[value])return names[value];
  for(const [key,label] of Object.entries(signalNames)){
    if(value==='missing_'+key)return label+' input missing';
    if(value==='rate_'+key)return label+' arrival timing warning';
  }
  return (value||'').replaceAll('_',' ');
};
const signals={speed_kmh:['Reported speed','km/h'],wheel_kmh:['Wheel speed','km/h'],accel_mps2:['Acceleration','m/s²'],brake:['Brake',''],temperature_c:['Temperature','°C']};
function Pill({tone='',children}){return <span className={'jc-pill '+tone}><i/>{children}</span>}

export default function JudgeOverview({state:s,online,lastUpdate,plot,chartControls,navigate,inspect,refresh,snapshot,toggleUploads,busy}){
  const [now,setNow]=useState(Date.now());
  useEffect(()=>{const t=setInterval(()=>setNow(Date.now()),1000);return()=>clearInterval(t)},[]);
  const live=online&&now-(lastUpdate||0)<5000;
  const d=s.detectors?.D||{},can=s.can,physical=s.mode==='physical';
  const fresh=Object.values(s.ages_ms||{}).filter(age=>typeof age==='number'&&age>=0&&age<=350).length;
  const current=(s.events||[]).filter(e=>e.session_id===s.session_id);
  const active=d.active_rules||[],diagnostic=active.filter(r=>['high_temperature','speed_inconsistency'].includes(r));
  const recent=current.slice(0,4);
  const receiving=live&&physical&&can?.status==='receiving';
  const tls=live&&(s.transport||'').includes('TLS');
  const conn=live?s.connection:'unavailable';
  const pending=s.gateway?.pending;
  const heading=!live?'Reconnect to the gateway':physical&&!receiving?'Waiting for fresh CAN data':fresh<5?'Input quality needs attention':diagnostic.length?'A condition needs review':'Signals ready for analysis';
  const note=!live?'Live measurements are unavailable. Reconnect the SSH tunnel to continue.':physical&&!receiving?'The gateway is available. Start the bench sender to bring the signal view to life.':fresh<5?'Some inputs are stale or missing. The gateway limits checks that need those inputs.':diagnostic.length?'Review the condition, its saved readings and delivery acknowledgement.':'Compare the live signals, then follow an alert from the gateway to saved evidence.';
  return <div className="judge-console">
    <section className="jc-hero">
      <div className="jc-hero-copy"><div className="jc-eyebrow"><span className="jc-brand-line"/>ROADTRUST / {physical?'LIVE DEMONSTRATOR':'ISOLATED WORKSPACE'}</div>
      <h1>Detect locally.<br/><em>{physical?'Deliver securely.':'Explore in isolation.'}</em></h1>
      <p>{physical?'From CAN observations to explainable diagnostic evidence, with authenticated cloud delivery and recovery when the receiver returns.':'Explore generated signals and labelled traces in a separate session. Physical CAN acquisition continues in the main gateway.'}</p>
      <div className="jc-hero-tags"><span>{physical?'PHYSICAL CAN · SYNTHETIC BENCH':s.mode==='replay'?'LABELLED TRACE REPLAY':'GENERATED BENCH SIGNALS'}</span><span>{physical?'UNO Q · LINUX + STM32':'SOFTWARE INPUTS · SEPARATE DATA'}</span></div></div>
      <div className="jc-live-card"><div className="jc-live-top"><span>CURRENT SYSTEM</span><Pill tone={live?'good':'warn'}>{live?'Live':'Disconnected'}</Pill></div>
        <h2>{heading}</h2><p>{note}</p>
        <div className="jc-live-pills"><Pill tone={receiving?'good':'warn'}>{physical?(receiving?'CAN receiving':'CAN waiting'):nice(s.mode)}</Pill><Pill tone={tls?'good':'warn'}>{tls?'Mutual TLS':live&&s.receiver_location==='local'?'Local HTTP demo':'Transport unconfirmed'}</Pill></div>
        <div className="jc-session"><span>SESSION <b>{s.session_id?.slice(0,8)||'—'}</b></span><button onClick={snapshot} title="Download current API snapshot"><ArrowDownToLine size={14}/>Snapshot</button></div>
      </div>
    </section>
    <nav className="jc-actionbar" aria-label="Demonstration navigation"><div><span className="jc-live-dot"/> {live?'Live gateway measurements':'Waiting for connection'}<span className="jc-time">{live?'Updated '+Math.max(0,Math.floor((now-lastUpdate)/1000))+' s ago':''}</span></div><div><button onClick={()=>navigate('Evidence')}><FileText size={15}/>Explore evidence<ArrowUpRight size={13}/></button><button onClick={()=>navigate('Experiments')}><FlaskConical size={15}/>Evaluation</button><button onClick={refresh} aria-label="Refresh gateway status"><RefreshCw size={15}/></button></div></nav>
    <section className="jc-stages" aria-label="CAN to evidence delivery">
      {[
        {icon:Radio,num:'01',title:physical?'Observe CAN':'Read input',value:live?n(can?.frames??d.frames_received):'—',unit:'frames',detail:physical?'Frames parsed by the UNO Q':'Frames processed in this session'},
        {icon:Activity,num:'02',title:'Interpret locally',value:live?nice(d.state)||'Waiting':'—',detail:live?fresh+'/5 signals fresh · detector D':'Current operating state unavailable'},
        {icon:Database,num:'03',title:'Retain evidence',value:live?n(pending):'—',unit:'pending',detail:live?n(s.gateway?.pending_payload_bytes)+' bytes queued locally':'Local queue status unavailable'},
        {icon:Cloud,num:'04',title:tls?'Deliver securely':'Deliver to receiver',value:live?nice(conn):'—',detail:live?(tls?'Mutual TLS · ':'')+(conn==='connected'?'receiver reachable':'gateway retries delivery'):'Receiver status unavailable'},
      ].map(({icon:Icon,num,title,value,unit,detail})=><article className="jc-stage" key={num}><div className="jc-stage-head"><span><Icon size={17}/>{title}</span><small>{num}</small></div><div className="jc-stage-value">{value}<span>{unit}</span></div><p>{detail}</p></article>)}
    </section>
    <section className="jc-main-grid">
      <article className="jc-panel jc-chart"><div className="jc-panel-heading"><div><span className="jc-eyebrow">01 / SIGNALS</span><h2>Do the signals agree?</h2><p>Reported speed and wheel speed, observed at the gateway.</p></div><Pill tone={live&&fresh===5?'good':'warn'}>{live?fresh+'/5 fresh inputs':'Unavailable'}</Pill></div>
        <div className="jc-legend"><span><i className="reported"/>Reported speed</span><span><i className="wheel"/>Wheel speed</span><small>{chartControls}</small></div>
        {live?plot:<div className="jc-chart-empty">Connect to the gateway to see live signals.</div>}
        <div className="jc-chart-note">Gaps indicate stale inputs. Amber markers open saved evidence.</div>
      </article>
      <article className="jc-panel jc-decision"><div className="jc-panel-heading"><div><span className="jc-eyebrow">02 / DIAGNOSTIC DECISION</span><h2>{!live?'Status unavailable':diagnostic.length?'Condition detected':fresh<5?'Limited by input quality':'Monitoring the bench'}</h2></div><ShieldCheck size={22}/></div>
        <div className={'jc-decision-state '+(live&&fresh===5&&!diagnostic.length?'clear':'attention')}><span>OPERATING STATE</span><strong>{live?nice(d.state)||'Waiting':'Unknown'}</strong><p>{live?active.length+' active rule'+(active.length===1?'':'s'):'Waiting for live status'}</p></div>
        <div className="jc-rules">{live&&active.length?active.slice(0,3).map(rule=><button key={rule} disabled={!s.active_event_ids?.[rule]} onClick={()=>inspect(s.active_event_ids[rule])}><span>{nice(rule)}</span><ChevronRight size={15}/></button>):<p>{live?'No active rules in this snapshot.':'Current diagnostic checks cannot be confirmed.'}</p>}</div>
        <button className="jc-text-link" onClick={()=>navigate('Coverage')}>{live?(s.coverage?.checks||[]).filter(c=>c.status==='eligible').length+'/4 checks eligible':'Review diagnostic coverage'}<ArrowUpRight size={14}/></button><p className="jc-small">Eligibility describes available checks, not an accuracy score. Timing warnings use host arrival timestamps; USB buffering can affect observed intervals.</p>
      </article>
    </section>
    <section className="jc-signal-grid" aria-label="Current signal values">{Object.entries(signals).map(([key,[label,unit]])=>{
      const valid=live&&(s.ages_ms?.[key]??Infinity)<=350;
      const value=d.signals?.[key];
      return <article className="jc-signal" key={key}><div><span>{label}</span><Pill tone={valid?'good':'warn'}>{valid?'Fresh':'Unavailable'}</Pill></div><strong>{valid?(key==='brake'?(value?'On':'Off'):n(value)):'—'}<small>{key==='brake'?'':unit}</small></strong><p>{valid?n(s.ages_ms[key])+' ms since update':'Waiting for a fresh input'}</p></article>;
    })}</section>
    <section className="jc-bottom-grid"><article className="jc-panel"><div className="jc-panel-heading"><div><span className="jc-eyebrow">03 / EVIDENCE</span><h2>Follow the alert.</h2><p>Latest retained events from this gateway session.</p></div><button className="jc-text-link" onClick={()=>navigate('Evidence')}>View all<ArrowUpRight size={14}/></button></div>
      <div className="jc-evidence">{recent.length?recent.map(e=><button key={e.event_id} onClick={()=>inspect(e.event_id)}><span className="jc-event-icon"><FileText size={18}/></span><span className="jc-event-label"><strong>{nice(e.rule)}</strong><small>{s.active_event_ids?.[e.rule]===e.event_id?'Active episode':'Historical episode'} · {e.event_id.slice(0,8)}</small></span><Pill tone={e.acknowledged?'good':'warn'}>{e.acknowledged?'Acknowledged':'Queued'}</Pill><ChevronRight size={16}/></button>):<div className="jc-evidence-empty"><FileText size={25}/><strong>No retained events in this session yet</strong><p>A detected bench condition will appear here with its saved evidence.</p></div>}</div>
      <div className="jc-evidence-foot"><a href="/workbench">Open diagnostic workbench<ArrowUpRight size={14}/></a><span>Acknowledgements and receipt hashes can be inspected separately.</span></div>
    </article><article className="jc-panel jc-continuity"><span className="jc-eyebrow">04 / CONTINUITY</span><h2>Keep the evidence moving.</h2><p>Detection and local storage operate independently of receiver availability. Pending records are retried when delivery resumes.</p><dl><div><dt>Receiver delivery</dt><dd><Pill tone={conn==='connected'?'good':'warn'}>{nice(conn)}</Pill></dd></div><div><dt>Local queue</dt><dd>{live?n(pending)+' pending':'Unavailable'}</dd></div><div><dt>Discarded events</dt><dd>{live?n(s.gateway?.discarded):'—'}</dd></div></dl><button className="jc-control" onClick={toggleUploads} disabled={busy||!live}>{conn==='offline'?<Play size={15}/>:<Pause size={15}/>} {conn==='offline'?'Resume uploads':'Pause uploads'}</button><p className="jc-small">Upload pause is a local simulation; it leaves Wi-Fi connected.</p></article></section>
    {physical&&<details className="jc-hardware"><summary><span><Cpu size={18}/>UNO Q hardware supervision</span><Pill tone={live&&s.mcu_monitor?.state==='healthy'?'good':'warn'}>{live?nice(s.mcu_monitor?.state)||'Unavailable':'Unavailable'}</Pill><span className="jc-hardware-hint">Linux diagnostics · STM32 heartbeat monitor</span><ChevronRight size={16}/></summary><div><MCUStatus status={s.mcu_monitor} online={live}/></div></details>}
    <div className="jc-boundary"><ShieldCheck size={16}/><p>{physical?'Synthetic physical-CAN bench. Mutual TLS authenticates the wireless endpoints; it does not prove CAN signal truthfulness. External 5G and direct V2X are future integration work.':'Isolated software workspace. Generated and replayed inputs are synthetic; local HTTP delivery is not a wireless security demonstration. The STM32 monitor supervises the physical gateway separately.'}</p><button onClick={()=>navigate('Diagnostics')}>Technical diagnostics<ArrowUpRight size={13}/></button></div>
  </div>;
}
