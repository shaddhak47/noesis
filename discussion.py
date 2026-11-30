"""Per-session discussion state, speaker selection, and Pipecat integration."""

import asyncio
import re
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from difflib import SequenceMatcher
from time import perf_counter
from typing import Annotated, Literal

import aiohttp
from loguru import logger
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from pipecat.frames.frames import (
    CancelFrame,
    DataFrame,
    EndFrame,
    InterruptionFrame,
    LLMContextFrame,
    LLMContextUserTurnFrame,
    TTSAudioRawFrame,
    TTSSpeakFrame,
    TTSUpdateSettingsFrame,
    UserStartedSpeakingFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.services.kokoro.tts import KokoroTTSService

VOICES = ("af_heart", "am_michael", "bf_emma")
MAX_AI_TURNS = 3
PLAYBACK_TIMEOUT = 60
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ParticipantSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ShortText = Field(max_length=40)
    role: ShortText = Field(max_length=80)
    perspective: ShortText = Field(max_length=180)
    instructions: ShortText = Field(max_length=200)
    focus: list[ShortText] = Field(min_length=2, max_length=5)


class Roster(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topic: ShortText = Field(max_length=160)
    participants: list[ParticipantSpec] = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def distinct_participants(self):
        for field in ("name", "role", "perspective"):
            values = {getattr(person, field).casefold() for person in self.participants}
            if len(values) != 3:
                raise ValueError(f"Participant {field} values must be distinct")
        if any(len(term) > 40 for person in self.participants for term in person.focus):
            raise ValueError("Focus terms must be at most 40 characters")
        return self


@dataclass
class Turn:
    id: int
    speaker_id: str
    utterance: str
    timestamp: str
    topic: str
    status: Literal["pending", "completed", "interrupted", "failed"]
    addressee_ids: tuple[str, ...] = ()
    interaction_intent: str = "introducing"
    explicit_address: bool = False

    def room_data(self):
        return {
            "turn_id": self.id, "speaker_id": self.speaker_id, "utterance": self.utterance,
            "turn_status": self.status, "addressee_ids": self.addressee_ids,
            "interaction_intent": self.interaction_intent, "timestamp": self.timestamp,
        }


@dataclass
class Participant:
    id: str
    spec: ParticipantSpec
    voice: str
    history: deque[Turn]


@dataclass
class ContributionStartFrame(DataFrame):
    turn_id: int


@dataclass
class ParticipantSpeakFrame(TTSSpeakFrame):
    turn_id: int = 0


@dataclass
class ContributionEndFrame(DataFrame):
    """Ordered after synthesis and audio writes for one contribution."""

    turn_id: int


# Lenses are conversational roles. Their domain and prompt focus come from the topic.
PERSPECTIVES = (
    ("Mira", "Evidence analyst", "Look for causes and useful comparisons.",
     "Patient and precise. Trace a missing causal step or separate two plausible causes.", ["evidence", "cause", "data"]),
    ("Dev", "Counterexample thinker", "Explore where a claim holds and where it breaks.",
     "Curious and even-handed. Tell a short story or analogy and say what it demonstrates.", ["assumption", "risk", "exception"]),
    ("Leela", "Practical synthesist", "Connect ideas to decisions and trade-offs.",
     "Warm and pragmatic. Offer a small, actionable change someone could try tomorrow.", ["tradeoff", "impact", "practice"]),
)
TOPIC_LENSES = {
    "transport": ({"traffic", "transit", "transport", "bus", "buses", "rail"}, (
        ("Mobility evidence", "Compare reliability, ridership, and access.", ["traffic", "transit", "ridership"]),
        ("Public budget scrutiny", "Explore who pays under different funding designs.", ["fare", "cost", "funding"]),
        ("Rider experience", "Test the idea against a specific journey.", ["access", "riders", "service"]),
    )),
    "learning": ({"school", "schools", "classroom", "student", "students", "education", "learning"}, (
        ("Learning evidence", "Distinguish completing a task from learning it.", ["learning", "evidence", "classroom"]),
        ("Equity and access", "Check who benefits and who might be excluded.", ["access", "students", "equity"]),
        ("Classroom practice", "Propose a workable classroom experiment.", ["school", "classroom", "practice"]),
    )),
    "technology": ({"ai", "technology", "automation", "privacy", "algorithm", "robot"}, (
        ("Technology evidence", "Separate what a tool does from what its users decide or learn.", ["ai", "technology", "evidence"]),
        ("Risk and ethics", "Use a case where a design or habit changes the outcome.", ["privacy", "risk", "automation"]),
        ("Human adoption", "Turn an insight into a change in how someone uses the technology.", ["people", "adoption", "practice"]),
    )),
}


def perspective_roster(opening: str) -> Roster:
    topic = opening[:160].strip()
    terms = words(topic)
    keywords, lenses = max(TOPIC_LENSES.values(), key=lambda item: len(terms & item[0]))
    specs = []
    for index, (name, role, perspective, instructions, focus) in enumerate(PERSPECTIVES):
        if terms & keywords:
            role, perspective, focus = lenses[index]
        specs.append(ParticipantSpec(
            name=name, role=role, perspective=perspective, focus=focus,
            instructions=instructions,
        ))
    return Roster(topic=topic, participants=specs)


def spoken_sentences(reply: str, *, allow_questions: bool = True, speaker_name: str = "") -> str:
    """Keep up to three finished sentences within the voice turn budget."""
    text = " ".join(reply.split()).strip('“”"')
    if text.startswith(("{", "[", "```")):
        return ""
    if speaker_name:
        text = re.sub(rf"^{re.escape(speaker_name)}\s*:\s*", "", text, flags=re.IGNORECASE)
    text, stripped = re.subn(r"^(?:(?:hey|hi|hello)[, ]+)?(?:human|user)\s*[,!:]\s*", "",
                             text, flags=re.IGNORECASE)
    text = re.sub(r",\s+(?:human|user)(?=[,.!?])", "", text, flags=re.IGNORECASE)
    if stripped and text:
        text = text[0].upper() + text[1:]
    kept = []
    count = 0
    start = 0
    for ending in re.finditer(r'[.!?]+[”"]*(?=\s|$)', text):
        sentence = text[start:ending.end()].strip()
        if re.search(r"\b(?:Mr|Ms|Dr|Prof|e\.g|i\.e|etc)\.$", sentence, re.IGNORECASE):
            continue
        start = ending.end()
        if sentence.rstrip('”"').endswith("?"):
            if not allow_questions:
                continue
            hypothesis = re.search(r"(?:^|:\s*|,\s+|\bbut\s+)what if (.+)\?$", sentence,
                                   flags=re.IGNORECASE)
            if hypothesis:
                sentence = f"Maybe {hypothesis[1]}."
            elif re.search(r"\bwhat about\b", sentence, re.IGNORECASE):
                continue
        length = len(sentence.split())
        if (sentence.rstrip('”"').endswith("...")
                or count + length > 45):
            break
        kept.append(sentence)
        count += length
        if len(kept) == 3:
            break
    return " ".join(kept)


def words(text: str) -> set[str]:
    return set(re.findall(r"[\w'-]+", text.casefold()))


def requested_example(text: str) -> str | None:
    text = text.casefold()
    example = re.search(r"\b(counter[ -]?examples?|examples?|instances?)\b", text)
    if example and (
        text.rstrip().endswith("?")
        or re.search(r"\b(give|provide|offer|share|show|name|want|need|looking for|like to hear)\b",
                     text[:example.start()])
        or example.start() == 0
    ):
        return "counterexample" if example.group().startswith("counter") else "example"
    return None


def redundant(reply: str, previous: str) -> bool:
    """Catch close textual repeats without treating shared topic words as agreement."""
    left, right = (re.findall(r"\b\w+\b", text.casefold()) for text in (reply, previous))
    if left == right:
        return True
    # Preserve explicit reversals, even if they otherwise reuse the same wording.
    polarity = {"not", "never", "no", "cannot", "can", "without", "only", "unless"}
    if set(left) & polarity != set(right) & polarity:
        return False
    if min(len(left), len(right)) >= 6 and SequenceMatcher(None, left, right).ratio() >= .84:
        return True
    stop = {"a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "i", "in", "is",
            "it", "of", "on", "or", "that", "the", "their", "they", "this", "to", "we", "with", "you"}
    a, b = set(left) - stop, set(right) - stop
    return min(len(a), len(b)) >= 5 and len(a & b) / len(a | b) >= .85


class DiscussionState:
    def __init__(self):
        self.topic = ""
        self.participants: dict[str, Participant] = {}
        self.turns: deque[Turn] = deque(maxlen=48)
        self._next_turn_id = 0

    def set_roster(self, roster: Roster):
        self.topic = roster.topic
        self.participants = {
            f"agent-{index}": Participant(f"agent-{index}", spec, voice, deque(maxlen=6))
            for index, (spec, voice) in enumerate(zip(roster.participants, VOICES), start=1)
        }

    def add_turn(self, speaker_id: str, utterance: str, status: Literal["pending", "completed"],
                 timestamp: str | None = None) -> Turn:
        self._next_turn_id += 1
        turn = Turn(self._next_turn_id, speaker_id, utterance,
                    timestamp or datetime.now(timezone.utc).isoformat(), self.topic, status)
        self.turns.append(turn)
        if speaker_id in self.participants:
            self.participants[speaker_id].history.append(turn)
        return turn

    def completed(self) -> list[Turn]:
        return [turn for turn in self.turns if turn.status == "completed"]

    def summary(self) -> dict:
        """Extract from completed turns without inferring consensus."""
        history = self.completed()
        human = next((turn for turn in history if turn.speaker_id == "human"), None)
        def attributed(turn):
            person = self.participants.get(turn.speaker_id)
            return f"{person.spec.name if person else 'You'} · {turn.utterance}"

        perspectives = []
        for person in self.participants.values():
            point = next((turn for turn in reversed(history)
                          if turn.speaker_id == person.id and not turn.utterance.endswith("?")), None)
            if point:
                perspectives.append(attributed(point))
        disagreements = [attributed(turn) for turn in history
                         if turn.interaction_intent == "contradicting"][-2:]
        unresolved = [
            turn.utterance for index, turn in enumerate(history)
            if turn.utterance.endswith("?") and not any(
                reply.interaction_intent == "answering"
                and turn.speaker_id in reply.addressee_ids
                and reply.speaker_id != turn.speaker_id
                for reply in history[index + 1:index + 2]
            )
        ][-2:]
        direction = (
            f"Revisit this open question: {unresolved[-1]}" if unresolved else
            "Compare what evidence would change each position." if disagreements else
            "Identify a concrete example that could test a point raised here." if perspectives else ""
        )
        return {
            "central_question": self.topic or (human.utterance if human else ""),
            "key_perspectives": perspectives,
            "major_disagreements": disagreements,
            "unresolved_questions": unresolved,
            "suggested_direction": direction,
        }

    def interpret(self, turn: Turn):
        text = turn.utterance.strip(" \"“”").casefold()
        previous = next((item for item in reversed(self.turns)
                         if item.id < turn.id and item.status == "completed"), None)
        cues = (
            ("contradicting", r"\b(i disagree|i doubt|i don't agree|i'm not convinced|too (?:extreme|simplistic))\b"),
            ("clarifying", r"\b(what do you mean|could you clarify|can you clarify|to clarify|in other words|did you mean|let me clarify)\b"),
            ("agreeing", r"\b(i agree|you're right|you are right|exactly|good point)\b"),
            ("elaborating", r"\b(to build on|building on|in addition|another reason|for example|to add)\b"),
            ("introducing", r"\b(another perspective|different angle|new perspective|alternatively)\b"),
        )
        previous_question = previous and "?" in previous.utterance
        asks_for_example = turn.speaker_id == "human" and requested_example(text) is not None
        is_question = asks_for_example or "?" in text or re.match(r"(what|why|how|should|could|can|would)\b", text)
        default = "questioning" if is_question else (
            "answering" if previous_question else
            "elaborating" if previous else "introducing"
        )
        turn.interaction_intent = next((intent for intent, cue in cues if re.search(cue, text)), default)
        everyone = tuple(key for key in ("human", *self.participants) if key != turn.speaker_id)
        turn.addressee_ids = everyone
        turn.explicit_address = False
        if re.search(r"^(?:hey\s+)?(?:everyone|everybody|all of you|both of you)\b", text):
            return

        aliases = {}
        names = [person.spec.name.casefold().split()[0] for person in self.participants.values()]
        for key, person in self.participants.items():
            name = person.spec.name.casefold()
            first = name.split()[0]
            aliases[name] = key
            if names.count(first) == 1:
                aliases[first] = key
        names_pattern = "|".join(re.escape(name) for name in sorted(aliases, key=len, reverse=True))
        if names_pattern:
            name = rf"(?:{names_pattern})"
            group = rf"{name}(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+){name})*"
            match = re.search(
                rf"^(?:hey\s+)?({group})(?:\s*[,!:]|\s+(?=what|why|how|do|can|would)\b)|"
                rf"\b(?:question for|ask|directed to|respond to|"
                rf"agree with|disagree with|build on|tell|thank|replying to)\s+(?:both\s+)?({group})\b|"
                rf"[,;]\s*({group})(?=\s*[,!:])|\b({group})\s*$",
                text.removesuffix("?"),
            )
            if match:
                addressed = next(value for value in match.groups() if value is not None)
                ids = tuple(dict.fromkeys(aliases[item.group()] for item in re.finditer(
                    rf"(?<!\w){name}(?!\w)", addressed
                ) if aliases[item.group()] != turn.speaker_id))
                if ids and (match.lastindex != 4 or text.endswith("?")):
                    turn.addressee_ids = ids
                    turn.explicit_address = True
                    return

        if asks_for_example:
            return
        if previous and previous.speaker_id != turn.speaker_id and (
            turn.interaction_intent in {"agreeing", "contradicting"}
            or previous_question and turn.interaction_intent == "answering"
            or previous.speaker_id == "human" and turn.interaction_intent == "clarifying"
        ):
            turn.addressee_ids = (previous.speaker_id,)

    def select(self, human: Turn, *, exclude: str | None = None) -> tuple[Participant, dict[str, dict[str, int]]]:
        history = self.completed()
        previous = history[-1]
        topic_words = words(self.topic)
        current_words = words(previous.utterance)
        example = requested_example(human.utterance) if previous.id == human.id else None
        scores = {}
        for person in self.participants.values():
            if person.id in (previous.speaker_id, exclude):
                continue
            focus = words(" ".join(person.spec.focus))
            spoke_this_round = any(turn.speaker_id == person.id and turn.id > human.id for turn in history)
            addressed = person.id in previous.addressee_ids and len(previous.addressee_ids) < len(self.participants)
            scores[person.id] = {
                "addressed": (100 if previous.explicit_address else 6) * addressed,
                "topic": 2 * min(3, len(focus & topic_words)),
                "current": 3 * min(3, len(focus & current_words)),
                "example_fit": 12 * bool(example and person.spec.name == "Dev"),
                "already_heard": -20 * spoke_this_round,
                "recent": -3 * sum(turn.speaker_id == person.id for turn in history[-6:]),
            }
        chosen = max(scores, key=lambda person_id: sum(scores[person_id].values()))
        return self.participants[chosen], scores

    def prompt(self, person: Participant, human: Turn) -> str:
        def line(turn: Turn) -> str:
            speaker = self.participants.get(turn.speaker_id)
            label = speaker.spec.name if speaker else "User"
            limit = 600 if turn.speaker_id == "human" else 240
            if turn.id == human.id:
                label += " (latest user turn)"
            return f'{label}: "{turn.utterance[:limit]}"'

        history = self.completed()[-8:]
        own = [turn for turn in person.history if turn.status == "completed"]
        seen = {turn.id for turn in history}
        earlier_own = [turn for turn in own[-3:] if turn.id not in seen]
        example = requested_example(human.utterance)
        first_reply = history[-1].id == human.id
        if example and first_reply:
            direction = (f"Start with a concrete hypothetical {example}. In one short sentence, show the action "
                         "and the outcome the user asked for. Skip setup and follow-up questions.")
            if re.search(r"\b(capable|skill[s]?|learn\w*|competence)\b", human.utterance, re.IGNORECASE):
                direction += " Name the specific task the person learned to do independently afterward."
        elif example:
            direction = f"The user requested a {example}. Add a different case or a useful distinction, or pass."
        elif first_reply:
            direction = "Answer the user's latest request first. For a claim, name a specific detail the user left out."
        else:
            direction = "Add one new case, connection, or practical step. Pass if you have no addition."
        transcript = "\n".join(line(turn) for turn in [*earlier_own, *history])
        topic = "" if any(turn.utterance == self.topic for turn in history) else f"Opening topic from user: {self.topic}\n"
        return f"{topic}Discussion so far:\n{transcript}\n\nYour next contribution: {direction}"


class OllamaDiscussion:
    """One cancellable HTTP request per participant contribution."""

    def __init__(self, base_url: str, model: str):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model = model
        self.http: aiohttp.ClientSession | None = None

    async def close(self):
        if self.http is not None:
            await self.http.close()

    async def complete(self, system: str, user: str, max_tokens: int):
        request = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "stream": False,
            "max_tokens": max_tokens,
            "temperature": 0.45,
        }
        if self.http is None:
            self.http = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=45))
        async with self.http.post(self.url, json=request) as response:
            response.raise_for_status()
            result = await response.json()
        text = result["choices"][0]["message"]["content"]
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Ollama returned an empty or non-text response")
        return text.strip()

    async def contribute(self, state: DiscussionState, person: Participant, human: Turn) -> str:
        spec = person.spec
        return await self.complete(
            f"You are {spec.name} in a small spoken discussion. {spec.instructions} Topic lens: {spec.perspective} "
            "Follow the direction for the latest user turn. Engage one point and add a new idea. "
            "Agreement, a qualification, and a change of mind are welcome. Make a point of your own. "
            "Ask a question only to clarify unclear speech. Each transcript line belongs to its labeled speaker. "
            "Keep who did what clear. "
            "Refer to arguments by their substance and use a name only for direct address. Call the user 'you'. "
            "Use hypothetical examples and plain spoken language. Lead with your point and finish it before adding "
            "detail. Skip stock openers, recaps, invented experience, credentials, figures, citations, and speaker labels. "
            "Aim for 15–35 words in 1–3 complete sentences, "
            "or reply exactly PASS if redundant.",
            state.prompt(person, human), 72,
        )


