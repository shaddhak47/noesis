#!/usr/bin/env python3
"""Noesis local-first single-agent and multi-agent voice application.

This bot reuses Pipecat runner/WebRTC transport and local STT/TTS services.
LLM responses are generated via a configurable Ollama endpoint.
"""

import os
from collections.abc import Callable
from pathlib import Path
from time import perf_counter

import aiohttp
from dotenv import load_dotenv
from loguru import logger

from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    CancelFrame,
    Frame,
    InterruptionFrame,
    LLMFullResponseEndFrame,
    LLMFullResponseStartFrame,
    LLMTextFrame,
    TTSAudioRawFrame,
    TTSSpeakFrame,
    TranscriptionFrame,
    UserTurnResponseCancelFrame,
    VADUserStoppedSpeakingFrame,
)
from pipecat.observers.base_observer import BaseObserver, FramePushed
from pipecat.observers.user_bot_latency_observer import UserBotLatencyObserver
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker, ProcessorUnusablePolicy
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.processors.frameworks.rtvi import RTVIProcessor
from pipecat.runner.types import RunnerArguments
from pipecat.runner.utils import create_transport
from pipecat.services.kokoro.tts import KokoroTTSService
from pipecat.services.moonshine.stt import MoonshineSTTService
from pipecat.services.ollama.llm import OLLamaLLMService
from pipecat.transcriptions.language import Language
from pipecat.transports.base_transport import BaseTransport, TransportParams
from pipecat.workers.runner import WorkerRunner

from discussion import ContributionStartFrame, DiscussionProcessor, OllamaDiscussion

load_dotenv(override=True)

DISCUSSION_PROMPT = (
    "You are Noesis, a participant in a spoken intellectual discussion. "
    "Make one specific contribution to the current argument, normally one or two sentences "
    "and 20–40 words. Speak naturally. Skip greetings, recaps, and stock acknowledgments. "
    "Challenge assumptions constructively and signal uncertainty when warranted. "
    "If the transcript is garbled or a key word could change the meaning, ask one brief "
    "clarifying question before building on it. Leave space for others to respond."
)


def _get_env(name: str, default: str) -> str:
    value = os.getenv(name, default).strip()
    return value or default


def _to_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _to_float(value: str, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _ollama_health_url(base_url: str) -> str:
    normalized = base_url.rstrip("/")
    if normalized.endswith("/v1"):
        normalized = normalized[:-3]
    return f"{normalized}/api/tags"


async def _is_ollama_available(base_url: str, timeout_seconds: float,
                               model: str) -> tuple[bool, str]:
    health_url = _ollama_health_url(base_url)
    timeout = aiohttp.ClientTimeout(total=timeout_seconds)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(health_url) as response:
                if response.status != 200:
                    return False, f"health check returned HTTP {response.status} ({health_url})"
                models = (await response.json()).get("models", [])
                installed = {item.get("name", item.get("model")) for item in models}
                qualified = model if ":" in model.rsplit("/", 1)[-1] else f"{model}:latest"
                if model in installed or qualified in installed:
                    return True, f"reachable with {model} installed ({health_url})"
                return False, f"Ollama reachable but {model} is missing ({health_url})"
    except Exception as exc:
        return False, f"unreachable ({health_url}): {exc}"


class VoiceTimingObserver(BaseObserver):
    """Log Pipecat frame milestones against the session's monotonic clock."""

    def __init__(self, session_id: str | None, stt: MoonshineSTTService):
        super().__init__(observe_every_push=False)
        self._session_id = session_id
        self._stt = stt
        self._first_token_pending = False
        self._first_audio_pending = True  # The greeting is synthesized without an LLM request.

    async def on_push_frame(self, data: FramePushed):
        frame = data.frame
        downstream = data.direction == FrameDirection.DOWNSTREAM
        if isinstance(frame, VADUserStoppedSpeakingFrame):
            if not downstream or frame.broadcast_sibling_id is None:
                self._log("user_speech_end", data, vad_stop_ms=round(frame.stop_secs * 1000))
        elif isinstance(frame, TranscriptionFrame) and data.source is self._stt:
            # Moonshine emits one TranscriptionFrame per completed speech segment.
            self._log("final_transcription", data)
        elif isinstance(frame, LLMFullResponseStartFrame):
            self._first_token_pending = self._first_audio_pending = True
            self._log("llm_request_start", data)
        elif isinstance(frame, ContributionStartFrame):
            self._first_audio_pending = True
        elif isinstance(frame, LLMTextFrame) and frame.text and self._first_token_pending:
            self._first_token_pending = False
            self._log("llm_first_token", data)
        elif isinstance(frame, TTSAudioRawFrame) and frame.audio and self._first_audio_pending:
            self._first_audio_pending = False
            self._log("tts_first_audio", data)
        elif isinstance(frame, LLMFullResponseEndFrame):
            self._log("llm_response_end", data)
        elif isinstance(frame, BotStartedSpeakingFrame) and downstream:
            self._log("bot_speech_start", data)
        elif isinstance(frame, BotStoppedSpeakingFrame) and downstream:
            self._log("bot_speech_end", data)
        elif isinstance(frame, InterruptionFrame) and downstream:
            self._log("interruption", data)
        elif isinstance(frame, UserTurnResponseCancelFrame) and downstream:
            self._log("response_cancel_requested", data)
        elif isinstance(frame, CancelFrame):
            self._log("pipeline_cancel", data)

    async def on_output_frame_pushed(self, processor: FrameProcessor, frame: Frame):
        if isinstance(frame, LLMFullResponseEndFrame):
            self._log_at("response_output_end", processor, processor.get_clock().get_time())

    async def on_interruption_processed(self, processor: FrameProcessor, frame: Frame):
        if isinstance(frame, InterruptionFrame):
            self._log_at("interruption_processed", processor, processor.get_clock().get_time())

    def _log(self, event: str, data: FramePushed, **details):
        self._log_at(event, data.source, data.timestamp, **details)

    def _log_at(self, event: str, source: FrameProcessor, timestamp: int, **details):
        extra = " ".join(f"{key}={value}" for key, value in details.items())
        logger.info(
            f"voice_timing session={self._session_id} event={event} "
            f"pipeline_ms={timestamp / 1_000_000:.1f} source={source.name}"
            + (f" {extra}" if extra else "")
        )


class TranscriptLogger(FrameProcessor):
    """Collects basic transcript/history and logs it for local debugging."""

    def __init__(self) -> None:
        super().__init__()
        self._history: list[str] = []

    @property
    def history(self) -> list[str]:
        return self._history

    def _append(self, role: str, text: str) -> None:
        line = f"{role}: {text}"
        self._history.append(line)
        if len(self._history) > 200:
            self._history.pop(0)

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)

        if isinstance(frame, TranscriptionFrame) and frame.text.strip():
            self._append("user", frame.text.strip())
            logger.info(f"Transcript user: {frame.text.strip()}")
        elif isinstance(frame, LLMTextFrame) and frame.text.strip():
            self._append("assistant", frame.text.strip())
            logger.info(f"Transcript assistant: {frame.text.strip()}")

        await self.push_frame(frame, direction)


