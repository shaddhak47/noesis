# REFERENCES

Reference registry for implementation and research investigation.

## Investigation status scale

- pending inspection
- in review
- reviewed

Each entry records its own investigation status.

## V0.1.4 runtime reuse

| Component | Version in the verified native environment | License |
| --- | --- | --- |
| [Pipecat](https://github.com/pipecat-ai/pipecat) | 1.17.0 | BSD-2-Clause |
| [Pipecat prebuilt client](https://github.com/pipecat-ai/pipecat-prebuilt) | 1.5.0 | BSD-2-Clause |
| [Moonshine Voice](https://github.com/moonshine-ai/moonshine) | 0.1.6, English tiny-streaming model | MIT for the installed package |
| [Kokoro ONNX](https://github.com/thewh1teagle/kokoro-onnx) | 0.6.1, model-files-v1.0 assets | MIT for the installed package |
| python-dotenv | 1.1.1 | BSD-3-Clause |
| Ollama model | llama3.2:3b, Q4_K_M, digest starting `a80c4f17acd5` | Llama 3.2 Community License |

The Python versions and package licenses above come from installed distribution metadata or the bundled license file. Noesis composes the upstream runner, client, transport, and service APIs in `bot.py` with its own prompt, endpoint settings, transcript processor, and fallback message.

## V0.1.5 speech recognition investigation

- **Moonshine Voice 0.1.6 with Pipecat 1.17.0.** The installed English catalog lists `tiny-streaming`, `base`, `small-streaming`, `medium-streaming`, and `tiny`. Pipecat recognizes the `base-streaming` name, but the native catalog has no English checkpoint for it. An unavailable architecture may fall back to the catalog default (`medium-streaming`), so avoid using `base-streaming` for comparison. The service uses VAD-segmented inference even with the streaming architecture. Moonshine reports general-English reference WER of 12.00% for Tiny Streaming, 10.07% for Base, and 7.84% for Small Streaming. Those floating-point results provide a reason to test but do not establish Indian-English accuracy or local CPU latency. The English models are MIT licensed. [Moonshine model catalog](https://github.com/moonshine-ai/moonshine/blob/main/docs/models/available-models.md)
- **Faster Whisper 1.2.1 candidate.** Pipecat 1.17.0 already ships a local `WhisperSTTService` behind the `whisper` extra, which declares `faster-whisper~=1.2.1`. It supports CPU INT8 and configurable model IDs. Compare `tiny.en` (39M parameters) and `base.en` (74M) for English speech. The implementation and Whisper weights are MIT licensed. The optional extra would add CTranslate2 and associated runtime dependencies and was left uninstalled. [Faster Whisper 1.2.1](https://github.com/SYSTRAN/faster-whisper/tree/v1.2.1) · [Whisper model sizes and license](https://github.com/openai/whisper)
- **Comparison pending.** Use identical consented Indian-English clips, including the three problem phrases from the human test and several natural follow-ups. Compare exact phrase and key-term retention, word error rate, and VAD confirmation-to-transcript time on the same machine. Run Moonshine Base first using the existing setting, then consider Small Streaming or the optional Whisper comparison. No representative audio samples were available to replay in this stage. No new model assets were downloaded and the default was retained.

V0.1.5 also uses the pinned Pipecat release's `BaseObserver`, `UserBotLatencyObserver`, and processor callbacks. Ollama's existing OpenAI-compatible `max_tokens` request field carries the completion cap. [Ollama compatibility reference](https://docs.ollama.com/api/openai-compatibility)

## Open-source implementation candidates

### V0.5 release investigation

- Reused Pipecat 1.17.0 RTVI client messages and `interrupt_bot` for the new room controls, and its supported Kokoro audio-context timeout. Kokoro ONNX 0.6.1 runs ONNX inference on a background worker. No provider, weights, or runtime dependency changed. [Pipecat](https://github.com/pipecat-ai/pipecat) · [Kokoro ONNX](https://github.com/thewh1teagle/kokoro-onnx)
- Docker Desktop's host alias and host networking are separate connectivity paths. The bridge HTTP publication and the WebRTC UDP candidate also have separate reachability requirements. [Docker Desktop networking](https://docs.docker.com/desktop/features/networking/networking-how-tos/) · [Host network driver](https://docs.docker.com/engine/network/drivers/host/)

### V0.4 room reuse

- The installed Pipecat Playground 1.5.0 third-party notice lists `@pipecat-ai/client-js` 1.16.0 and `@pipecat-ai/small-webrtc-transport` 1.11.2, both BSD-2-Clause. Noesis bundles those pinned SDKs for media capture, session negotiation, RTVI messages, and connection lifecycle. The room's participant and transcript presentation is project code. [Pipecat browser client](https://github.com/pipecat-ai/pipecat-client-web) · [Pipecat browser transports](https://github.com/pipecat-ai/pipecat-client-web-transports)
- Pipecat 1.17.0 adds RTVI to the existing worker. The room reuses `RTVIProcessor.send_server_message` and the transport's audio-write notifications. esbuild 0.21.5 (MIT) is used only during the room build. [Pipecat](https://github.com/pipecat-ai/pipecat) · [esbuild](https://github.com/evanw/esbuild/tree/v0.21.5)

### V0.2–V0.3 implementation reuse

- **Pipecat 1.17.0 (BSD-2-Clause).** Reviewed the checkout's voice-switching example at commit `19956554996ff26b3aeeb50213f24bdd399e66fd` and the installed user aggregator, TTS service, and output transport. The example uses routing between providers. Noesis reuses one Kokoro instance with `TTSUpdateSettingsFrame`, Pipecat's committed user-turn and interruption frames, and the output transport's ordered frame queue. The roster, turn ledger, and speaker score are project code. [Pipecat source](https://github.com/pipecat-ai/pipecat/tree/19956554996ff26b3aeeb50213f24bdd399e66fd)
- **Kokoro ONNX 0.6.1 (MIT package), v1.0 voice assets.** Reused Pipecat's existing adapter and the cached English voices `af_heart`, `am_michael`, and `bf_emma`. The adapter reads the requested voice when starting synthesis. [Kokoro ONNX upstream](https://github.com/thewh1teagle/kokoro-onnx)
- **Ollama and llama3.2:3b.** Reused the existing local model and OpenAI-compatible endpoint. Roster creation sends a JSON schema in `response_format`; each agent contribution is a separate completion request. Pydantic and aiohttp were already installed with Pipecat. No new runtime packages or foundation models were added. [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)

### https://github.com/pipecat-ai/pipecat

- Purpose: Voice and multimodal agent framework with transport abstractions and runnable examples.
- Relevant features:
	- Single-agent STT -> LLM -> TTS browser pipeline via runner and WebRTC.
	- Transport flexibility (webrtc, daily, livekit, telephony, websocket, moq, sip).
	- Turn-taking and interruption controls in turn-management examples.
	- Dynamic voice switching example via tool-driven TTS routing.
- Source files:
	- `examples/getting-started/06-voice-agent.py`
	- `examples/turn-management/turn-management-interruption-config.py`
	- `examples/features/features-switch-voices.py`
	- `src/pipecat/runner/run.py`
	- `src/pipecat/runner/utils.py`
	- `pyproject.toml`
	- `LICENSE`
- License: BSD-2-Clause (`LICENSE`, SPDX headers).
- Version or commit: `19956554996ff26b3aeeb50213f24bdd399e66fd` (shallow clone, 2026-11-28 inspection).
- Reuse opportunities:
	- Reuse the ready-made browser/WebRTC runner flow for V0.1 baseline.
	- Reuse pipeline composition pattern and context aggregation primitives.
	- Reuse turn-management and dynamic voice switching patterns for V0.4 and V0.5.
- Required customisation:
	- Replace default prompts and conversation behavior with Noesis-specific orchestration.
	- Add structured transcript/session summary output and UI affordances.
	- Add graceful no-credential startup behavior for hackathon requirement F21.
- Investigation status: reviewed

### https://github.com/pipecat-ai/pipecat-quickstart

- Purpose: Minimal browser-based single-agent voice assistant starter built on Pipecat.
- Relevant features:
	- Minimal end-to-end voice path using Deepgram STT, OpenAI LLM, Cartesia TTS.
	- Browser connection flow documented at `http://localhost:7860`.
	- Includes Dockerfile and cloud deployment manifest.
	- Repository marked archived in README and points to Pipecat CLI quickstart generation.
- Source files:
	- `bot.py`
	- `README.md`
	- `pyproject.toml`
	- `Dockerfile`
	- `env.example`
	- `pcc-deploy.toml`
- License: SPDX header indicates BSD 2-Clause in `bot.py`; no top-level `LICENSE` file present at inspected commit.
- Version or commit: `65f1caa1ce413aca76619d008cba2a05f3ac4a13` (shallow clone, 2026-11-28 inspection).
- Reuse opportunities:
	- Direct template for V0.1 single-agent voice flow with very low code volume.
	- Good reference for initial project scaffolding and pipeline wiring.
- Required customisation:
	- Replace archived template assumptions with actively maintained setup path.
	- Add robust missing-credential handling and explicit fallback UX.
	- Introduce extension points for multi-agent orchestration from V0.2 onward.
- Investigation status: reviewed

### https://github.com/livekit/agents

- Purpose: pending inspection
- Relevant features: pending inspection
- Source files: pending inspection
- License: pending inspection
- Version or commit: pending inspection
- Reuse opportunities: pending inspection
- Required customisation: pending inspection
- Investigation status: pending inspection

### https://github.com/livekit-examples/python-agents-examples

- Purpose: Collection of LiveKit Python agent examples from basic voice to multi-agent patterns.
- Relevant features:
	- Simple single-agent baseline in `listen_and_respond`.
	- Explicit interruption control in `interrupt_user` using `session.say(..., allow_interruptions=False)`.
	- Dynamic language/session TTS+STT option updates in `changing_language`.
	- Agent swapping pattern for multi-agent evolution in `agent_transfer`.
- Source files:
	- `docs/examples/listen_and_respond/listen_and_respond.py`
	- `docs/examples/listen_and_respond/README.md`
	- `docs/examples/interrupt_user/interrupt_user.py`
	- `docs/examples/changing_language/elevenlabs_change_language.py`
	- `docs/examples/agent_transfer/agent_transfer.py`
	- `README.md`
	- `requirements.txt`
- License: no repository-level `LICENSE` file found in inspected tree; several nested frontend subprojects contain their own `LICENSE` files. Root reuse license requires confirmation from upstream metadata.
- Version or commit: `2d0b212b2dfefd46f32eabfd49b03938f4872048` (shallow clone, 2026-11-28 inspection).
- Reuse opportunities:
	- Strong example set for evolving from single-agent to multi-agent logic.
	- Ready patterns for interruption and multilingual adaptation.
- Required customisation:
	- Add browser UI and backend wiring strategy aligned to Noesis product UX.
	- Constrain dependency surface; current root requirements include broad extras.
	- Verify licensing posture before direct code reuse.
- Investigation status: reviewed

### https://github.com/microsoft/autogen

- Purpose: pending inspection
- Relevant features: pending inspection
- Source files: pending inspection
- License: pending inspection
- Version or commit: pending inspection
- Reuse opportunities: pending inspection
- Required customisation: pending inspection
- Investigation status: pending inspection

### https://github.com/sotopia-lab/sotopia

- Purpose: pending inspection
- Relevant features: pending inspection
- Source files: pending inspection
- License: pending inspection
- Version or commit: pending inspection
- Reuse opportunities: pending inspection
- Required customisation: pending inspection
- Investigation status: pending inspection

### https://github.com/joonspk-research/generative_agents

- Purpose: pending inspection
- Relevant features: pending inspection
- Source files: pending inspection
- License: pending inspection
- Version or commit: pending inspection
- Reuse opportunities: pending inspection
- Required customisation: pending inspection
- Investigation status: pending inspection

## Research references

### https://arxiv.org/abs/2304.03442

- Purpose: pending inspection
- Relevant features: pending inspection
- Source files: pending inspection
- License: pending inspection
- Version or commit: pending inspection
- Reuse opportunities: pending inspection
- Required customisation: pending inspection
- Investigation status: pending inspection

### https://arxiv.org/abs/2503.13657

- Purpose: pending inspection
- Relevant features: pending inspection
- Source files: pending inspection
- License: pending inspection
- Version or commit: pending inspection
- Reuse opportunities: pending inspection
- Required customisation: pending inspection
- Investigation status: pending inspection

### https://arxiv.org/abs/2606.13544

- Purpose: pending inspection
- Relevant features: pending inspection
- Source files: pending inspection
- License: pending inspection
- Version or commit: pending inspection
- Reuse opportunities: pending inspection
- Required customisation: pending inspection
- Investigation status: pending inspection

### https://proceedings.mlr.press/v235/du24e.html

- Purpose: pending inspection
- Relevant features: pending inspection
- Source files: pending inspection
- License: pending inspection
- Version or commit: pending inspection
- Reuse opportunities: pending inspection
- Required customisation: pending inspection
- Investigation status: pending inspection
