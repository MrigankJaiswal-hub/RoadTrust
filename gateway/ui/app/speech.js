// Push-to-talk capture only. It never submits text or executes an action.
export function recognitionAvailable(host){return !!(host?.SpeechRecognition||host?.webkitSpeechRecognition);}
export function startCapture(host,{language,onText,onState,onError}){
 const Recognition=host?.SpeechRecognition||host?.webkitSpeechRecognition;
 if(!Recognition)throw Error('Speech recognition is unavailable in this browser. Type your question instead.');
 const recognition=new Recognition();recognition.lang=language==='hi'?'hi-IN':'en-IN';recognition.continuous=false;recognition.interimResults=false;recognition.maxAlternatives=1;
 let ended=false,timer;
 const finish=()=>{if(ended)return;ended=true;host.clearTimeout(timer);onState(false);};
 recognition.onresult=event=>{if(ended)return;const text=Array.from(event.results||[]).filter(x=>x.isFinal!==false).map(x=>x[0]?.transcript||'').join(' ').slice(0,600);if(text)onText(text);};
 recognition.onerror=event=>{if(ended)return;const errors={'not-allowed':'Microphone permission denied. Type your question instead.','audio-capture':'No microphone is available. Type your question instead.','network':'Speech recognition could not reach its service. Type your question instead.','no-speech':'No speech was recognized. Try again or type.','language-not-supported':'The recognition service does not support this language. Type your question instead.'};if(event.error!=='aborted')onError(errors[event.error]||'Speech recognition ended without a usable result.');finish();};
 recognition.onend=finish;
 try{recognition.start();onState(true);timer=host.setTimeout(()=>{if(!ended)recognition.stop();},12000);}catch(error){finish();throw error;}
 return {stop:()=>{if(!ended)recognition.stop();},cancel:()=>{if(ended)return;finish();recognition.abort();}};
}
export function readAnswer(host,text,language,onEnd){
 if(!host?.speechSynthesis||!host.SpeechSynthesisUtterance)throw Error('Read-aloud is unavailable in this browser.');
 const code=language==='hi'?'hi':'en';const voices=host.speechSynthesis.getVoices();const voice=voices.find(v=>v.lang?.toLowerCase().startsWith(code));
 if(!voice)throw Error(language==='hi'?'No Hindi voice is installed on this device. Use the displayed answer.':'No English voice is installed on this device. Use the displayed answer.');
 host.speechSynthesis.cancel();const u=new host.SpeechSynthesisUtterance(text);u.lang=language==='hi'?'hi-IN':'en-IN';u.voice=voice;u.rate=.95;u.onend=onEnd;u.onerror=onEnd;host.speechSynthesis.speak(u);
}
