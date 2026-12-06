# RoadTrust Evidence Intelligence prototype 0.8

This ZIP contains the actual working Python CAN gateway and its prebuilt React dashboard. It is not a marketing website. New capabilities: sampled diagnostic coverage; evidence-linked investigation in English/Hindi; optional cloud AI; push-to-talk transcription, read-aloud; event decision timeline; receiver body-hash comparison; downloadable printable investigation report.

## Laptop startup — no Node install needed

After downloading, extract using your terminal to avoid an extra enclosing folder:

    cd ~/Downloads
    unzip -n RoadTrust-Mission-Control-Prototype-v08.zip
    cd roadtrust-prototype-v08
    python3 run_demo.py

Open the URL printed by the launcher (normally http://127.0.0.1:8104). It checks for an available local port pair and starts a separate demo; leave the terminal running. A fresh replay-data-v08 directory separates it from earlier laptop sessions.

Manual startup if preferred:

    python3 app.py --port 8104 --receiver-port 8770 --data-dir replay-data-v08

## Show the working investigation

1. Replay & controls → inconsistent / 101 → Load trace → Play. Optionally choose 4× speed.
2. After the alert, pause replay. Overview / Evidence → Inspect → Analyze with assistant.
3. In AI investigator, select an event, choose Explain this alert, then Answer with evidence.
4. Read the event ID, signal readings, ages, observed onset and alert time, saved frame count and source citations. Historical event facts and current snapshot facts have separate labels.
5. Compare stored hashes checks the configured receiver's stored-body digest against the gateway's stored-body digest. Status can be matched, missing, mismatch or unavailable. Acknowledgement alone does not mean this extra check ran. Digest equality is not a signature, CAN truthfulness or tamper-proof storage.
6. Report downloads a UTF-8 HTML investigation report. Open it and use browser Print → Save as PDF if wanted. Report includes only the selected response and any receipt check already performed for that event.
7. For missing-input behavior, choose stale_inconsistent in Replay & controls. Coverage shows state/consistency becoming unavailable and the reason/duration. Temperature and timing checks remain independently eligible as appropriate.
8. Explain these gaps opens the investigator with a coverage question. Click Answer with evidence. A new trace resets coverage; retained older events remain associated with their original session.

## English / हिन्दी

The header language selector changes navigation, common controls and the full new investigator/coverage workflows. Signal identifiers, units, event IDs, hashes, raw records and technical audit fields keep their canonical form. Some older detailed diagnostic/runbook text remains English. Language selection is saved in this browser. Reports and assistant responses use the selected language.

## Voice input and read-aloud

- Enable microphone after reading its on-screen notice, then click Push to talk. It records one short utterance, with a 12-second stop limit. Click again to stop sooner.
- Recognized words fill the question field. They are NEVER submitted automatically. Edit/review them and click Answer with evidence.
- Recognition uses the browser's Web Speech API, when available. Some browsers use a remote speech service, require internet, and may not support Hindi. The app requests access only after a user click. It does not store microphone audio on the gateway.
- Read aloud uses a matching voice installed/exposed by the browser. If no Hindi/English voice is available, it displays an error and keeps the text answer. Stop audio cancels playback.
- Unsupported APIs, denied permission, missing microphone, network errors and no-speech cases keep text input available. Navigation suggestions require a click. The assistant has no control tools for CAN transmission, detector changes or upload operations.

## Actual AI vs local fallback — important for your presentation

By default this release runs LOCAL EVIDENCE MODE. It uses deterministic intent matching and evidence templates; it is not an LLM. This mode works without API credentials and is labelled in the UI. Do not present it as live generative AI.

The optional OpenAI Responses integration uses a model to select relevant fact IDs and suggested investigation-check IDs from a constrained schema. The backend validates these references and renders all facts/numbers locally. It does not let the model invent new factual prose or execute gateway actions. Unknown references, timeouts and provider errors fall back explicitly to local mode.

To enable the cloud integration on your laptop, obtain an API key in your own account and enter it in your own terminal, not in chat or source files:

    export ROADTRUST_AI_PROVIDER=openai
    export OPENAI_MODEL=gpt-4o-mini
    read -rsp 'OpenAI API key: ' OPENAI_API_KEY
    echo
    export OPENAI_API_KEY
    python3 run_demo.py

Use a supported model accessible to your API account. API usage can incur charges. Open the investigator and opt into Use configured cloud AI. Only then will a request send your question and selected compact evidence facts to OpenAI. Raw CAN frame payloads and API credentials are excluded from the prompt. Requests use store:false, no tool calls, a bounded timeout and validated structured output. This does not imply that all provider retention policies are disabled.

Cloud requests are off by default in the browser even when a key exists on the server. Keep keys out of screenshots, reports and ZIPs. After stopping this terminal's cloud demo:

    unset OPENAI_API_KEY ROADTRUST_AI_PROVIDER OPENAI_MODEL

No live cloud call was made during development because no model key was configured. The provider adapter and rejection/fallback paths were tested with mocked HTTP responses. Validate a real account/model call before presenting cloud AI as demonstrated.

## Coverage definition and limitations

The coverage monitor observes detector D after each processing step. It does not change the detection algorithm or evaluation labels.

- State: wheel speed, acceleration and brake must be fresh, noncontradictory, with a settled state.
- Speed consistency: state eligibility plus fresh reported speed and the wheel-speed value.
- Temperature: a fresh temperature reading; independent of state coverage.
- Timing: the periodic input timing monitor is eligible even with no frames. This is eligibility, not proof of receiving frames or detecting an event.

Previous observed eligibility is integrated between processing ticks. Thus boundaries and durations are sampled, not hardware timestamp measurements. Replay pause does not advance trace-time coverage. The current session/process is the scope; it is not recovered after restart. Latest 200 closed gap intervals are retained; cumulative totals include the whole observed session. Missing detections remain false negatives. Eligibility percentage is not precision, recall, confidence or vehicle safety.

## UNO Q upgrade, retaining EC2 and certificates

Copy this folder to /home/arduino/roadtrust-prototype-v08. On UNO Q (arduino@nadine):

    cd /home/arduino/roadtrust-prototype-v08
    python3 install_ui_v08.py

The installer backs up current service text and creates zzzzz-ui-v08.conf, replacing only the app path and working directory. It retains the currently configured CAN device, receiver URL, ports, TLS folder and data directory. Run between captures: restarting the process creates a new session and briefly stops acquisition. Existing stored events remain in the old persistent data directory. Do not use the older v06/v07 installers for this release.

Use the existing laptop tunnel and port 8101 for the actual board dashboard. Physical CAN/EC2 validation has not been repeated on this new build here. Test the new release on your board before the presentation.

Rollback on UNO Q:

    sudo rm /etc/systemd/system/roadtrust.service.d/zzzzz-ui-v08.conf
    sudo systemctl daemon-reload
    sudo systemctl restart roadtrust

That restores the previous drop-in configuration. No certificate or database folder is removed.

## Rebuild and checks

    python3 -m unittest discover -v
    cd ui
    npm ci
    node test-speech.mjs
    npm run build

See VALIDATION_v08.md for actual check results and limits. This is a local control interface, not an authenticated public deployment. The existing public showcase site was not updated by this prototype release.

Official implementation references:
- https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses
- https://developers.openai.com/api/docs/guides/migrate-to-responses
- https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition
