# Noesis V0.5

**Less noise. More thought.** Noesis is an English voice discussion room. Introduce a topic and three participants with distinct perspectives and voices respond to you and one another. Each participant has its own conversation context and Ollama request. The room yields after at most three consecutive AI contributions.

## Architecture

The browser connects over Pipecat SmallWebRTC. Moonshine transcribes English speech, Silero detects speaking boundaries, and the discussion engine selects a participant based on the topic and recent turns. Each participant makes its own request to the same local Ollama model. Kokoro synthesizes the reply and Pipecat sends audio and room state back to the browser. The engine can yield early, suppresses close textual repeats, and uses completed turns for its recap. See [ARCHITECTURE.md](ARCHITECTURE.md).

## Native launch

From the repository root with Conda and Node.js 22 or later installed:

```bash
# Run once if the noesis environment does not already exist.
conda create -n noesis python=3.12
conda activate noesis
python -m pip install -r requirements.txt
python -m pip check
npm --prefix room ci
npm --prefix room run build
```

Start Ollama separately with `ollama serve` if needed, then run `ollama pull llama3.2:3b` on the Ollama host. The app checks the configured model in Ollama's `/api/tags` at connection time. English Moonshine `tiny-streaming` and Kokoro ONNX v1.0 assets download on the first uncached session. From the Noesis environment:

```bash
curl -fsS http://localhost:11434/api/tags
python bot.py -t webrtc --host 0.0.0.0 --port 7860
```

If Ollama runs on Windows and is exposed to WSL through its host gateway, use this launch instead:

```bash
ollama_host=$(ip route show default | awk 'NR == 1 {print $3}')
curl -fsS "http://${ollama_host}:11434/api/tags"
OLLAMA_BASE_URL="http://${ollama_host}:11434/v1" python bot.py -t webrtc --host 0.0.0.0 --port 7860
```

The model list should contain `llama3.2:3b`. For a persistent configuration, copy `.env.example` to `.env` and set the URL for the chosen runtime. Native `bot.py` gives values in `.env` precedence over shell variables.

