# DEVLOG

## V0.1.1 - Environment setup

- Date: 2026-11-28
- Development stage: V0.1.1
- Objective: Establish and verify baseline development environment for Noesis.
- Decisions:
  - Keep repository initialized on `main`.
  - Track toolchain versions before implementation.
  - Use Conda environment strategy with isolated `noesis` Python 3.12 target.
- Files changed:
  - None tracked in this stage within the repository.
- Tests performed:
  - Verified workspace path.
  - Verified git repository root and branch.
  - Verified Docker and Docker Compose versions.
  - Verified Node.js and npm versions.
  - Verified base Python version.
  - Executed Docker hello-world successfully.
- Observed results:
  - Operating system: Ubuntu 24.04 under WSL2
  - Git repository initialized on `main`
  - Docker 29.6.1
  - Docker Compose v5.3.0
  - Docker hello-world executed successfully
  - Node.js v24.11.1
  - npm 11.6.2
  - Base Python 3.13.9
  - Python 3.12 isolated environment: pending verification
- Known limitations:
  - Python 3.12 isolated environment activation and verification remains pending.
- Next proposed action:
  - Verify and activate Python 3.12 via the `noesis` Conda environment for project tasks.

## V0.1.2 - Documentation creation

- Date: 2026-11-28
- Development stage: V0.1.2
- Objective: Establish project foundation documentation without implementing application code.
- Decisions:
  - Capture mandatory engineering guardrails in `AGENTS.md`.
  - Capture product definition, user journey, feature set, and hackathon constraints in `PRODUCT.md`.
  - Create a pending-only reference registry in `REFERENCES.md` with no fabricated findings.
  - Record provisional architecture and open approval items in `ARCHITECTURE.md`.
  - Log setup and documentation milestones in `DEVLOG.md`.
- Files changed:
  - AGENTS.md
  - PRODUCT.md
  - REFERENCES.md
  - ARCHITECTURE.md
  - DEVLOG.md
- Tests performed:
  - Verified all five files exist at repository root.
- Observed results:
  - Documentation foundation for V0.1.2 created successfully.
- Known limitations:
  - No technology stack has been selected.
  - No implementation code has been added.
  - References remain uninspected by design.
- Next proposed action:
  - Begin reference inspection pass and map reuse candidates to feature inventory (requires approval).

## V0.1.3 - Reference implementation investigation

- Date: 2026-11-28
- Development stage: V0.1.3
- Objective: Identify the simplest reusable implementation path for Noesis V0.1 single-agent browser voice interaction.
- Decisions:
  - Completed code-level inspection (not README-only) of three target repositories.
  - Treat `pipecat-quickstart` as a strong baseline reference but note archive status.
  - Keep final framework decision pending human approval.
- Files changed:
  - REFERENCES.md
  - DEVLOG.md
- Tests performed:
  - Shallow-cloned target repositories into `/tmp/noesis-references`.
  - Captured inspected commits for provenance.
  - Inspected source code, manifests, and configuration files for entry points, providers, credentials, transport mechanics, interruption handling, and extensibility patterns.
  - Verified no external repository code was executed or modified.
- Observed results:
  - Pipecat quickstart provides the smallest browser voice baseline code path.
  - Pipecat framework provides stronger long-term extensibility and built-in runner transport surface.
  - LiveKit examples provide clear interruption and agent-transfer patterns but repository is marked legacy/unmaintained in its own README.
  - Root license file for `python-agents-examples` was not found in inspected tree and needs explicit confirmation before direct reuse.
- Known limitations:
  - Investigation was time-boxed and focused on the three requested repositories only.
  - No runtime execution or benchmarking was performed in this stage.
  - Final architecture and provider choices remain unapproved.
- Next proposed action:
  - With approval, scaffold V0.1 around Pipecat runner + WebRTC baseline and implement explicit no-credential startup behavior plus placeholder messaging for unavailable providers.

## V0.1.4 - Local-first voice baseline and verification

