import { PipecatClient } from "@pipecat-ai/client-js";
import { SmallWebRTCTransport } from "@pipecat-ai/small-webrtc-transport";

const byId = (id) => document.getElementById(id);
const cards = byId("cards");
const topic = byId("topic");
const entries = byId("entries");
const canvas = byId("connections");
const playback = byId("playback");
const mic = byId("mic");
const join = byId("join");
const pause = byId("pause");
const end = byId("end");
const summary = byId("summary");
const feedback = byId("feedback");
const connection = byId("connection");
const accents = ["#FFB5D0", "#C8B8F0", "#F1BC9F", "#D79DCB"];
const human = { id: "human", name: "You", role: "Human participant" };
const slots = ["agent-1", "agent-2", "agent-3"];
const empty = () => {
  const placeholder = document.createElement("p");
  placeholder.className = "empty-transcript";
  placeholder.textContent = "Spoken contributions will appear here.";
  return placeholder;
};
const motion = matchMedia("(prefers-reduced-motion: reduce)");
const cardNodes = new Map();
const turns = new Map();
let participants = [human];
let client, context, analyser, samples, source, monitorGain, remoteId;
let mode = "multi";
let joined = false;
let muted = false;
let paused = false;
let ending = false;
let controlTimeout;
let humanSpeaking = false;
let thinking = null;
let outgoing = null;
let obsoleteThrough = 0;
let genericTurn = 0;

function renderCards() {
  for (const [index, id] of ["human", ...slots].entries()) {
    const person = participants.find((item) => item.id === id);
    let card = cardNodes.get(id);
    if (!card) {
      card = document.createElement("article");
      card.className = "card";
      card.style.setProperty("--accent", accents[index]);
      card.innerHTML = `<div class="avatar" aria-hidden="true"><svg class="portrait" viewBox="0 0 96 96"><use href="./art.svg#${["human", "mira", "dev", "leela"][index]}"/></svg><svg class="empty-avatar" viewBox="0 0 32 32"><use href="./art.svg#flower"/></svg></div><h2></h2><p class="role"></p><span class="state"><i></i><span></span></span>`;
      cardNodes.set(id, card);
      cards.append(card);
    }
    card.querySelector(".portrait").classList.toggle("hidden", !person);
    card.querySelector(".empty-avatar").classList.toggle("hidden", Boolean(person));
    card.querySelector("h2").textContent = person?.name ?? "Open seat";
    card.querySelector(".role").textContent = person?.role ?? (mode === "single" ? "Single-agent session" : "Awaiting topic");
  }
  showStates();
}

function showStates() {
  const speaker = humanSpeaking ? "human" : outgoing?.audible ? outgoing.speaker_id : null;
  const targets = humanSpeaking ? participants.filter(item => item.id !== "human").map(item => item.id)
    : outgoing?.audible ? outgoing.addressee_ids : [];
  for (const [id, card] of cardNodes) {
    const active = participants.some((item) => item.id === id);
    const state = id === speaker ? "speaking" : targets?.includes(id) ? "addressed"
      : thinking?.speaker_id === id ? "thinking" : active && joined ? paused ? "paused" : "listening" : "ready";
    card.className = `card ${state}`;
    card.querySelector(".state span").textContent = state[0].toUpperCase() + state.slice(1);
  }
}

