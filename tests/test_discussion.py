import asyncio
import unittest

from pipecat.frames.frames import TTSAudioRawFrame
from pydantic import ValidationError

from discussion import (
    ContributionEndFrame,
    ContributionStartFrame,
    DiscussionProcessor,
    DiscussionState,
    ParticipantSpeakFrame,
    Roster,
    perspective_roster,
    redundant,
    requested_example,
    spoken_sentences,
)


class FakeModel:
    def __init__(self):
        self.requests = []

    async def contribute(self, state, participant, human):
        self.requests.append((participant.id, state.prompt(participant, human)))
        return (
            "A fare change could take effect before the next timetable update.",
            "Running extra buses costs money even when a ticket is free.",
            "Try the policy on two routes before extending it citywide.",
        )[(len(self.requests) - 1) % 3]


class FakeTransportDiscussion(DiscussionProcessor):
    def __init__(self, model):
        super().__init__(model, None, "test", publish=self.record_event)
        self.spoken = []
        self.events = []

    async def record_event(self, event):
        self.events.append(event)

    async def push_frame(self, frame, direction=None):
        if isinstance(frame, ContributionStartFrame):
            await self.on_output_frame(None, frame)
        elif isinstance(frame, ParticipantSpeakFrame):
            self.spoken.append(frame.turn_id)
            await self.on_output_frame(None, TTSAudioRawFrame(b"\x01\x00", 24000, 1))
        elif isinstance(frame, ContributionEndFrame):
            await self.on_output_frame(None, frame)


