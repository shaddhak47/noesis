# ARCHITECTURE

## Provisional architecture

Browser interface -> Speech recognition -> Conversation engine -> Language model -> Speech synthesis -> Audio playback.

## V0.5 release candidate

- A local perspective registry selects three stable participant identities and topic-specific lenses. The opening still comes from the human transcript. Each contribution uses a separate Ollama request with individual and bounded shared context. The room retains Pipecat's audio sequencing, interruptions, and limit of three AI contributions.
- The voice boundary keeps up to three complete sentences and at most 45 words. Obvious opening fragments elicit a short clarification. Explicit addresses take precedence over contextual inference.
- Participant dispositions survive topic lens selection. Each request receives one speaker-attributed transcript of recent completed turns and any older recent contributions from the selected participant. The latest user request guides the next contribution. Explicit example requests get a concrete-case instruction and a speaker-selection preference when there is no direct address.
- The selector rewards relevant perspectives and gives participants who have yet to speak in the round more opportunity. A model pass, close textual repeat, or unfinished output can end the round before synthesis. A request for one example yields after its reply. The existing turn-end and yield events clear the thinking indicator, and only completed speech enters later prompts.
- The room sends pause, resume, and end controls over RTVI. Pause and end cancel the active round and interrupt playback. Resume waits for a fresh human turn. End returns an extractive recap from completed turns after cancelling pending audio.
- Kokoro still initializes once per WebRTC session. Separate init and first-chunk metrics distinguish setup from synthesis. The configurable audio-context wait defaults to 30 seconds to accommodate slow synthesis; it does not accelerate inference.
- The room assigns local SVG portraits and accent colors by seat while keeping names and roles from the server roster. Responsive CSS presents four square cards, a central microphone control, and a scrollable transcript. The existing client audio detection and RTVI handlers drive the speaking ring and directional canvas.

## V0.4 discussion room

- Pipecat serves the room at `/room/` and the original Playground at `/client/`. The room bundles the same Pipecat JavaScript client and SmallWebRTC transport versions as the installed Playground. It keeps the current `/start` and session-scoped SDP routes. The room has no camera or screen sharing controls.
- The discussion processor publishes generated rosters, attributed turns, thinking, speech boundaries, and yield signals using RTVI server messages. Built-in RTVI speech and interruption events track the human. An AI highlight waits for both a turn-specific server signal after the first audio write and a non-silent sample on the browser's WebRTC audio track.
- Turn records add addressee IDs and an interaction intent. Explicit names and conversational cues determine targets without an extra model request. Ambiguous turns address the group. Selection and the LLM prompts reuse the same metadata. Moonshine yields a final segment after speech, so the live human indicator shows the group while the transcript retains the resolved targets.
- A single aiohttp session serves the roster and contribution requests for each discussion. Moonshine and Kokoro still initialize per WebRTC session. The services own mutable state and the existing model-loading and audio boundaries are preserved. Logs record model initialization, roster, selection, LLM latency, first Kokoro chunk, and first transport audio. The browser reports the duration from receipt of the speech signal to detection of an audio sample.

## V0.2–V0.3 discussion engine

`NOESIS_MODE=multi` is the default. The native pipeline is WebRTC → Moonshine → Silero-backed Pipecat user aggregation → discussion processor → Kokoro → WebRTC output. `NOESIS_MODE=single` uses the preserved V0.1.5 LLM and context aggregators.