Open the [Noesis discussion room](http://localhost:7860/room/) and select **Join discussion**. The [Pipecat Playground](http://localhost:7860/client/) is available for transport debugging. Docker builds the room assets automatically.

The room pairs a four-seat stage with a scrollable transcript. The active speaker gets a glowing ring. Solid arrows connect targeted replies to their recipients, and dashed arrows mark group-directed speech. Portraits and botanical artwork are bundled locally.

**Mute mic** keeps the connection open. **Pause** interrupts the active AI turn and disables capture. **Resume** waits for your next point. **End session** opens a summary of completed conversation turns and disconnects. Pause and server-generated summaries apply to the multi-agent room. The single-agent room can show an extract from its browser transcript.

The default mode is `multi`. To launch the single-agent baseline on WSL, use `NOESIS_MODE=single OLLAMA_BASE_URL="http://${ollama_host}:11434/v1" python bot.py -t webrtc --host 0.0.0.0 --port 7860`. If you use a native `.env` file, set `NOESIS_MODE=single` there as well. The equivalent Docker startup command is `NOESIS_MODE=single docker compose up --build`.

## Docker launch

Use Docker Engine with Compose v2 or Docker Desktop. From the repository root:

```bash
docker compose up --build
```

The default Ollama endpoint is `http://host.docker.internal:11434/v1`. For full voice mode, Ollama must accept connections from the container and have the model installed. You can set a reachable `OLLAMA_BASE_URL` when launching Compose. The server can start with Compose defaults and without a `.env` file or API keys. Moonshine and Kokoro download assets on the first uncached voice session, so that session needs network access to the model hosts. The current Compose service has no persistent volume for those downloads.

If Ollama uses a different address, set `OLLAMA_BASE_URL` to the address reachable **from the container**. The WSL gateway used by the native launch may be unreachable from Docker Desktop.

## Known limitations

- Docker is verified for HTTP startup and session creation. On the tested Docker Desktop and WSL setup, Ollama was unreachable from the container and the browser could not establish WebRTC media. Use native WSL for the verified voice demo. [Docker Desktop networking](https://docs.docker.com/desktop/features/networking/networking-how-tos/)
- English speech recognition can truncate or misrecognize phrases. The local model can repeat an idea in different words, misattribute a point, or give an example without explaining the outcome. Inference and synthesis latency vary with hardware and model state.
- Sessions are held in memory. Noesis logs recognized speech and generated contributions to the local server console. Treat captured session logs as private.

## Third-party licenses

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for the runtime, browser, and model license inventory. No model weights are included in this repository.

## Smoke tests

With either launch running, check HTTP startup and session creation from a second terminal:

```bash
curl -fsS -o /dev/null -w 'GET /client/ %{http_code}\n' http://localhost:7860/client/
curl -fsS -o /dev/null -w 'GET /room/ %{http_code}\n' http://localhost:7860/room/
curl -fsS -H 'Content-Type: application/json' -d '{}' \
  -w '\nPOST /start %{http_code}\n' http://localhost:7860/start
```

Expect HTTP 200 for each request and a session ID from `/start`. In the room, connect and allow microphone access. Introduce a topic, listen for the voices, and speak over a reply to test interruption. Use the Playground to inspect the underlying RTVI events and try the Docker transport separately.

In multi mode, try “Should cities make public transit free to reduce traffic?” after the greeting. The local registry selects topic lenses without a separate Ollama call. Listen for replies, then check the three-contribution limit and try speaking over a participant. Pause, resume, and end the session to inspect the recap. Filter server logs with `rg 'discussion (roster|selection|inference_|synthesis|turn|yield)' /tmp/noesis-voice.log`. Roster and turn state live in memory for each connection.

Run focused checks with `python -B -m unittest discover -s tests -v`, `npm --prefix room run build`, and `docker compose config --quiet`.

### Turn timing and barge-in

Append `2>&1 | tee /tmp/noesis-voice.log` to the native launch command to save server logs. In a second terminal:

```bash
rg 'room_timing|voice_timing|completion tokens|Transcript user' /tmp/noesis-voice.log
```

Filter by the WebRTC session ID when testing multiple sessions. `pipeline_ms` is Pipecat's monotonic session clock. `user_speech_end` marks VAD confirmation. Subtract `vad_stop_ms` to estimate when the user went silent, or use `user_to_bot_speech` for Pipecat's estimate through server audio start. Compare `final_transcription`, `llm_request_start`, `llm_first_token`, and `tts_first_audio` to locate delays. `llm_response_end` is the end of the generation attempt, including interrupted attempts. `response_output_end` marks the response end passing the server transport. `bot_speech_start` and `bot_speech_end` mark server audio activity, which can span several bursts per reply.

Multi-agent stage times are logged under `room_timing`. In the browser console, `performance.getEntriesByName("noesis-signal-to-audio")` reports time from receiving the identified speech signal to detecting an audio sample for that turn. This is a browser-side estimate, independent of the server clock.

To check barge-in, begin speaking while a reply is audible. Check for `interruption` and the LLM and output transport's `interruption_processed` events, listen for the old reply to stop, and confirm the new turn receives a reply. `response_cancel_requested` marks a Pipecat speculative-response withdrawal if one occurs. `pipeline_cancel` marks session teardown. These logs cannot establish when a browser's audio buffer drained or whether Ollama stopped inference on the server.

### Speech recognition

The default remains English Moonshine `tiny-streaming`. `MOONSHINE_MODEL=base` and `MOONSHINE_MODEL=small-streaming` are supported comparison candidates. They can download model assets at session startup. See [the STT investigation](REFERENCES.md#v015-speech-recognition-investigation) for the comparison plan and limitations.

To test the unavailable-Ollama path, stop the current Noesis process and launch one of these with an unused local port as the Ollama endpoint. If a native `.env` exists, set its endpoint to the same value for this test.

```bash
# Native, with the noesis environment active
OLLAMA_BASE_URL=http://127.0.0.1:1/v1 python bot.py -t webrtc --host 0.0.0.0 --port 7860

# Docker
OLLAMA_BASE_URL=http://127.0.0.1:1/v1 docker compose up --build
```

Connect a fresh session and listen for the spoken unavailable-service message. A reachable Ollama instance with the configured model missing also enters this mode. Reconnect after restoring the endpoint or pulling the model.

## Hackathon submission

- Use the native voice path for the recording. Start Ollama and open the room beforehand. Show one topic, participant responses, one barge-in or pause, and the end-session summary.
- Docker startup without credentials is verified. Disclose the Docker Desktop voice limitation when presenting the project.
- The public repository, YouTube demo of at most 3 minutes, and pitch deck PDF of at most 30 pages and 10 MB are submission deliverables. They are pending. The deck coverage and deadline are listed in [PRODUCT.md](PRODUCT.md).

See [DEVLOG.md](DEVLOG.md) for verification results and remaining work.