- Date: 2026-11-30
- Objective: Resume the existing single-agent baseline, reproduce startup, and verify an audio turn.
- Implementation inherited: Pipecat WebRTC runner and prebuilt client, English Moonshine STT, Silero VAD and in-memory turn context on the Ollama path, Kokoro TTS, user transcript logging, startup settings, and a spoken fallback when Ollama is unreachable. The single Python entry point has native and Compose launches.
- Evidence at handoff: The previous agent reported native and Docker startup. The workspace had no V0.1.4 dev log, staged files, commits, test suite, or retained Noesis Compose logs at inspection time. A cached Docker build was available.
- Files updated in this verification pass: README.md, ARCHITECTURE.md, REFERENCES.md, and DEVLOG.md. The application and manifests were preserved.

### Verified in this session

- Native Conda environment reported Python 3.12.16 and Pipecat 1.17.0. `python -m pip check` found no broken requirements, and the runner CLI loaded.
- Native and Docker each returned HTTP 200 for `GET /client/` and `POST /start`. Compose config and startup used the defaults without a `.env` file. The Docker build reused cached layers.
- From WSL, Ollama was unreachable at localhost. The Windows host gateway responded and listed `llama3.2:3b`.
- Native headless WebRTC peer connected and received non-silent greeting audio. A synthetic spoken question was recognized as “Why does the moon have phases?” Ollama generated an answer from the turn context, Kokoro synthesized it, and the peer received non-silent audio after the question.
- The native unreachable-endpoint test logged the failed Ollama check, selected the fallback, synthesized the configured message, and delivered non-silent WebRTC audio.
- In both native branches, Kokoro logged a nonfatal “completed with no audio” error before later emitting audio. This occurred during initial synthesis.
- The Docker voice probe returned HTTP 200 for `POST /api/offer` and initialized the speech services. The container's health check to the explicit Windows gateway timed out. The host-side peer failed to establish its media connection and received no audio before the probe timed out. The Compose service was stopped after testing.

### Remaining V0.1 work

- Run the manual browser microphone and speaker test with a real device and verify a context-dependent follow-up.
- Diagnose Docker WebRTC ICE connectivity and verify an Ollama endpoint reachable from the container. Repeat the Docker voice test after resolving both.
- Investigate the Kokoro audio-context timeout during initial synthesis.
- Complete assistant transcript logging if turn logging is required. The current processor sees upstream user transcriptions but is placed before regular assistant text is generated.
- The Ollama health check looks only at the HTTP status from `/api/tags`. Missing-model and mid-session Ollama failures lack an equivalent fallback. The degraded branch queues an on-connect message and lacks the Silero VAD wiring used by the normal branch, so its per-utterance fallback still needs work.

## V0.1.5 - Human validation and conversational baseline

- Date: 2026-11-30
- Scope: Time-boxed single-agent prompt, timing, and STT investigation. Updated `bot.py`, README.md, ARCHITECTURE.md, REFERENCES.md, and DEVLOG.md. The dependency and Compose manifests were preserved.

### Human observations before the changes

- Browser microphone capture, speech recognition, contextual replies, and spoken audio worked. Conversation memory worked across follow-ups. Interruption events were emitted, with complete cancellation still to verify.
- Reported delays were approximately 11–16 seconds. One assistant speaking turn lasted approximately 55 seconds.
- Moonshine recognized “AI” as “I,” “I disagree” as “Hide is a Greek,” and “Creativity existed before technology” as “Create a video existing for technology.” Recognition errors carried into the discussion.
- Docker startup worked. Docker voice remained unresolved.

### Changes and measurements

- Replaced the model-generated greeting with a fixed one-time opening question. The system prompt requests a 20–40 word contribution, usually one or two sentences, with constructive challenge, qualified uncertainty, and a clarifying question for ambiguous speech. Ollama receives a 64-token completion cap.
- Added session timing via Pipecat observers and processor callbacks. The logs record VAD confirmation, final Moonshine transcription, LLM request and first text, first TTS audio, LLM and output end, transport speaking boundaries, and interruption/cancellation signals.
- Native headless WebRTC replayed two synthetic English utterances on the existing local stack. The final run recognized both, returned audio, and logged the follow-up's response passing through the output transport. Timings below are server-side and rounded. The first response was interrupted during playback.