- Each session creates a roster from the opening human topic. Ollama returns a schema-constrained JSON object validated by Pydantic. Invalid or unavailable roster inference falls back to evidence, skepticism, and practical lenses anchored to the opening topic.
- Participants share the configured Ollama model and submit independent completion requests with role-specific instructions. Requests include up to eight completed shared turns and three completed contributions from the selected agent, bounded by character limits. The in-memory ledger holds 48 records, with speaker, text, timestamp, topic, and status. Only completed turns enter the prompt.
- The deterministic policy scores direct address, keyword relevance, perspective diversity, opportunity to challenge, and recent appearances. It excludes the immediately preceding agent and logs every candidate's score components. It yields after three completed consecutive AI contributions.
- Kokoro uses one model instance. Pipecat's queued settings frame applies `af_heart`, `am_michael`, or `bf_emma` before synthesis. Transport-ordered markers bracket each contribution. The next request starts after the end marker is emitted and audio has been handed to the transport.
- Pipecat user-start and interruption frames cancel the active round, invalidate its epoch, and preserve normal TTS/WebRTC interruption propagation. Abandoned contributions are recorded as interrupted. The next committed human turn starts a fresh selection. Server transport completion cannot confirm browser playout or provider-side inference cancellation.

## Preserved V0.1.5 single-agent baseline

Browser (Pipecat prebuilt WebRTC UI) -> Moonshine STT (local CPU) -> Conversation context aggregation -> Ollama LLM (configurable endpoint/model) -> Kokoro TTS (local) -> Browser audio playback.

### Runtime behavior

- Transport: Pipecat runner WebRTC (`/client` UI + `/start` and WebRTC offer flow).
- Microphone input: browser capture through WebRTC transport.
- STT: Moonshine local model (`MOONSHINE_MODEL`, default `tiny-streaming`).
- LLM: Ollama OpenAI-compatible endpoint (`OLLAMA_BASE_URL`) with configurable model (`OLLAMA_MODEL`) and a 64-token completion cap. The system prompt asks for short contributions and clarification of ambiguous speech. The opening question is synthesized directly once per connection.
- TTS: Kokoro local synthesis (`KOKORO_VOICE`, `KOKORO_SPEED`).
- Timing: Pipecat observers and processor events log speech boundaries, transcription, generation, synthesis, output, and interruption/cancellation signals per session. The measurements end at server transport and do not include browser playout.
- Transcript/history: the logging processor sits before the LLM, so normal assistant text bypasses it. User transcriptions go to server logs. The normal path has separate in-memory LLM context.
- Degraded mode: each new voice session checks Ollama's `/api/tags` for reachability and the configured model. If either check fails, the session queues a spoken setup message. Both paths initialize local speech services and may download assets on first use.

## Future conversation engine responsibilities

- Topic switching and participant changes within a session
- Conversation adaptation

## Approval status

- Approved for V0.1.4:
	- Pipecat maintained voice infrastructure.
	- Existing local Ollama model for LLM.
	- Local-first speech recognition and synthesis.
- Still pending for later milestones:
	- Final multilingual strategy and adaptive vocal policy.
	- Long-term frontend architecture beyond baseline Pipecat prebuilt UI.

## Architecture principles

- Reuse existing voice infrastructure wherever practical.
- Build custom logic primarily for Noesis-specific behavior.
- Keep external providers replaceable.
- Maintain a working product at every milestone.
- Establish a functional baseline before conducting research experiments.
- Ensure Docker startup without credentials.

## Architectural decisions and rationale

| Decision | Rationale | Status |
| --- | --- | --- |
| Provisional high-level pipeline as documented above | Establishes a baseline architecture for milestone planning without locking implementation details | Provisional |
| Reuse Pipecat runner WebRTC baseline for V0.1 | Minimizes custom infrastructure and accelerates working voice prototype delivery | Implemented |
| Use Moonshine STT and Kokoro TTS for local-first speech | Avoids paid speech APIs and keeps CPU-friendly baseline behavior | Implemented |
| Use Ollama endpoint and model via environment variables | Keeps model/provider endpoint replaceable and avoids hardcoded host IPs | Implemented |
| Keep service-availability degraded mode instead of hard-failing | Meets credential-independent startup and unavailable-service messaging requirement | Implemented |
| Score speakers and serialize contributions around transport output | Bounds inference work and gives human interruptions priority | Implemented for V0.2–V0.3 |