class DiscussionProcessor(FrameProcessor):
    def __init__(self, model: OllamaDiscussion, tts: KokoroTTSService, session_id: str | None,
                 publish=None):
        super().__init__()
        self.state = DiscussionState()
        self.model = model
        self.tts = tts
        self.log = logger.bind(session=session_id)
        self.session_id = session_id
        self._task: asyncio.Task | None = None
        self._epoch = 0
        self._active: Turn | None = None
        self._playback: asyncio.Future | None = None
        self._audio_sent = False
        self._output_turn_id: int | None = None
        self._closed = False
        self._paused = False
        self._topic_unclear = False
        self._publish = publish
        self._synthesis_started = 0.0
        self._first_chunk_seen = False

    async def emit(self, event: str, **data):
        if self._publish is not None:
            await self._publish({"room_event": event, **data})

    async def control(self, action: str, interrupt):
        if self._closed:
            return
        if action == "resume":
            self._paused = False
            await self.emit("paused", active=False)
            return
        if action not in {"pause", "end"}:
            return
        self._paused = True
        self._closed = action == "end"
        interrupted = self._active
        self._cancel_round()
        await interrupt()
        if interrupted is not None:
            await self.emit("speech_end", **interrupted.room_data())
        if self._closed:
            await self.emit("summary", **self.state.summary())
        else:
            await self.emit("paused", active=True)

    def elapsed(self, event: str, started: float, turn: Turn):
        self.log.info("room_timing session={} event={} turn={} elapsed_ms={:.1f}",
                      self.session_id, event, turn.id, (perf_counter() - started) * 1000)

    def roster_data(self):
        return {"topic": self.state.topic, "participants": [
            {"id": person.id, "name": person.spec.name, "role": person.spec.role}
            for person in self.state.participants.values()
        ]}

    def _cancel_round(self):
        self._epoch += 1
        if self._active is not None and self._active.status == "pending":
            self._active.status = "interrupted"
            self.log.info("discussion turn={} speaker={} status=interrupted",
                          self._active.id, self._active.speaker_id)
        self._active = None
        self._output_turn_id = None
        if self._task is not None and not self._task.done():
            self._task.cancel()
        if self._playback is not None:
            self._playback.cancel()
            self._playback = None

    async def process_frame(self, frame, direction):
        interrupted = None
        if isinstance(frame, (CancelFrame, EndFrame)):
            self._closed = True
            self._cancel_round()
        elif direction == FrameDirection.DOWNSTREAM and isinstance(
            frame, (UserStartedSpeakingFrame, InterruptionFrame)
        ):
            interrupted = self._active
            self._cancel_round()
        await super().process_frame(frame, direction)

        if direction == FrameDirection.DOWNSTREAM:
            if isinstance(frame, LLMContextFrame):
                # The discussion keeps its own bounded history. Consume the temporary STT context.
                if not frame.speculation:
                    frame.context.set_messages([])
                return
            if isinstance(frame, LLMContextUserTurnFrame) and not frame.speculation:
                if not self._closed and not self._paused and frame.text.strip():
                    self._cancel_round()
                    human = self.state.add_turn("human", frame.text.strip()[:1200], "completed",
                                                frame.timestamp)
                    self.state.interpret(human)
                    epoch = self._epoch
                    await self.emit("turn", **human.room_data())
                    if epoch == self._epoch:
                        self._task = asyncio.create_task(self._run_round(human, epoch))
        await self.push_frame(frame, direction)
        if interrupted is not None:
            await self.emit("speech_end", **interrupted.room_data())

    async def cleanup(self):
        self._closed = True
        self._cancel_round()
        if self._task is not None:
            await asyncio.gather(self._task, return_exceptions=True)
        if isinstance(self.model, OllamaDiscussion):
            await self.model.close()
        await super().cleanup()

    async def on_output_frame(self, processor, frame):
        if self._active is None or self._playback is None or self._playback.done():
            return
        if isinstance(frame, ContributionStartFrame) and frame.turn_id == self._active.id:
            self._output_turn_id = frame.turn_id
        elif isinstance(frame, TTSAudioRawFrame) and frame.audio and self._output_turn_id == self._active.id:
            if not self._audio_sent:
                self._audio_sent = True
                turn = self._active
                if self._synthesis_started:
                    self.elapsed("synthesis_to_transport", self._synthesis_started, turn)
                await self.emit("speech_start", **turn.room_data())
        elif isinstance(frame, ContributionEndFrame) and frame.turn_id == self._active.id:
            self._playback.set_result(self._audio_sent)

    async def on_tts_frame(self, processor, frame):
        if isinstance(frame, ParticipantSpeakFrame):
            self._synthesis_started = perf_counter()
            self._first_chunk_seen = False
            self.log.info("discussion synthesis turn={} voice={}", frame.turn_id, self.tts.settings.voice)

    async def on_tts_output(self, processor, frame):
        if (self._active is not None and self._synthesis_started and not self._first_chunk_seen
                and isinstance(frame, TTSAudioRawFrame) and frame.audio):
            self._first_chunk_seen = True
            self.elapsed("tts_first_chunk", self._synthesis_started, self._active)

    async def _run_round(self, human: Turn, epoch: int):
        try:
            word_count = len(human.utterance.split())
            short_fragment = (
                word_count < 4 and not human.utterance.endswith("?")
                or re.match(r"(?i)^to \w+", human.utterance) and word_count < 7
            )
            opening_unclear = (not self.state.participants or self._topic_unclear) and short_fragment
            if not self.state.participants or self._topic_unclear and not opening_unclear:
                roster_started = perf_counter()
                roster = perspective_roster(human.utterance)
                source = "registry"
                self.state.set_roster(roster)
                self._topic_unclear = bool(opening_unclear)
                for turn in self.state.turns:
                    if not turn.topic:
                        turn.topic = self.state.topic
                        self.state.interpret(turn)
                self.elapsed("roster", roster_started, human)
                await self.emit("roster", **self.roster_data())
                await self.emit("turn", **human.room_data())
                self.log.info("discussion roster source={} topic={!r} participants={}", source,
                              self.state.topic, [(p.id, p.spec.name, p.spec.role, p.voice)
                                                 for p in self.state.participants.values()])

            example = requested_example(human.utterance)
            single_case = example and re.search(
                r"\b(?:a|one|single)\s+(?:[\w-]+\s+){0,2}(?:counter[ -]?example|example|instance)\b",
                human.utterance, re.IGNORECASE,
            ) and not re.search(r"\band then\b", human.utterance, re.IGNORECASE)
            retry_without = None
            for attempt in range(MAX_AI_TURNS):
                selection_started = perf_counter()
                participant, scores = self.state.select(human, exclude=retry_without)
                retry_without = None
                turn = self.state.add_turn(participant.id, "", "pending")
                self._active = turn
                self.elapsed("selection", selection_started, turn)
                await self.emit("thinking", **turn.room_data())
                self.log.info("discussion selection turn={} speaker={} scores={}",
                              turn.id, participant.id, scores)
                self.log.info("discussion inference_start turn={} speaker={} shared_turns={} own_turns={}",
                              turn.id, participant.id, [item.id for item in self.state.completed()[-8:]],
                              [item.id for item in participant.history if item.status == "completed"][-3:])
                request_started = perf_counter()
                clarification = bool(opening_unclear)
                reply = ("Could you restate the full question or argument you’d like us to discuss?"
                         if clarification else await self.model.contribute(self.state, participant, human))
                if epoch != self._epoch:
                    return
                if not clarification:
                    self.elapsed("llm", request_started, turn)
                pass_requested = reply.strip().strip('."').casefold() == "pass"
                spoken = "" if pass_requested else spoken_sentences(
                    reply, allow_questions=example is None, speaker_name=participant.spec.name,
                )
                repeats = spoken and any(redundant(spoken, prior.utterance)
                                         for prior in self.state.completed()[-8:])
                if not spoken or repeats:
                    reason = "pass" if pass_requested else "duplicate" if repeats else "incomplete"
                    turn.status = "failed"
                    self._active = None
                    self.log.info("discussion draft skipped reason={} turn={} speaker={}", reason, turn.id, participant.id)
                    await self.emit("speech_end", **turn.room_data())
                    if epoch != self._epoch:
                        return
                    # If the first draft contains no usable speech, offer the floor to another lens once.
                    if attempt == 0 and not pass_requested and not clarification:
                        retry_without = participant.id
                        continue
                    self.log.info("discussion yield reason={} turn={}", reason, turn.id)
                    await self.emit("yield")
                    return
                turn.utterance = spoken
                self.state.interpret(turn)
                self.log.info("discussion inference_end turn={} speaker={} voice={} utterance={!r}",
                              turn.id, participant.id, participant.voice, turn.utterance)
                self._audio_sent = False
                self._synthesis_started = 0.0
                self._playback = asyncio.get_running_loop().create_future()
                await self.push_frame(ContributionStartFrame(turn.id))
                await self.push_frame(TTSUpdateSettingsFrame(
                    delta=KokoroTTSService.Settings(voice=participant.voice), service=self.tts,
                ))
                await self.push_frame(ParticipantSpeakFrame(
                    turn.utterance, append_to_context=False, turn_id=turn.id,
                ))
                await self.push_frame(ContributionEndFrame(turn.id))
                delivered = await asyncio.wait_for(self._playback, PLAYBACK_TIMEOUT)
                if epoch != self._epoch:
                    return
                turn.status = "completed" if delivered else "failed"
                self.log.info("discussion turn={} speaker={} status={}",
                              turn.id, participant.id, turn.status)
                self._active = None
                self._playback = None
                await self.emit("speech_end", **turn.room_data())
                if epoch != self._epoch or not delivered or clarification:
                    return
                if single_case:
                    self.log.info("discussion yield reason=single_example turn={}", turn.id)
                    await self.emit("yield")
                    return
            self.log.info("discussion yield reason=consecutive_limit turns={}", MAX_AI_TURNS)
            await self.emit("yield")
        except asyncio.CancelledError:
            raise
        except Exception as error:
            if epoch == self._epoch:
                if self._active is not None:
                    failed = self._active
                    failed.status = "failed"
                    self._active = None
                    await self.emit("speech_end", **failed.room_data())
                self._playback = None
                self.log.warning("discussion round failed session={}: {}", self.session_id, error)