| Measurement | First turn | Follow-up |
| --- | ---: | ---: |
| VAD confirmation to transcription | 0.56 s | 0.53 s |
| Transcription to LLM request | 0.01 s | 0.14 s |
| LLM request to first text | 0.33 s | 0.45 s |
| LLM response end to first TTS audio | 8.38 s | 7.03 s |
| Estimated user silence to bot speech start | 12.37 s | 11.24 s |
| Completion tokens | 36 | 35 |

- The follow-up audio spanned about 12.01 s at the server transport. A separate probe measured 16.01 s from estimated user silence to the first reply's speech start. These synthetic samples and the earlier human observations use different test conditions. No speedup is established. Kokoro still logged a nonfatal no-audio timeout before emitting audio.
- The native unreachable-Ollama probe received fallback audio, and the timing observer logged audio start and pipeline teardown. Python syntax, installed dependency consistency, and Compose configuration checks passed.
- Playback barge-in was verified at the server transport. It reported speech stop about 4 ms after the pipeline interruption signal, handled the interruption, and delivered the following reply. The 4 ms interval excludes speech detection and browser buffering.
- A separate interruption during generation ended the local LLM response attempt about 12 ms after the interruption signal. Kokoro attempted to synthesize the partial reply, but the transport logged no new bot speech before the follow-up response. This verifies the local interruption path for the sample. Ollama-side inference cancellation and browser buffer behavior were outside these measurements.
- Replies in the final playback probe were one sentence each, about 30 words. A separate probe contained an incorrect explanation of lunar phases. The prompt and cap constrain length but do not ensure factual accuracy or reliable clarification.
- A text-only Ollama check used the reported “Hide is a Greek” transcription after an exchange about AI creativity. The model asked a clarifying question and stopped after 26 tokens, but proposed an interpretation of “hide” instead of asking for the garbled phrase to be repeated.

### STT and remaining validation