function saveTurn(turn) {
  if (!turn.utterance?.trim()) return;
  turns.set(turn.turn_id, turn);
  if (turns.size > 48) turns.delete(turns.keys().next().value);
  entries.replaceChildren();
  for (const item of turns.values()) {
    const row = document.createElement("div");
    row.className = "entry";
    const person = participants.find(value => value.id === item.speaker_id);
    row.style.setProperty("--accent", accents[["human", ...slots].indexOf(item.speaker_id)] ?? accents[0]);
    const name = document.createElement("strong");
    name.textContent = person?.name ?? item.speaker_id;
    const meta = document.createElement("small");
    const targets = item.addressee_ids?.map(id => participants.find(p => p.id === id)?.name).filter(Boolean);
    const everyone = targets?.length === participants.length - 1;
    meta.textContent = [
      item.interaction_intent,
      targets?.length ? `to ${everyone ? "everyone" : targets.join(", ")}` : null,
      ["interrupted", "failed"].includes(item.turn_status) ? item.turn_status : null,
    ].filter(Boolean).join(" · ");
    const message = document.createElement("p");
    message.textContent = item.utterance;
    row.append(name, message);
    if (meta.textContent) row.append(meta);
    entries.append(row);
  }
  byId("transcript-count").textContent = `${turns.size} ${turns.size === 1 ? "turn" : "turns"}`;
  entries.scrollTop = entries.scrollHeight;
}

function resetActivity() {
  obsoleteThrough = Math.max(obsoleteThrough,
    Number.isInteger(thinking?.turn_id) ? thinking.turn_id : 0,
    Number.isInteger(outgoing?.turn_id) ? outgoing.turn_id : 0);
  thinking = outgoing = null;
  showStates();
}

function showSummary(data) {
  const content = byId("summary-content");
  content.replaceChildren();
  for (const [label, value] of [
    ["Central question", data.central_question],
    ["Key perspectives", data.key_perspectives],
    ["Major disagreements", data.major_disagreements],
    ["Unresolved questions", data.unresolved_questions],
    ["Suggested direction", data.suggested_direction],
  ]) {
    const heading = document.createElement("h3");
    heading.textContent = label;
    content.append(heading);
    if (Array.isArray(value) && value.length) {
      const list = document.createElement("ul");
      for (const item of value) {
        const row = document.createElement("li");
        row.textContent = item;
        list.append(row);
      }
      content.append(list);
    } else {
      const paragraph = document.createElement("p");
      paragraph.textContent = typeof value === "string" && value ? value : "None recorded.";
      content.append(paragraph);
    }
  }
  if (!summary.open) summary.showModal();
}

function localSummary() {
  const completed = [...turns.values()].filter(turn => !turn.turn_status || turn.turn_status === "completed");
  const key = completed.filter(turn => turn.speaker_id !== "human" && !turn.utterance.endsWith("?")).at(-1);
  return {
    central_question: completed.find(turn => turn.speaker_id === "human")?.utterance,
    key_perspectives: key ? [key.utterance] : [],
    unresolved_questions: completed.at(-1)?.utterance.endsWith("?") ? [completed.at(-1).utterance] : [],
  };
}

function updateControls() {
  join.hidden = joined;
  mic.disabled = !joined || paused || ending;
  pause.disabled = !joined || mode !== "multi" || ending;
  end.disabled = !joined || ending;
  pause.textContent = paused ? "Resume" : "Pause";
  pause.setAttribute("aria-pressed", String(paused));
}

function setCapture() {
  const track = client?.tracks().local.audio;
  if (track) track.enabled = !muted && !paused && !ending;
  playback.muted = paused || ending;
}

