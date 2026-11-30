# PRODUCT

## Product

- Name: Noesis
- Tagline: Less noise. More thought.

## Vision

An intellectual oasis where humans participate in meaningful conversations with multiple AI participants bringing distinct perspectives.

## Philosophy

AI as an intellectual social environment, not merely an assistant. Augment human thinking and relationships rather than replace them.

## Hackathon theme

Inclusive education.

## Initial users

Indian college students and independent learners.

## Core user journey

1. User enters the discussion room.
2. User introduces a topic through speech.
3. System dynamically creates relevant intellectual participants.
4. Participants discuss, disagree, and build upon each other's contributions.
5. User interrupts, redirects, and participates.
6. Conversation adapts to context, language, and complexity.
7. User receives a structured intellectual summary.

## Feature inventory

- F01: Landing page
- F02: Microphone capture
- F03: Speech recognition
- F04: Topic and intent identification
- F05: Dynamic participant creation
- F06: Independent agent contexts
- F07: Shared conversation state
- F08: Agent-to-agent communication
- F09: Dynamic speaker selection
- F10: Distinct participant voices
- F11: Human interruption
- F12: Conversation transcript
- F13: Multilingual conversation
- F14: Context-sensitive vocal delivery
- F15: Dynamic participant addition/removal
- F16: Adaptive discussion complexity
- F17: Session summary
- F18: Session history
- F19: Visual discussion room
- F20: Error handling and recovery
- F21: Credential-independent Docker startup

## Development milestones

- V0.1: Working single-agent voice interaction.
- V0.2: Independent voiced participants with shared discussion history and autonomous replies.
- V0.3: Generate three participants for the opening topic, score speakers adaptively, and yield after at most three consecutive AI contributions. Human speech can interrupt this sequence. The prebuilt voice client and single-agent mode remain available.
- V0.4: A live four-seat discussion room with an attributed transcript, addressee connections, and visible human interruption.
- V0.5: English MVP release candidate with topic lenses, conversation controls, and a transcript-grounded recap.
- Future work: Multilingual and adaptive voice behavior, plus Docker media portability.

## Hackathon requirements

- Public GitHub repository.
- Application starts with `docker compose up` without real API keys or a `.env` file.
- Features requiring unavailable credentials display an appropriate message.
- Include `.env.example` with placeholders.
- YouTube demonstration of at most 3 minutes.
- Pitch deck PDF of at most 30 pages and 10 MB.
- Deck covers problem, solution, addressable market, third-party dependencies, costs, risks, and go-to-market strategy.
- Live deployment is optional.
- Submission deadline: 30 November 2026, 11:59 PM IST.