- Retained English Moonshine `tiny-streaming`. Inspected the installed model catalog and the optional Pipecat Faster Whisper integration. Moonshine `base` and `small-streaming`, and Faster Whisper `tiny.en` and `base.en`, are comparison candidates. No Indian-English accuracy result was obtained, and no new model was installed or downloaded. See [REFERENCES.md](REFERENCES.md#v015-speech-recognition-investigation).
- Repeat the post-change check with a real browser and Indian-English speech. Docker voice connectivity and provider-side cancellation remain open.

## V0.1.5 - Browser regression reported by the human tester

- Context retention worked and replies were substantially shorter.
- Response delays were 19.060, 7.079, 6.587, and 11.049 seconds across four turns, for a reported mean of 10.9 seconds.
- In one observed case, `botStoppedSpeaking` followed `userStartedSpeaking` within 6 ms.
- Recognition errors persisted. Kokoro still logged nonfatal “TTS context completed with no audio” errors followed by successful speech.
- The initial Ollama availability failure recovered after reconnecting.

## V0.2–V0.3 - Multi-agent intellectual discussion

- Date: 2026-11-30
- Added a session-local discussion processor that creates a validated three-participant roster from the opening topic. Each selected participant submits its own request to the existing Ollama `llama3.2:3b` model. Its prompt includes the participant's role, shared completed turns, and its own recent contributions.
- Added a bounded ledger, explainable speaker scoring, queued Kokoro voice changes, and a maximum of three consecutive AI contributions. A playback end marker advances the round. New human speech cancels the pending round and propagates Pipecat's transport interruption.
- Retained `NOESIS_MODE=single` and the unavailable-Ollama branch. Kept the prebuilt frontend and existing Python dependencies.

### Runtime verification

- A native headless WebRTC probe introduced free public transit. Ollama returned an urban planner, an economist, and a transportation engineer. The engineer discussed fare collection and contracts, the economist challenged the financial implications, and the engineer proposed other funding sources. Three separately requested contributions reached the transport, then the engine yielded while the human source remained silent.
- A second native probe asked about a classroom smartphone ban. The generated roster changed to pro-ban, pro-permit, and neutral roles. Separate requests used progressively longer shared context. Kokoro logged the applied voice at synthesis for each speaker, using `af_heart`, `am_michael`, and `bf_emma`. All three contributions delivered audio and the round yielded.
- Both probes began a new utterance over a later reply. The interrupted contributions were marked accordingly, and each new human turn received a completed reply. Moonshine misrecognized “Wait” as “Wake” in the classroom probe, but retained the question about a phone locker.
- Compose built the image and served HTTP 200 for `GET /client/` and `POST /start` without a `.env` file or API keys. The isolated verification container was removed afterward.
- On the final code, the native `NOESIS_MODE=single` probe connected through WebRTC, received the greeting, submitted synthetic speech, and received reply audio.
- Three focused tests passed for roster validation, deterministic fallback and direct address, shared history and the three-turn cap, and suppression of a stale reply after cancellation.

### Limitations

- The opening roster request adds one full inference before the first contribution. Contributions also wait for server transport completion before the next inference. The existing Kokoro no-audio timeout still appeared before recovery in headless tests.
- Estimated user silence to first partner speech was 36.28 s for the transit opening and 34.70 s for the classroom opening in these synthetic runs. These are individual server-side observations, with roster generation included.
- The roster is scoped to the first topic on each connection. There is no automatic topic reset, custom roster UI, or disk persistence.
- Docker WebRTC and container-to-host Ollama connectivity remain unresolved. Server playback completion and local request cancellation do not prove browser buffer drain or Ollama-side inference cancellation. Browser microphone behavior for the new multi-agent mode still needs human validation.

## V0.4 - Addressee-aware discussion room

- The preceding browser test reported about 30–51 seconds to respond, with displayed Kokoro TTFB of 14.92 s and Moonshine TTFB of 0.98 s.
- Added a four-seat room at `/room/` alongside the Pipecat Playground at `/client/`. The room uses the pinned Pipecat browser client and SmallWebRTC transport for the existing media session. Camera and screen-share controls are outside the room UI.
- The discussion ledger now tracks speaker, addressee IDs, interaction intent, turn ID, and status. Deterministic addressing handles explicit names, multiple names, group cues, and reliable context. The speaker policy and participant prompts use the same metadata.
- RTVI relays the roster, thinking, attributed transcript, and speech lifecycle. The browser gates AI highlights and arrows on the remote audio signal. Server interruption and WebRTC disconnect clear obsolete cues. Moonshine supplies final speech segments, so automatic human targets are available in the transcript after speech.
- Kept per-session speech models and the existing playback ordering. Reused one Ollama HTTP session per discussion. Added stage timing for speech-model startup, roster, selection, generation, synthesis, first audio sent, and browser-detected audio.

### Verification

- Four Python tests passed, including direct, multiple, group, and contextual addressing and the existing fallback, turn-cap, and cancellation checks.
- Headless Chromium with synthetic microphone input joined the room, toggled the microphone, and verified four square cards at desktop and mobile widths. The real Ollama roster for the recognized traffic topic contained Lena, Kai, and Ava. Chromium detected Lena's group-directed audio, then rendered the targeted Kai-to-Lena canvas connection and attributed both turns. The probe interrupted Kai and displayed the new group-directed human turn. Moonshine transcribed “riders” as “writers” in that follow-up.
- A repeat Chromium probe passed the full sequence, including connecting three recipients during human speech, clearing Kai's previous highlight, marking the interrupted transcript, and clearing all activity when leaving. No uncaught browser errors were recorded.
- The credential-free Compose test returned HTTP 200 for `/room/`, its JavaScript bundle, `/client/`, and `POST /start`. The isolated container was removed afterward.
- The preserved native single-agent path received synthetic microphone input and returned non-silent reply audio through WebRTC.

### Timing and limitations

- In the Chromium traffic probe, speech-model initialization took 3.69 s, roster generation 35.15 s, the first speaker selection 0.4 ms, the first LLM contribution 8.19 s, and the first Kokoro chunk 11.81 s. Pipecat measured 53.42 s from estimated human silence to server speech start. Chromium detected samples around 0.93 s and 1.63 s after receiving the first two identified speech signals. Another run took 72.71 s from estimated silence to first server speech. These are individual runs with synthetic input, not evidence of a speedup.
- Kokoro still logged context timeouts, and one post-barge-in contribution in the traffic probe had no delivered audio. Moonshine can truncate or misrecognize input. The room shows a human turn as group-directed during live speech, then resolves explicit addresses on the final transcript.
- A real-device browser check and Docker voice connectivity remain open. Compose startup and room asset delivery were verified independently of media.

## V0.5 - English MVP release candidate

- The local topic registry replaces full persona generation. Agents retain separate inference calls and individual contexts. The voice boundary drops unfinished sentences, and obvious opening fragments prompt clarification. Explicit named addresses take priority over contextual inference.
- The room preserves the botanical palette and adds locally rendered portraits, a speaking ring, distinct connection styles, Pause/Resume, and End session. The recap extracts completed turns and excludes interrupted or pending text. Qualification alone is treated as an answer rather than a disagreement.
- Ollama readiness checks include the configured model. Kokoro initialization is timed separately, and the default audio-context wait is now 30 seconds. No new runtime dependency was added. Repository ignore rules exclude local credentials, caches, and logs.

### Measured performance

One staged probe per version used the same opening prompt, installed Ollama model, Kokoro voice, and fixed TTS text. The first-chunk entries are sequential synthesis trials on each probe's loaded local model.

| Stage | V0.4 | V0.5 |
| --- | ---: | ---: |
| Roster | 19.06 s | 0.48 ms |
| First participant inference | 8.83 s | 21.27 s |
| Kokoro initialization | 2.08 s | 3.81 s |
| Kokoro first chunk, trial 1 | 12.15 s | 7.51 s |
| Kokoro first chunk, trial 2 | 12.67 s | 5.30 s |

- Native Chromium V0.5 runs measured 53.92 s and 26.82 s from estimated user silence to first server speech. The final run logged 5.7 ms for the registry, 13.41 s for LLM inference, and 13.14 s to the first Kokoro chunk. The different runs show latency variability. The roster call was eliminated, but the data does not establish a stable end-to-end improvement.
- Kokoro does CPU inference on a background worker and can take longer than the prior 3-second idle threshold before emitting its first chunk. The standalone thread-count trial was interrupted before producing results, so the runtime keeps upstream thread defaults.

### Verification and blockers

- Eight Python tests passed, covering the turn cap, cancellation, address resolution, topic lenses, sentence trimming, clarification, and completed-only summaries. The frontend build and Compose validation passed.
- Headless Chromium verified 1440×900 and 1280×720 desktop layouts and 390×844 mobile layout. It connected with synthetic microphone audio, transcribed the opening question, rendered the roster, paused and resumed, received the server recap, and disconnected without uncaught browser errors. The live model once gave unverified real-world examples, so the final prompt now requests hypothetical examples unless grounded in the discussion. Generated claims still need judgment.
- A focused Ollama check after that prompt change returned 30 spoken words in two complete sentences with a hypothetical counterexample.
- The final native single-agent regression negotiated WebRTC, transcribed a synthetic question, and received non-silent reply audio.
- Docker Compose with no credentials or `.env` returned HTTP 200 for the room, its bundle, the Playground, and `POST /start`. On Docker Desktop, the host alias and WSL gateway failed Ollama reachability tests. With warm speech assets, SDP returned HTTP 200 and advertised a bridge-only UDP host candidate. ICE stayed in checking and no audio arrived within 22 seconds. A separate host-network trial started Uvicorn inside the container, but its HTTP port remained unreachable from WSL. The temporary test containers were stopped.
- Native WSL is the verified demo path. Docker voice and a physical-microphone regression of V0.5 remain open. The repository has no commits. A public repository, demo video, and pitch deck are still pending.

## 2026-11-30 — V0.5 discussion room visual redesign

- Restyled the existing room in midnight navy and rose with serif headings, a cherry-blossom branch, and four locally illustrated SVG portraits. Seat order supplies the portrait and accent. The server roster still supplies participant names and roles. The deck and portfolio were unavailable in the checkout, so the supplied brief guided the artwork.
- Moved the microphone action to the center of the session controls and kept the topic, pause, end, transcript, and Playground link. The presentation reuses the existing RTVI events, audio detection, cancellation, and canvas renderer. No model, orchestration, or transport changes were made.
- Chromium layout checks verified square seats, independent transcript scrolling, and no horizontal overflow at 1440×900, 1280×720, 390×844, and 320×700. Both desktop sizes fit without page scrolling.
- A focused Chromium fixture using the existing renderer verified one solid targeted connection, three dashed group connections, the speaking ring, matching transcript attribution, and clearing on interruption. The successful native WebRTC run used a synthetic microphone and real Ollama and Kokoro responses. It confirmed that Mira's ring, targeted arrow to the human, and matching transcript color appeared with detected playback. Human speech cleared Mira's state, showed three group recipients, and cancelled her turn. Pause, resume, the server recap, and disconnect also passed with no uncaught browser errors.
- The first live run received the roster and completed two synthesized contributions but missed the active-turn capture window. The second did not detect the synthetic microphone utterance. The third passed with an earlier playback check and the original microphone fixture. A physical microphone and mobile-device audio were outside this pass.
- All eight Python tests, the native frontend build, JavaScript syntax checks, and Compose configuration validation passed. An isolated Compose build with no credential file served the room and both SVG assets with HTTP 200. Docker voice connectivity remains an existing limitation.

## 2026-11-30 — Conversation-quality revision

Human testing reported duplicate arguments, adversarial questioning, convergence, misattribution, missed requests for counterexamples, and participants addressing the user as “Human.”

### Findings and changes

- The shared prompt asked every agent to challenge the last argument, and the selector rewarded challenge-oriented wording. Topic selection also replaced each participant's distinct instructions with a restatement of its topic lens. Dispositions now survive topic selection. Mira looks for causal distinctions, Dev works through cases and analogies, and Leela proposes concrete next steps.
- The prompt previously repeated the latest user turn and recent contributions in several places and used “Human” as a speaker label and target. A single chronological, attributed transcript now includes the latest user turn and completed contributions. A separate instruction prioritizes that request. Opening and inline uses of “Human” or “User” as a form of address are removed from speech.
- A contextual address previously had the same selection weight as an explicit name. A request following an AI question could look like an answer directed to that agent. Explicit named requests still take priority. Group requests for examples favor the case-oriented participant and ask for a concrete outcome before continuing the discussion.
- One option considered was a second model call to judge novelty and attribution. The engine instead compares wording locally before synthesis and uses the same generation request to allow a pass. A pass, near-duplicate, or unusable draft clears the thinking state. A rejected initial draft can give one other lens a chance within the existing three-attempt budget. A request for one example yields after the reply. The voice, UI, interruption, and event paths remain in use.

### Generated transcripts and verification

The baseline used the same local Ollama `llama3.2:3b` model with the old prompts and selector. The exact opening and follow-up were sent directly to the discussion processor. The audio transport was stubbed for this probe, so the quoted lines are actual generated text accepted by the speech boundary.

> **User:** AI is making software engineers less capable because they approve code they do not understand.
>
> **Mira:** I'm not sure I agree, Human. Just because AI approves code doesn't mean the engineer isn't capable, it just means they might need to improve their understanding of the AI's decision-making process.
>
> **User:** Give me a concrete counterexample where using AI actually makes an engineer more capable.
>
> **Mira:** Leela, consider a scenario where a team uses AI-assisted code review to catch syntax errors in a large project.

The baseline changed who approved the code and described what the software catches. It did not explain how an engineer became more capable. An intermediate revision also produced a malformed structured reply and a case without a learning outcome. The final iteration uses plain transcript lines and tells the participant to state what the person learned to do independently when the request is about skill.

The final exact-text replay used live Ollama and a stubbed audio transport.

> **User:** AI is making software engineers less capable because they approve code they do not understand.
>
> **Mira:** Does that not free up time for engineers to focus on more complex, high-level problems?
>
> **Dev:** Consider a scenario where AI-assisted code review enables developers to catch subtle bugs, reducing the likelihood of downstream issues. This could lead to a more reliable and maintainable codebase, rather than simply freeing up time for less complex tasks.
>
> **Leela:** Maybe AI-assisted code review also enables developers to collaborate more effectively with non-technical team members, reducing the need for manual explanations and improving overall code quality.
>
> **User:** Give me a concrete counterexample where using AI actually makes an engineer more capable.
>
> **Dev:** A software engineer uses AI-assisted code review to learn and master the art of debugging complex memory allocation issues, resulting in them becoming proficient in a task they previously struggled with independently.

The replay used four requests across the two rounds. The three speakers brought different points, and Dev named a skill before the second round yielded. Mira still opened with a rhetorical question, the speakers broadly favored AI, and the counterexample did not explain the learning steps. Other runs still confused engineers approving code with AI approving code. Speaker metadata is preserved, while attribution inside generated prose and paraphrases with different wording remain model limitations. No latency improvement is inferred from these replays.

Thirteen unit tests passed, covering topic dispositions, speaker labels, requests for examples, lexical repeats, contrasting positions and extensions, rhetorical normalization, first-draft rejection, the three-turn ceiling, early yield, and cancellation. The frontend built and Compose configuration validated. In a native Chromium trial before the last text-policy adjustments, Moonshine split the synthetic opening into two segments. The engine completed two synthesized turns and yielded on an incomplete draft. The synthetic follow-up emitted speaking events without a committed transcript, and the browser probe timed out waiting for its second round. No physical microphone or Docker voice test was performed for this revision.

The final-code native Chromium smoke passed microphone connection, browser-detected reply audio, the three-turn ceiling, recap, and disconnect with no uncaught browser errors. Moonshine retained only “They do not understand.” in this run. Mira, Dev, and Leela discussed the fragment, so the smoke confirms the voice path but cannot validate conversational quality on the full topic. The exact-text Ollama replay covers that case.

## 2026-11-30 — Public release audit

- The frozen product passed all 13 Python regression tests, the browser build, Compose configuration validation, and Python dependency consistency checks.
- An isolated `docker compose up --build --detach` started with no project `.env` file and no app credential or settings overrides. Only the published port was changed to coexist with the native server. The discussion room, browser assets, and Playground responded over HTTP, and `POST /start` returned a session ID. Docker microphone, media playback, and container-to-Ollama connectivity were outside this startup verification. The earlier Docker voice limitations remain open.
- Removed the local workspace path and Windows gateway address from release material. Reviewed the release files for credential patterns, personal identifiers, and machine-specific settings. Added Git and Docker context exclusions for credential files, environment files, weights, caches, logs, and generated dependencies. The environment example lists all nine app settings with their defaults or a placeholder.
- The README now describes the implemented audio path and limits of the verified release. Third-party package and model licenses are recorded in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). The project license remains a publisher decision.

## Template for future entries

For each future stage, include:

- Date
- Development stage
- Objective
- Decisions
- Files changed
- Tests performed
- Observed results
- Known limitations
- Next proposed action