function roomEvent(event) {
  const { room_event: type, turn_id: id } = event ?? {};
  switch (type) {
    case "session":
      mode = event.mode;
      if (mode === "single") participants = [human, { id: "agent-1", name: "Noesis", role: "Discussion partner" }];
      if (mode === "unavailable") feedback.textContent = "Check Ollama and the configured model, then reconnect.";
      renderCards();
      updateControls();
      break;
    case "roster_pending":
      topic.textContent = "Finding perspectives for your topic…";
      break;
    case "roster":
      participants = [human, ...event.participants];
      topic.textContent = event.topic;
      renderCards();
      break;
    case "turn":
      if (event.speaker_id === "human" && !turns.has(id)) {
        humanSpeaking = false;
        showStates();
      }
      saveTurn(event);
      break;
    case "thinking":
      if (id > obsoleteThrough && !humanSpeaking && !paused && !ending) thinking = event;
      showStates();
      break;
    case "speech_start":
      if (id > obsoleteThrough && !humanSpeaking && !paused && !ending) {
        thinking = null;
        outgoing = { ...event, audible: false, lastAudio: 0, signalled: performance.now() };
      }
      showStates();
      break;
    case "speech_end":
      obsoleteThrough = Math.max(obsoleteThrough, id);
      if (thinking?.turn_id === id) thinking = null;
      if (outgoing?.turn_id === id) {
        if (event.turn_status === "completed") outgoing.ended = performance.now();
        else outgoing = null;
      }
      if (event.turn_status !== "interrupted" || turns.has(id)) saveTurn(event);
      showStates();
      break;
    case "yield":
      thinking = null;
      showStates();
      break;
    case "paused":
      clearTimeout(controlTimeout);
      paused = event.active;
      if (paused) {
        humanSpeaking = false;
        resetActivity();
      }
      setCapture();
      updateControls();
      connectionState(paused ? "Paused" : "Connected", true);
      feedback.textContent = paused ? "Resume to continue the discussion." : "Ready for your next point.";
      showStates();
      break;
    case "summary":
      clearTimeout(controlTimeout);
      showSummary(event);
      void client?.disconnect().finally(disconnected);
      break;
  }
}

function drawConnections(now) {
  const bounds = canvas.getBoundingClientRect();
  const ratio = devicePixelRatio;
  const width = Math.round(bounds.width * ratio);
  const height = Math.round(bounds.height * ratio);
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }
  const draw = canvas.getContext("2d");
  draw.setTransform(ratio, 0, 0, ratio, 0, 0);
  draw.clearRect(0, 0, bounds.width, bounds.height);
  const speaker = humanSpeaking ? "human" : outgoing?.audible ? outgoing.speaker_id : null;
  if (!speaker) return;
  const targets = humanSpeaking ? participants.filter(item => item.id !== "human").map(item => item.id)
    : outgoing.addressee_ids;
  const avatar = (id) => {
    const rect = cardNodes.get(id)?.querySelector(".avatar").getBoundingClientRect();
    return rect && { x: rect.left - bounds.left + rect.width / 2, y: rect.top - bounds.top + rect.height / 2, r: rect.width / 2 };
  };
  const start = avatar(speaker);
  if (!start) return;
  const color = accents[["human", ...slots].indexOf(speaker)] ?? accents[0];
  const group = targets?.length === participants.length - 1 && participants.length > 2;
  for (const [index, id] of (targets ?? []).entries()) {
    const end = avatar(id);
    if (!end || id === speaker) continue;
    const dx = end.x - start.x, dy = end.y - start.y;
    const angle = Math.atan2(dy, dx), ux = Math.cos(angle), uy = Math.sin(angle);
    const from = { x: start.x + ux * (start.r + 3), y: start.y + uy * (start.r + 3) };
    const to = { x: end.x - ux * (end.r + 5), y: end.y - uy * (end.r + 5) };
    const curve = (index % 2 ? -1 : 1) * Math.min(24, Math.hypot(dx, dy) / 10);
    const control = { x: (from.x + to.x) / 2 - uy * curve, y: (from.y + to.y) / 2 + ux * curve };
    draw.strokeStyle = color;
    draw.lineWidth = group ? 1.25 : 2.1;
    draw.globalAlpha = group ? .57 : .95;
    draw.setLineDash(group ? [4, 7] : []);
    draw.lineDashOffset = motion.matches ? 0 : -now / 65;
    draw.beginPath();
    draw.moveTo(from.x, from.y);
    draw.quadraticCurveTo(control.x, control.y, to.x, to.y);
    draw.stroke();
    if (!group && !motion.matches) {
      const progress = (now % 1300) / 1300;
      const remaining = 1 - progress;
      draw.fillStyle = color;
      draw.beginPath();
      draw.arc(remaining ** 2 * from.x + 2 * remaining * progress * control.x + progress ** 2 * to.x,
        remaining ** 2 * from.y + 2 * remaining * progress * control.y + progress ** 2 * to.y, 2.8, 0, 2 * Math.PI);
      draw.fill();
    }
    const direction = Math.atan2(to.y - control.y, to.x - control.x);
    draw.setLineDash([]);
    draw.beginPath();
    draw.moveTo(to.x - 8 * Math.cos(direction - .48), to.y - 8 * Math.sin(direction - .48));
    draw.lineTo(to.x, to.y);
    draw.lineTo(to.x - 8 * Math.cos(direction + .48), to.y - 8 * Math.sin(direction + .48));
    draw.stroke();
  }
  draw.globalAlpha = 1;
}

