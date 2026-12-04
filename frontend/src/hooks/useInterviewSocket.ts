/**
 * Client side of the interview WebSocket. The server is authoritative for the voice
 * state; this hook mirrors it, plays interviewer audio, reconnects with backoff and
 * re-sends an in-flight answer after a reconnect (safe: turns are idempotent by turn_id).
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { tokenStore, refreshTokens, wsUrl } from "@/lib/api";
import type { Question, VoiceState } from "@/lib/types";
import { VoicePlayer } from "@/audio/player";

export type ConnState = "connecting" | "open" | "reconnecting" | "closed" | "failed";

export interface TranscriptItem {
  id: string;
  role: "interviewer" | "candidate";
  text: string;
  at: number;
  meta?: string;
}

interface SessionInfo {
  status: string;
  voice_state: VoiceState;
  current_difficulty: number;
  current_topic: string | null;
  duration_minutes: number;
  elapsed_seconds: number;
  provider_mode: string;
}

interface PendingTurn {
  kind: "audio" | "text";
  turnId: string;
  questionId: string;
  wav?: ArrayBuffer;
  clientTranscript?: string;
  text?: string;
}

export function useInterviewSocket(interviewId: string | undefined) {
  const [conn, setConn] = useState<ConnState>("connecting");
  const [voice, setVoice] = useState<VoiceState>("IDLE");
  const [question, setQuestion] = useState<Question | null>(null);
  const [items, setItems] = useState<TranscriptItem[]>([]);
  const [error, setError] = useState<{ code: string; message: string } | null>(null);
  const [info, setInfo] = useState<SessionInfo | null>(null);
  const [infoAt, setInfoAt] = useState(Date.now());
  const [demo, setDemo] = useState(false);
  const [completed, setCompleted] = useState<{ reportReady: boolean } | null>(null);

  const ws = useRef<WebSocket | null>(null);
  const player = useRef(new VoicePlayer());
  const pending = useRef<PendingTurn | null>(null);
  const attempts = useRef(0);
  const closedByUs = useRef(false);
  const voiceRef = useRef<VoiceState>("IDLE");
  voiceRef.current = voice;

  const send = useCallback((msg: object) => {
    if (ws.current?.readyState === WebSocket.OPEN) {
      ws.current.send(JSON.stringify(msg));
      return true;
    }
    return false;
  }, []);

  const flushPending = useCallback(() => {
    const p = pending.current;
    if (!p || ws.current?.readyState !== WebSocket.OPEN) return;
    if (p.kind === "audio" && p.wav) {
      send({ type: "answer_audio", turn_id: p.turnId, question_id: p.questionId, client_transcript: p.clientTranscript });
      ws.current.send(p.wav);
    } else {
      send({ type: "answer_text", turn_id: p.turnId, question_id: p.questionId, text: p.text });
    }
  }, [send]);

  const addItem = (role: TranscriptItem["role"], text: string, meta?: string) =>
    setItems((xs) => (text ? [...xs, { id: crypto.randomUUID(), role, text, at: Date.now(), meta }] : xs));

  const onMessage = useCallback((ev: MessageEvent) => {
    const m = JSON.parse(ev.data as string);
    if (m.session) {
      setInfo(m.session);
      setInfoAt(Date.now());
    }
    switch (m.type) {
      case "ready":
        attempts.current = 0;
        setDemo(!!m.demo);
        setVoice(m.session.voice_state);
        if (m.current_question) setQuestion(m.current_question);
        if (pending.current) flushPending();
        break;
      case "state":
        setVoice(m.state);
        break;
      case "transcript":
        pending.current = null;
        addItem("candidate", m.text, m.source);
        break;
      case "interviewer": {
        if (m.question) setQuestion(m.question);
        addItem("interviewer", m.text);
        const done = () => {
          if (m.kind !== "closing") send({ type: "playback_done" });
        };
        player.current.begin(m.utterance_id, done);
        if (m.tts === "browser") player.current.speak(m.text);
        break;
      }
      case "audio":
        player.current.enqueue(m.utterance_id, m.data, m.mime, m.last);
        break;
      case "tts_fallback":
        player.current.speak(m.text);
        break;
      case "error":
        if (["no_speech", "bad_audio", "busy", "provider_unavailable", "internal", "stale_question"].includes(m.code)) {
          pending.current = null;
        }
        setError({ code: m.code, message: m.message });
        break;
      case "completed":
        pending.current = null;
        setCompleted({ reportReady: !!m.report_ready });
        setVoice("ENDED");
        break;
    }
  }, [flushPending, send]);

  const connect = useCallback(async () => {
    if (!interviewId) return;
    const t = tokenStore.get();
    if (!t) {
      setConn("failed");
      return;
    }
    const sock = new WebSocket(wsUrl(`/ws/interviews/${interviewId}`));
    sock.binaryType = "arraybuffer";
    ws.current = sock;
    sock.onopen = () => {
      setConn("open");
      sock.send(JSON.stringify({ type: "auth", token: tokenStore.get()?.access_token }));
    };
    sock.onmessage = onMessage;
    sock.onclose = async (ev) => {
      if (closedByUs.current) return;
      if (ev.code === 4401 && attempts.current < 2 && (await refreshTokens())) {
        attempts.current++;
        void connect();
        return;
      }
      if (ev.code === 4404 || ev.code === 4403 || ev.code === 4401) {
        setConn("failed");
        setError({ code: "connection", message: ev.code === 4404 ? "Interview not found." : "Your session expired. Please sign in again." });
        return;
      }
      if (attempts.current >= 8) {
        setConn("failed");
        setError({ code: "connection", message: "Lost connection to the server. Check your network and reload." });
        return;
      }
      setConn("reconnecting");
      const delay = Math.min(10000, 500 * 2 ** attempts.current++);
      setTimeout(() => void connect(), delay);
    };
  }, [interviewId, onMessage]);

  useEffect(() => {
    closedByUs.current = false;
    void connect();
    const ping = setInterval(() => send({ type: "ping" }), 25000);
    const p = player.current;
    return () => {
      closedByUs.current = true;
      clearInterval(ping);
      p.stop();
      ws.current?.close();
    };
  }, [connect, send]);

  // ---- actions ----
  const start = useCallback(() => send({ type: "start", consent: true }), [send]);

  const submitAudio = useCallback((questionId: string, turnId: string, wav: ArrayBuffer, clientTranscript?: string) => {
    setError(null);
    pending.current = { kind: "audio", turnId, questionId, wav, clientTranscript };
    setVoice("TRANSCRIBING");
    flushPending();
  }, [flushPending]);

  const submitText = useCallback((questionId: string, turnId: string, text: string) => {
    setError(null);
    pending.current = { kind: "text", turnId, questionId, text };
    setVoice("THINKING");
    flushPending();
  }, [flushPending]);

  const bargeIn = useCallback(() => {
    player.current.stop();
    send({ type: "barge_in" });
  }, [send]);

  const skipPlayback = useCallback(() => {
    player.current.stop();
    send({ type: "playback_done" });
  }, [send]);

  return {
    conn, voice, question, items, error, info, infoAt, demo, completed,
    clearError: () => setError(null),
    setMuted: (m: boolean) => { player.current.muted = m; if (m) player.current.stop(); },
    start, submitAudio, submitText, bargeIn, skipPlayback,
    repeat: () => send({ type: "repeat" }),
    pause: () => { player.current.stop(); send({ type: "pause" }); },
    resume: () => send({ type: "resume" }),
    end: () => { player.current.stop(); send({ type: "end" }); },
    cancelTurn: () => { pending.current = null; send({ type: "cancel_turn" }); },
    voiceRef,
  };
}
