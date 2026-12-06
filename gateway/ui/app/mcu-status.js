'use client';

export default function MCUStatus({status, online}) {
  const state = online ? status?.state || 'unavailable' : 'unavailable';
  const labels = {healthy:'Healthy', timeout:'Heartbeat timeout', waiting:'Waiting for heartbeat', stale:'Status stale', unavailable:'Unavailable'};
  const fresh = online && status?.fresh === true && state !== 'stale';
  const mcu = fresh ? status?.mcu : null;
  const number = value => typeof value === 'number' ? value.toLocaleString() : '—';
  return <section className="card p-5 mb-5" aria-label="UNO Q MCU liveness monitor">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div><h2 className="font-semibold text-sm">UNO Q · STM32 liveness monitor</h2>
      <p className="muted text-xs mt-2">{online ? status?.reason || 'Waiting for current MCU status' : 'Gateway API disconnected; current MCU status cannot be confirmed'}</p></div>
      <span role="status" className={'badge '+(state==='healthy'?'green':state==='timeout'?'red':'amber')}><i className="dot"/>{labels[state] || 'Unavailable'}</span>
    </div>
    <dl className="grid grid-cols-2 md:grid-cols-4 gap-4 mt-5 text-xs">
      {[
        ['Heartbeats', number(mcu?.heartbeats)],
        ['Heartbeat age', mcu?.age_ms == null ? '—' : number(mcu.age_ms)+' ms'],
        ['Timeout episodes', number(mcu?.timeouts)],
        ['Observation age', fresh && status?.observation_age_s != null ? status.observation_age_s+' s' : '—'],
      ].map(([key,value])=><div key={key}><dt className="muted">{key}</dt><dd className="mono mt-2 font-semibold">{value}</dd></div>)}
    </dl>
    <p className="muted text-xs mt-4">Monitors gateway API liveness through Linux–MCU heartbeats. CAN reception and cloud delivery are reported separately. Timeout count is since MCU startup.</p>
  </section>;
}