function animate(now) {
  const current = outgoing;
  if (current && analyser && context?.state === "running" && !playback.paused) {
    analyser.getFloatTimeDomainData(samples);
    let energy = 0;
    for (const sample of samples) energy += sample * sample;
    if (Math.sqrt(energy / samples.length) > .008) {
      current.lastAudio = now;
      if (!current.audible) {
        current.audible = true;
        performance.mark("noesis-first-audio", { detail: { turn_id: current.turn_id } });
        if (current.signalled !== undefined) performance.measure("noesis-signal-to-audio", {
          start: current.signalled, end: now, detail: { turn_id: current.turn_id },
        });
        saveTurn(current);
        showStates();
      }
    }
  }
  if (current?.ended && (now - current.ended > 700 || current.audible && now - current.lastAudio > 130)) {
    outgoing = null;
    showStates();
  }
  drawConnections(now);
  requestAnimationFrame(animate);
}

async function attachTrack(track) {
  if (!track || track.id === remoteId || !context) return;
  remoteId = track.id;
  const stream = new MediaStream([track]);
  playback.srcObject = stream;
  source?.disconnect();
  analyser?.disconnect();
  monitorGain?.disconnect();
  analyser = context.createAnalyser();
  analyser.fftSize = 512;
  samples = new Float32Array(analyser.fftSize);
  source = context.createMediaStreamSource(stream);
  monitorGain = context.createGain();
  monitorGain.gain.value = 0;
  // The media element activates WebRTC playout. This separate branch monitors it silently.
  source.connect(analyser);
  analyser.connect(monitorGain);
  monitorGain.connect(context.destination);
  try { await playback.play(); }
  catch { feedback.textContent = "The browser blocked audio playback. Rejoin to enable sound."; }
}

function connectionState(label, live = false) {
  connection.replaceChildren(document.createElement("i"), document.createTextNode(label));
  connection.classList.toggle("live", live);
}

function disconnected() {
  const lostSummary = ending && !summary.open;
  joined = false;
  paused = ending = false;
  clearTimeout(controlTimeout);
  humanSpeaking = false;
  resetActivity();
  playback.srcObject = null;
  source?.disconnect();
  analyser?.disconnect();
  monitorGain?.disconnect();
  context?.close().catch(() => {});
  context = analyser = source = monitorGain = remoteId = null;
  client = null;
  join.disabled = false;
  join.textContent = "Join discussion";
  updateControls();
  connectionState("Offline");
  if (lostSummary) showSummary(localSummary());
}

function genericSpeech() {
  if (mode !== "single" || humanSpeaking) return;
  outgoing = { speaker_id: "agent-1", addressee_ids: ["human"], audible: false, turn_id: `single-audio-${++genericTurn}` };
}