class DiscussionTests(unittest.IsolatedAsyncioTestCase):
    def test_addressees_cover_direct_multiple_group_and_context(self):
        state = DiscussionState()
        state.set_roster(perspective_roster("Transit fares"))
        for wording, ids in (
            ("Mira, what would you measure?", ("agent-1",)),
            ("Mira and Dev, what would you measure?", ("agent-1", "agent-2")),
            ("Dev what would you measure?", ("agent-2",)),
            ("Can you clarify, Dev, what you would measure?", ("agent-2",)),
            ("Everyone, what would you measure?", ("agent-1", "agent-2", "agent-3")),
            ("The transit fare is a local issue.", ("agent-1", "agent-2", "agent-3")),
        ):
            human = state.add_turn("human", wording, "completed")
            state.interpret(human)
            self.assertEqual(human.addressee_ids, ids)

        ai = state.add_turn("agent-2", "I agree with Mira.", "completed")
        state.interpret(ai)
        self.assertEqual(ai.addressee_ids, ("agent-1",))
        self.assertEqual(ai.interaction_intent, "agreeing")
        reply = state.add_turn("agent-3", "I disagree. That ignores fare collection costs.", "pending")
        state.interpret(reply)
        self.assertEqual(reply.addressee_ids, ("agent-2",))
        self.assertEqual(reply.room_data()["turn_status"], "pending")
        named = state.add_turn("agent-3", "I hear you, Mira, but the budget still matters.", "pending")
        state.interpret(named)
        self.assertEqual(named.addressee_ids, ("agent-1",))

    def test_duplicate_roster_is_invalid(self):
        data = perspective_roster("Transit fares").model_dump()
        data["participants"][1]["name"] = data["participants"][0]["name"]
        with self.assertRaises(ValidationError):
            Roster.model_validate(data)

    async def test_registry_direct_address_shared_history_and_yield(self):
        model = FakeModel()
        processor = FakeTransportDiscussion(model)
        opening = "Dev, what assumptions underlie a transit fare?"
        human = processor.state.add_turn("human", opening, "completed")
        await processor._run_round(human, processor._epoch)

        self.assertEqual(processor.state.topic, opening)
        self.assertEqual(len({person.voice for person in processor.state.participants.values()}), 3)
        self.assertEqual(len(model.requests), 3)
        self.assertEqual(model.requests[0][0], "agent-2")
        self.assertNotEqual(model.requests[0][0], model.requests[1][0])
        followup_prompt = model.requests[1][1]
        self.assertIn(f'User (latest user turn): "{opening}"', followup_prompt)
        self.assertEqual(followup_prompt.count(opening), 1)
        self.assertIn('Dev: "A fare change could take effect', followup_prompt)
        self.assertIn('Running extra buses costs money', model.requests[2][1])
        self.assertEqual(len(processor.spoken), 3)
        self.assertTrue(all(turn.status == "completed" for turn in processor.state.turns))
        for turn_id in processor.spoken:
            events = [event for event in processor.events if event.get("turn_id") == turn_id]
            self.assertEqual([event["room_event"] for event in events], [
                "thinking", "speech_start", "speech_end",
            ])
            self.assertEqual(events[-1]["turn_status"], "completed")

    async def test_stale_completion_cannot_enqueue_speech(self):
        inference_started = asyncio.Event()

        class SlowModel(FakeModel):
            async def contribute(self, state, participant, human):
                inference_started.set()
                try:
                    await asyncio.Future()
                except asyncio.CancelledError:
                    return "A stale reply from an inference that did not respect cancellation."

        processor = FakeTransportDiscussion(SlowModel())
        human = processor.state.add_turn("human", "Should cities introduce free transit?", "completed")
        task = asyncio.create_task(processor._run_round(human, processor._epoch))
        processor._task = task
        await asyncio.wait_for(inference_started.wait(), timeout=2)

        processor._cancel_round()
        await asyncio.wait_for(task, timeout=2)

        self.assertEqual(processor.spoken, [])
        self.assertEqual(processor.state.turns[-1].status, "interrupted")
        self.assertNotIn("speech_start", [event["room_event"] for event in processor.events])

    def test_topic_roles_and_complete_sentences(self):
        transport = perspective_roster("Should cities introduce free transit?")
        education = perspective_roster("Should schools set aside more time for reading?")
        self.assertNotEqual([p.role for p in transport.participants], [p.role for p in education.participants])
        self.assertEqual(spoken_sentences('“Fares matter. But service frequency'), "Fares matter.")
        self.assertEqual(spoken_sentences("A sentence that trails off..."), "")
        self.assertEqual(spoken_sentences(" ".join(["word"] * 46) + "."), "")
        self.assertEqual(spoken_sentences("One point. Another point! A third point. A fourth."),
                         "One point. Another point! A third point.")
        self.assertEqual(spoken_sentences("Hey, Human, try the policy on two routes."),
                         "Try the policy on two routes.")
        self.assertEqual(spoken_sentences("That is a real trade-off, Human."), "That is a real trade-off.")
        self.assertEqual(spoken_sentences('{"response":"A complete sentence."}'), "")
        self.assertEqual(spoken_sentences("What do you think? Try testing it on two routes.", allow_questions=False),
                         "Try testing it on two routes.")
        self.assertEqual(spoken_sentences("Consider this: what if riders prefer more reliable service?"),
                         "Maybe riders prefer more reliable service.")
        self.assertEqual(spoken_sentences("You mentioned fares, but what about service?"), "")
        self.assertEqual(spoken_sentences("What do you mean by reliable?"), "What do you mean by reliable?")
        self.assertEqual(spoken_sentences("Dev: There is a trade-off.", speaker_name="Dev"), "There is a trade-off.")
        self.assertEqual([p.instructions for p in transport.participants], [p.instructions for p in education.participants])
        self.assertEqual(len({p.instructions for p in education.participants}), 3)

    def test_example_request_keeps_direct_address_and_prioritizes_examples(self):
        self.assertEqual(requested_example("Could you give a counter-example?"), "counterexample")
        self.assertEqual(requested_example("Give me two concrete examples."), "example")
        self.assertIsNone(requested_example("That example was helpful."))
        state = DiscussionState()
        state.set_roster(perspective_roster("AI and code review"))
        state.add_turn("agent-1", "What would change your mind?", "completed")
        for text, speaker_id in (
            ("Give me a concrete counterexample.", "agent-2"),
            ("Leela, give me a concrete counterexample.", "agent-3"),
        ):
            human = state.add_turn("human", text, "completed")
            state.interpret(human)
            participant, _ = state.select(human)
            self.assertEqual(participant.id, speaker_id)
            self.assertIn("Start with a concrete hypothetical counterexample.",
                          state.prompt(participant, human))

    def test_duplicate_detection_keeps_extensions_and_revisions(self):
        original = "Approving unfamiliar code leads to brittle fixes when defects appear."
        self.assertTrue(redundant("Approving unfamiliar code leads to brittle fixes when bugs appear.", original))
        self.assertFalse(redundant(original + " Try reproducing the bug before reading the patch.", original))
        self.assertFalse(redundant("Approving unfamiliar code does not lead to brittle fixes when defects appear.", original))

    async def test_single_example_yields_after_one_spoken_turn(self):
        processor = FakeTransportDiscussion(FakeModel())
        processor.state.set_roster(perspective_roster("AI and code review"))
        human = processor.state.add_turn("human", "Give me a concrete counterexample.", "completed")
        processor.state.interpret(human)
        await processor._run_round(human, processor._epoch)
        self.assertEqual(len(processor.spoken), 1)
        self.assertEqual(processor.events[-1]["room_event"], "yield")

    async def test_unusable_first_draft_gives_another_lens_a_chance(self):
        class Model(FakeModel):
            async def contribute(self, state, participant, human):
                self.requests.append(participant.id)
                if len(self.requests) == 1:
                    return "What about a completely different problem?"
                return "On a route with infrequent service, missing a connection can cost an hour."

        processor = FakeTransportDiscussion(Model())
        human = processor.state.add_turn("human", "Transit fares should be cut.", "completed")
        await processor._run_round(human, processor._epoch)
        self.assertNotEqual(*processor.model.requests[:2])
        self.assertEqual(len(processor.spoken), 1)

    async def test_pass_duplicate_and_incomplete_clear_thinking_and_yield(self):
        for rejected in ("PASS", "Approving unfamiliar code leads to brittle fixes when bugs appear.",
                         "This thought was cut"):
            with self.subTest(reply=rejected):
                class Model(FakeModel):
                    async def contribute(self, state, participant, human):
                        self.requests.append(participant.id)
                        if len(self.requests) == 1:
                            return "Approving unfamiliar code leads to brittle fixes when defects appear."
                        return rejected

                processor = FakeTransportDiscussion(Model())
                human = processor.state.add_turn("human", "AI is changing how people review code.", "completed")
                await processor._run_round(human, processor._epoch)
                self.assertEqual(len(processor.spoken), 1)
                self.assertEqual(len(processor.model.requests), 2)
                self.assertEqual([event["room_event"] for event in processor.events[-3:]],
                                 ["thinking", "speech_end", "yield"])
                self.assertEqual(processor.events[-2]["utterance"], "")
                self.assertEqual(len(processor.state.completed()), 2)

    async def test_short_opening_yields_for_clarification_and_recovers_topic(self):
        model = FakeModel()
        processor = FakeTransportDiscussion(model)
        start = processor.state.add_turn("human", "To reduce traffic.", "completed")
        await processor._run_round(start, processor._epoch)
        self.assertFalse(model.requests)
        self.assertIn("restate", processor.state.turns[-1].utterance)
        followup = processor.state.add_turn("human", "Should schools ban phones during class?", "completed")
        await processor._run_round(followup, processor._epoch)
        self.assertEqual(processor.state.topic, followup.utterance)

    async def test_end_summary_only_uses_completed_turns(self):
        processor = FakeTransportDiscussion(FakeModel())
        state = processor.state
        state.set_roster(perspective_roster("Should transit be free?"))
        state.add_turn("human", "Should transit be free?", "completed")
        point = state.add_turn("agent-1", "I disagree. There is a service cost.", "completed")
        state.interpret(point)
        pending = state.add_turn("agent-2", "An unspoken draft.", "pending")
        processor._active = pending
        interrupt_called = []

        async def interrupt():
            interrupt_called.append(True)

        await processor.control("pause", interrupt)
        self.assertTrue(processor._paused)
        await processor.control("resume", interrupt)
        self.assertFalse(processor._paused)
        await processor.control("end", interrupt)
        event = processor.events[-1]
        self.assertEqual(event["room_event"], "summary")
        self.assertEqual(event["central_question"], "Should transit be free?")
        self.assertIn("service cost", " ".join(event["key_perspectives"]))
        self.assertNotIn("unspoken", str(event))
        self.assertEqual(len(interrupt_called), 2)

    def test_qualification_is_an_answer_and_not_a_disagreement(self):
        state = DiscussionState()
        state.set_roster(perspective_roster("Should transit be free?"))
        opening = state.add_turn("human", "Should transit be free?", "completed")
        state.interpret(opening)
        reply = state.add_turn("agent-1", "It could work, but it depends on service funding.", "completed")
        state.interpret(reply)
        self.assertEqual(reply.interaction_intent, "answering")
        self.assertEqual(state.summary()["major_disagreements"], [])
        self.assertEqual(state.summary()["unresolved_questions"], [])