class OllamaUnavailableResponder(FrameProcessor):
    """Emits spoken fallback guidance when Ollama is unavailable."""

    def __init__(self, message: str, transcript: TranscriptLogger) -> None:
        super().__init__()
        self._message = message
        self._transcript = transcript

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)

        if isinstance(frame, TranscriptionFrame) and frame.text.strip():
            self._transcript.history.append(f"assistant: {self._message}")
            await self.push_frame(TTSSpeakFrame(self._message), FrameDirection.DOWNSTREAM)

        await self.push_frame(frame, direction)


# We use lambdas to defer transport parameter creation until the selected transport is known.
transport_params: dict[str, Callable[[], object]] = {
    "webrtc": lambda: TransportParams(
        audio_in_enabled=True,
        audio_out_enabled=True,
    ),
}


async def run_bot(transport: BaseTransport, runner_args: RunnerArguments) -> None:
    mode = _get_env("NOESIS_MODE", "multi").lower()
    if mode not in {"multi", "single"}:
        raise ValueError("NOESIS_MODE must be multi or single")
    logger.info("Starting Noesis voice bot mode={}", mode)

    ollama_base_url = _get_env("OLLAMA_BASE_URL", "http://localhost:11434/v1")
    ollama_model = _get_env("OLLAMA_MODEL", "llama3.2:3b")
    stt_model = _get_env("MOONSHINE_MODEL", "tiny-streaming")
    tts_voice = _get_env("KOKORO_VOICE", "af_heart")
    tts_speed = _to_float(_get_env("KOKORO_SPEED", "1.0"), 1.0)
    check_timeout = _to_float(_get_env("OLLAMA_HEALTHCHECK_TIMEOUT_SECONDS", "3.0"), 3.0)

    unavailable_message = _get_env(
        "UNAVAILABLE_MESSAGE",
        "Noesis needs Ollama running with the configured model. Check the server and reconnect.",
    )

    transcript = TranscriptLogger()
    setup_started = perf_counter()

    stt = MoonshineSTTService(
        settings=MoonshineSTTService.Settings(
            model=stt_model,
            language=Language.EN,
        )
    )

    kokoro_started = perf_counter()
    tts = KokoroTTSService(
        settings=KokoroTTSService.Settings(
            voice=tts_voice,
            language=Language.EN,
            speed=tts_speed,
        ),
        stop_frame_timeout_s=_to_float(_get_env("KOKORO_AUDIO_TIMEOUT_SECONDS", "30"), 30.0),
    )
    logger.info("room_timing session={} event=kokoro_init elapsed_ms={:.1f}",
                runner_args.session_id, (perf_counter() - kokoro_started) * 1000)
    logger.info("room_timing session={} event=speech_models_init elapsed_ms={:.1f}",
                runner_args.session_id, (perf_counter() - setup_started) * 1000)

    ollama_available, ollama_status = await _is_ollama_available(
        ollama_base_url, check_timeout, ollama_model,
    )
    logger.info(f"Ollama status: {ollama_status}")
    session_id = runner_args.session_id
    timing = VoiceTimingObserver(session_id, stt)
    rtvi = RTVIProcessor()

    @rtvi.event_handler("on_client_ready")
    async def announce_room(client_rtvi):
        await client_rtvi.send_server_message({
            "room_event": "session", "mode": mode if ollama_available else "unavailable"
        })

    if ollama_available:
        user_aggregator, assistant_aggregator = LLMContextAggregatorPair(
            LLMContext(),
            user_params=LLMUserAggregatorParams(vad_analyzer=SileroVADAnalyzer()),
        )
        output = transport.output()
        output.add_event_handler("on_after_push_frame", timing.on_output_frame_pushed)
        output.add_event_handler("on_after_process_frame", timing.on_interruption_processed)
        if mode == "multi":
            llm = DiscussionProcessor(
                OllamaDiscussion(ollama_base_url, ollama_model), tts, session_id,
                publish=rtvi.send_server_message,
            )
            output.add_event_handler("on_after_push_frame", llm.on_output_frame)
            tts.add_event_handler("on_before_process_frame", llm.on_tts_frame)
            tts.add_event_handler("on_after_push_frame", llm.on_tts_output)

            @rtvi.event_handler("on_client_message")
            async def room_control(client_rtvi, message):
                if message.type == "noesis-room" and isinstance(message.data, dict):
                    await llm.control(message.data.get("action"), client_rtvi.interrupt_bot)
        else:
            llm = OLLamaLLMService(
                base_url=ollama_base_url,
                settings=OLLamaLLMService.Settings(
                    model=ollama_model,
                    system_instruction=DISCUSSION_PROMPT,
                    max_tokens=64,
                ),
            )
            llm.add_event_handler("on_after_process_frame", timing.on_interruption_processed)

        pipeline = Pipeline(
            [
                transport.input(),
                stt,
                transcript,
                user_aggregator,
                llm,
                tts,
                output,
                *([assistant_aggregator] if mode == "single" else []),
            ]
        )

        latency = UserBotLatencyObserver()

        @latency.event_handler("on_latency_measured")
        async def on_latency_measured(observer, seconds):
            logger.info(
                f"voice_timing session={session_id} event=user_to_bot_speech elapsed_ms={seconds * 1000:.1f}"
            )

        worker = PipelineWorker(
            pipeline,
            params=PipelineParams(
                enable_metrics=True,
                enable_usage_metrics=True,
            ),
            idle_timeout_secs=runner_args.pipeline_idle_timeout_secs,
            processor_unusable_policy=ProcessorUnusablePolicy.END,
            observers=[timing, latency],
            rtvi_processor=rtvi,
        )

        runner = WorkerRunner(handle_sigint=runner_args.handle_sigint)
        await runner.add_workers(worker)

        @transport.event_handler("on_client_connected")
        async def on_client_connected(transport_obj, client):
            logger.info("Client connected")
            await worker.queue_frames(
                [TTSSpeakFrame("What idea would you like to discuss?", append_to_context=False)]
            )

        @transport.event_handler("on_client_disconnected")
        async def on_client_disconnected(transport_obj, client):
            logger.info("Client disconnected")
            await runner.cancel()

        await runner.run()
        return

    fallback = OllamaUnavailableResponder(unavailable_message, transcript)
    pipeline = Pipeline(
        [
            transport.input(),
            stt,
            transcript,
            fallback,
            tts,
            transport.output(),
        ]
    )

    worker = PipelineWorker(
        pipeline,
        params=PipelineParams(
            enable_metrics=True,
            enable_usage_metrics=False,
        ),
        idle_timeout_secs=runner_args.pipeline_idle_timeout_secs,
        processor_unusable_policy=ProcessorUnusablePolicy.END,
        observers=[timing],
        rtvi_processor=rtvi,
    )

    runner = WorkerRunner(handle_sigint=runner_args.handle_sigint)
    await runner.add_workers(worker)

    @transport.event_handler("on_client_connected")
    async def on_client_connected(transport_obj, client):
        logger.warning("Client connected while Ollama is unavailable")
        await worker.queue_frames([TTSSpeakFrame(unavailable_message)])

    @transport.event_handler("on_client_disconnected")
    async def on_client_disconnected(transport_obj, client):
        logger.info("Client disconnected")
        await runner.cancel()

    await runner.run()


async def bot(runner_args: RunnerArguments) -> None:
    """Main bot entry point compatible with Pipecat runner."""
    transport = await create_transport(runner_args, transport_params)
    await run_bot(transport, runner_args)


if __name__ == "__main__":
    from fastapi.responses import PlainTextResponse
    from fastapi.staticfiles import StaticFiles
    from pipecat.runner.run import app, main

    room_assets = Path(__file__).with_name("room") / "dist"
    if (room_assets / "app.js").is_file():
        app.mount("/room", StaticFiles(directory=room_assets, html=True), name="room")
    else:
        @app.get("/room/", include_in_schema=False)
        async def room_needs_build():
            return PlainTextResponse("Build the Noesis room with npm --prefix room ci and npm --prefix room run build.", 503)
    # Expected launch: python bot.py -t webrtc --host 0.0.0.0 --port 7860
    main()