join.addEventListener("click", async () => {
  if (client) return;
  join.disabled = true;
  connectionState("Connecting");
  feedback.textContent = "Allow microphone access to join.";
  participants = [human];
  mode = "multi";
  turns.clear();
  obsoleteThrough = 0;
  entries.replaceChildren(empty());
  byId("transcript-count").textContent = "";
  topic.textContent = "Bring a question worth discussing.";
  renderCards();
  try {
    context = new AudioContext();
    await context.resume();
    const next = new PipecatClient({
      transport: new SmallWebRTCTransport({ waitForICEGathering: true }),
      enableMic: true, enableCam: false, enableScreenShare: false,
      callbacks: {
        onDisconnected: () => { if (client === next) disconnected(); },
        onTrackStarted: (track, participant) => {
          if (client === next && track.kind === "audio" && !participant?.local) void attachTrack(track);
        },
        onServerMessage: (data) => { if (client === next) roomEvent(data); },
        onUserStartedSpeaking: () => {
          if (client !== next || paused || ending) return;
          humanSpeaking = true;
          resetActivity();
        },
        onUserStoppedSpeaking: () => {
          if (client !== next) return;
          humanSpeaking = false;
          showStates();
        },
        onBotInterrupted: () => { if (client === next) resetActivity(); },
        onBotStartedSpeaking: () => { if (client === next) genericSpeech(); },
        onBotStoppedSpeaking: () => {
          if (client === next && mode === "single" && outgoing) outgoing.ended = performance.now();
        },
        onUserTranscript: (data) => {
          if (client === next && mode !== "multi" && data.final) saveTurn({
            turn_id: `single-${++genericTurn}`, speaker_id: "human", utterance: data.text,
          });
        },
        onBotOutput: (data) => {
          if (client === next && mode === "single" && (data.spoken_status === "completed" || data.spoken_status == null)) saveTurn({
            turn_id: `single-output-${data.segment_id ?? ++genericTurn}`, speaker_id: "agent-1", utterance: data.text,
          });
        },
      },
    });
    client = next;
    await next.startBotAndConnect({ endpoint: new URL("/start", location.origin), requestData: { transport: "webrtc" } });
    if (client !== next) return;
    joined = true;
    muted = false;
    mic.textContent = "Mute mic";
    mic.setAttribute("aria-pressed", "false");
    join.disabled = false;
    updateControls();
    setCapture();
    connectionState("Connected", true);
    feedback.textContent = mode === "unavailable" ? "Check Ollama and the configured model, then reconnect." : "";
    void attachTrack(next.tracks().bot?.audio);
    showStates();
  } catch (error) {
    const failed = client;
    disconnected();
    if (failed) await failed.disconnect().catch(() => {});
    feedback.textContent = `Could not join: ${error.message}`;
  }
});

mic.addEventListener("click", () => {
  if (!client || !joined) return;
  const track = client.tracks().local.audio;
  if (!track || track.readyState !== "live") {
    feedback.textContent = "The microphone track is unavailable. Rejoin to restore it.";
    return;
  }
  muted = !muted;
  // Keep the WebRTC sender attached when muted. Stopping its track renegotiates the session.
  setCapture();
  mic.setAttribute("aria-pressed", String(muted));
  mic.textContent = muted ? "Unmute mic" : "Mute mic";
  if (muted) {
    humanSpeaking = false;
    showStates();
  }
});

pause.addEventListener("click", () => {
  if (!joined || ending || mode !== "multi") return;
  pause.disabled = true;
  if (!paused) {
    playback.muted = true;
    const track = client.tracks().local.audio;
    if (track) track.enabled = false;
    humanSpeaking = false;
    resetActivity();
  }
  client.sendClientMessage("noesis-room", { action: paused ? "resume" : "pause" });
  controlTimeout = setTimeout(() => {
    setCapture();
    updateControls();
    feedback.textContent = "The room did not acknowledge the request.";
  }, 5000);
});

end.addEventListener("click", () => {
  if (!joined || ending) return;
  ending = true;
  humanSpeaking = false;
  resetActivity();
  setCapture();
  updateControls();
  const finish = () => {
    showSummary(localSummary());
    void client?.disconnect().finally(disconnected);
  };
  if (mode !== "multi") {
    finish();
    return;
  }
  client.sendClientMessage("noesis-room", { action: "end" });
  controlTimeout = setTimeout(finish, 5000);
});

renderCards();
requestAnimationFrame(animate);
