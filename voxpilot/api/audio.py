"""M2 authenticated PCM WebSocket. Transport only: never treats frames as text."""

import asyncio
import json
import re
import time
from contextlib import suppress
from dataclasses import asdict
from functools import partial
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ConfigDict, ValidationError

from voxpilot.api.schemas import TurnRequest
from voxpilot.api.session import COOKIE, SessionError
from voxpilot.audio.protocol import OUTPUT, Frame, ProtocolError
from voxpilot.audio.quality import analyze_utterance
from voxpilot.audio.recognition import RecognitionError
from voxpilot.audio.segmenter import Utterances
from voxpilot.audio.speaker import frames
from voxpilot.audio.synthesis import Espeak, SynthesisUnavailable
from voxpilot.audio.turns import VoiceTurns
from voxpilot.db.repositories import StoreError
from voxpilot.desk import Conflict
from voxpilot.language import parse
from voxpilot.languages.normalize import normalize_slot
from voxpilot.operations.limits import MAX_AUDIO_MESSAGES, MAX_CALL_SECONDS

router = APIRouter()


class Hello(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["hello"]
    version: Literal[1]
    input_rate: Literal[16000]
    output_rate: Literal[24000]
    recognition_language: Literal["auto", "en", "ta"] = "auto"


@router.websocket("/v1/calls/{call_id}/audio")
async def audio_socket(ws: WebSocket, call_id: str):
    app = ws.app.state
    if (
        ws.headers.get("origin") != app.settings.allowed_origin
        or ws.headers.get("host") != app.settings.host
    ):
        await ws.close(code=4403)
        return
    if not re.fullmatch(r"[0-9a-f]{32}", call_id):
        await ws.close(code=4404)
        return
    try:
        language = app.sessions.ownership(ws.cookies.get(COOKIE), call_id)
    except (SessionError, StoreError) as exc:
        await ws.close(code=4401 if exc.status == 401 else 4404)
        return
    try:
        stream = app.streams.acquire(call_id)
    except ProtocolError:
        await ws.close(code=4409)
        return
    if hasattr(app, "metrics"):
        app.metrics.set_active_streams(len(app.streams._active))
    counter = 0
    segmenter = Utterances() if app.recognizer else None
    task = None
    generation = 0
    voice = VoiceTurns()
    speak_task = None
    voice_ready = False
    voice_version = None
    auto_voice = False
    external_audio = app.settings.stt in ("groq", "sarvam") or app.settings.tts == "sarvam"
    sarvam_turn = None
    audio_consent = not external_audio
    recognition_language = None
    first_audio = None
    ended_at = None
    cancel_at = None
    last_authorized = time.monotonic()

    def event(kind, **fields):
        nonlocal counter
        counter += 1
        return {
            "type": kind,
            "call_id": call_id,
            "turn_id": stream.stream_id,
            "event_id": f"stream-{counter}",
            "epoch": stream.input_epoch,
            **fields,
        }

    async def authorized():
        nonlocal last_authorized
        try:
            app.sessions.ownership(ws.cookies.get(COOKIE), call_id)
        except (StoreError, SessionError):
            await ws.close(code=4401)
            return False
        last_authorized = time.monotonic()
        return True

    async def partial_event(value, token):
        if token == generation and audio_consent:
            await ws.send_json(event("transcript.partial", text=value))

    async def infer(pcm, current, version, ready, streaming=None):
        nonlocal speak_task
        try:
            floor = segmenter.noise_floor if segmenter is not None else 120.0
            quality = analyze_utterance(pcm, noise_floor_rms=floor).to_dict()
            if hasattr(app, "metrics"):
                for warning in quality["warnings"]:
                    app.metrics.inc_audio_warning(warning)
            if quality["warnings"] and hasattr(app, "events"):
                app.events.publish(
                    "audio.quality_warning",
                    call_id=call_id[:8],
                    warnings=quality["warnings"],
                    snr_db=quality["snr_db"],
                )
            if streaming is not None:
                try:
                    result = await streaming.finish()
                except RecognitionError:
                    if current != generation or not audio_consent or not app.fallback_recognizer:
                        raise
                    await ws.send_json(event("recognizer.fallback", provider="local"))
                    result = await app.fallback_recognizer.recognize(
                        pcm, language=recognition_language
                    )
            else:
                result = await app.recognizer.recognize(pcm, language=recognition_language)
            if current != generation or not await authorized():
                return
            app.telemetry.record(
                trace_id=stream.stream_id,
                stage="asr_final",
                outcome="ok",
                elapsed_ms=result.elapsed_ms,
            )
            if hasattr(app, "metrics"):
                app.metrics.observe_stage("asr_final", "ok", result.elapsed_ms)
            if hasattr(app, "tracer"):
                app.tracer.record(
                    trace_id=stream.stream_id.ljust(32, "0")[:32],
                    name="asr.infer",
                    elapsed_ms=result.elapsed_ms,
                    attributes={
                        "stage": "asr_final",
                        "language": result.language,
                        "provider": result.model[:32],
                        "uncertain": result.uncertain,
                        "warnings": quality["warnings"],
                        "duration_ms": quality["duration_ms"],
                    },
                )
            if hasattr(app, "events"):
                app.events.publish(
                    "audio.transcript",
                    call_id=call_id[:8],
                    language=result.language,
                    uncertain=result.uncertain,
                    elapsed_ms=round(result.elapsed_ms, 1),
                )
            candidate = asdict(result)
            normalized = asdict(normalize_slot(result.text))
            # Automatic voice is opt-in. Unknown/uncertain phrases remain drafts;
            # a spoken affirmative needs a completed readback of the same revision.
            applied = None
            if auto_voice and not result.uncertain and result.text and len(result.text) <= 240:
                desk = app.turns.desk
                cmd = (
                    desk.calendar_command(result.text)
                    if hasattr(desk, "calendar_command")
                    else parse(result.text)
                )
                latest = app.turns.state(call_id, language)
                if (
                    latest["version"] == version
                    and cmd.action != "unknown"
                    and (cmd.action != "yes" or (ready and latest["pending"]))
                ):
                    try:
                        turn = TurnRequest(event_id=uuid4().hex, version=version, text=result.text)
                        applied = app.turns.send(call_id, turn)
                        if applied["code"] == "HANDOFF" and app.repo:
                            from voxpilot.services.handoff import enqueue

                            who = app.repo.identity(ws.cookies.get(COOKIE), "customer")
                            enqueue(app.repo, app.turns.desk, who, call_id, "explicit")
                    except Conflict:
                        applied = None
            await ws.send_json(
                event(
                    "transcript.final",
                    **candidate,
                    normalized_slot=normalized,
                    audio_quality=quality,
                    requires_review=applied is None,
                    voice_confirmation_ready=ready,
                )
            )
            if applied is not None:
                await ws.send_json(event("voice.state", state=applied))
                stream.cancel(app.streams.epoch())
                if speak_task and not speak_task.done():
                    speak_task.cancel()
                speak_task = asyncio.create_task(speak(stream.playback_epoch, applied, ended_at))
        except RecognitionError:
            if current == generation:
                await ws.send_json(event("error", code="ASR_UNAVAILABLE"))
        except (RuntimeError, WebSocketDisconnect):
            pass

    async def speak(epoch, state, utterance_ended=None):
        nonlocal first_audio
        first_audio = (epoch, state["version"], time.perf_counter(), utterance_ended)
        details = voice.readback(epoch, state)
        mode = "browser"
        pcm = None
        if app.streaming_tts and audio_consent:
            generator = app.streaming_tts.frames(details["text"], details["language"])
            began = False
            try:
                seq = 0
                pace_at = time.monotonic()
                async for chunk in generator:
                    if stream.playback_epoch != epoch or not audio_consent:
                        return
                    if not began:
                        await ws.send_json(
                            event(
                                "reply.start",
                                playback_epoch=epoch,
                                mode="pcm",
                                provider="sarvam",
                                **details,
                            )
                        )
                        began = True
                        pace_at = time.monotonic()
                    await ws.send_bytes(Frame(OUTPUT, epoch, seq, chunk).pack())
                    seq += 1
                    pace_at += 0.02
                    await asyncio.sleep(max(0.015, pace_at - time.monotonic()))
                if began:
                    if stream.playback_epoch == epoch:
                        await ws.send_json(event("reply.end", playback_epoch=epoch))
                    return
            except SynthesisUnavailable:
                voice.gate.interrupt(stream.playback_epoch)
                await ws.send_json(event("error", code="STREAM_TTS_UNAVAILABLE"))
                return
            finally:
                await generator.aclose()
        if app.settings.tts == "sarvam":
            # Do not silently substitute the robotic local voice.
            voice.gate.interrupt(stream.playback_epoch)
            await ws.send_json(
                event(
                    "error",
                    code="VOICE_CONSENT_REQUIRED"
                    if not audio_consent
                    else "STREAM_TTS_UNAVAILABLE",
                )
            )
            return
        if app.settings.tts == "espeak":
            try:
                pcm = await asyncio.to_thread(
                    Espeak().synthesize, details["text"], details["language"]
                )
                mode = "pcm"
            except SynthesisUnavailable:
                pass
        if stream.playback_epoch != epoch:
            return
        await ws.send_json(
            event(
                "reply.start",
                playback_epoch=epoch,
                mode=mode,
                provider="espeak" if pcm is not None else "browser",
                **details,
            )
        )
        if pcm is not None:
            pace_at = time.monotonic()
            for frame in frames(pcm, epoch):
                if stream.playback_epoch != epoch:
                    return
                await ws.send_bytes(frame.pack())
                pace_at += 0.02
                await asyncio.sleep(max(0.015, pace_at - time.monotonic()))
            if stream.playback_epoch == epoch:
                await ws.send_json(event("reply.end", playback_epoch=epoch))

    async def cancel_reply():
        nonlocal speak_task, cancel_at, first_audio
        stream.cancel(app.streams.epoch())
        first_audio = None
        cancel_at = (stream.playback_epoch, time.perf_counter())
        voice.gate.interrupt(stream.playback_epoch)
        if speak_task and not speak_task.done():
            speak_task.cancel()
        if hasattr(app, "metrics"):
            app.metrics.inc_barge_in()
        if hasattr(app, "events"):
            app.events.publish(
                "audio.barge_in",
                call_id=call_id[:8],
                epoch=stream.playback_epoch,
            )
        await ws.send_json(event("reply.cancel", playback_epoch=stream.playback_epoch))

    try:
        await ws.accept()
        try:
            raw = await asyncio.wait_for(ws.receive_text(), timeout=10)
            if len(raw) > 1024:
                raise ValueError
            hello = Hello.model_validate_json(raw)
            recognition_language = (
                None if hello.recognition_language == "auto" else hello.recognition_language
            )
        except (TimeoutError, ValueError, ValidationError, KeyError, TypeError):
            await ws.send_json(event("error", code="BAD_HELLO"))
            await ws.close(code=4400)
            return
        await ws.send_json(
            event(
                "hello",
                version=1,
                stream_id=stream.stream_id,
                input_rate=16000,
                output_rate=24000,
                input_epoch=stream.input_epoch,
                playback_epoch=stream.playback_epoch,
                speech_mode=app.settings.stt,
                voice_mode=app.settings.tts,
                schedule_mode=app.settings.schedule_mode,
                external_audio=external_audio,
                speech_provider="sarvam"
                if app.settings.stt == "sarvam" or app.settings.tts == "sarvam"
                else "groq",
            )
        )
        deadline = time.monotonic() + MAX_CALL_SECONDS
        received = 0
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or received >= MAX_AUDIO_MESSAGES:
                await ws.send_json(event("error", code="CALL_LIMIT"))
                await ws.close(code=4408)
                return
            packet = await asyncio.wait_for(ws.receive(), timeout=min(60, remaining))
            received += 1
            if packet["type"] == "websocket.disconnect":
                break
            # Recheck active sessions on every control message and periodically on PCM.
            # A revoked session must not remain usable until the socket duration expires.
            if (
                packet.get("text") is not None or time.monotonic() - last_authorized >= 5
            ) and not await authorized():
                return
            data = packet.get("bytes")
            if data is not None:
                if not audio_consent:
                    await ws.send_json(event("error", code="EXTERNAL_AUDIO_CONSENT_REQUIRED"))
                    continue
                try:
                    frame = stream.accept(data)
                    stream.input_queue.pop()
                    complete = None
                    if segmenter:
                        kind, complete = segmenter.feed(frame.payload)
                        if kind == "start":
                            generation += 1
                            if task and not task.done():
                                task.cancel()
                            state = app.turns.state(call_id, language)
                            voice_version = state["version"]
                            voice_ready = voice.gate.can_confirm(
                                stream.playback_epoch, state["version"]
                            )
                            if voice.gate.version is not None:
                                await cancel_reply()
                            if hasattr(app, "events"):
                                app.events.publish("audio.speech_start", call_id=call_id[:8])
                            await ws.send_json(event("speech.start"))
                            if hasattr(app.recognizer, "begin_stream"):
                                sarvam_turn = app.recognizer.begin_stream(
                                    recognition_language, partial(partial_event, token=generation)
                                )
                                for prefix in segmenter.active:
                                    sarvam_turn.feed(prefix)
                        elif kind == "end":
                            ended_at = time.perf_counter()
                            await ws.send_json(event("speech.end"))
                        elif kind == "truncated":
                            if sarvam_turn:
                                sarvam_turn.cancel()
                                sarvam_turn = None
                            generation += 1
                            await ws.send_json(event("error", code="UTTERANCE_TRUNCATED"))
                    if sarvam_turn and kind not in ("start", "truncated"):
                        sarvam_turn.feed(frame.payload)
                    await ws.send_json(event("frame.ack", sequence=frame.sequence))
                    if complete is not None:
                        task = asyncio.create_task(
                            infer(complete, generation, voice_version, voice_ready, sarvam_turn)
                        )
                        sarvam_turn = None
                except RecognitionError:
                    if sarvam_turn:
                        sarvam_turn.cancel()
                        sarvam_turn = None
                    if segmenter:
                        segmenter.clear()
                    generation += 1
                    await ws.send_json(event("error", code="STREAM_ASR_UNAVAILABLE"))
                except ProtocolError as exc:
                    if exc.code in ("SEQUENCE_GAP", "QUEUE_OVERFLOW"):
                        if sarvam_turn:
                            sarvam_turn.cancel()
                            sarvam_turn = None
                        stream.reset(app.streams.epoch())
                        if segmenter:
                            segmenter.clear()
                        generation += 1
                        if task and not task.done():
                            task.cancel()
                    await ws.send_json(
                        event("error", code=exc.code, next_sequence=stream.next_sequence)
                    )
                continue
            try:
                text = packet.get("text") or ""
                if len(text) > 1024:
                    raise ValueError
                msg = json.loads(text)
                if not isinstance(msg, dict):
                    raise TypeError
                kind = msg.get("type")
                if kind == "audio.consent":
                    if set(msg) != {"type", "accepted"} or type(msg["accepted"]) is not bool:
                        raise ValueError
                    audio_consent = msg["accepted"] or not external_audio
                    if not audio_consent:
                        if sarvam_turn:
                            sarvam_turn.cancel()
                            sarvam_turn = None
                        if speak_task and not speak_task.done():
                            await cancel_reply()
                        generation += 1
                        if task and not task.done():
                            task.cancel()
                        if segmenter:
                            segmenter.clear()
                    await ws.send_json(event("audio.consent", accepted=audio_consent))
                    continue
                if kind == "voice.auto":
                    if set(msg) != {"type", "enabled"} or type(msg["enabled"]) is not bool:
                        raise ValueError
                    auto_voice = msg["enabled"] and app.recognizer is not None
                    await ws.send_json(event("voice.auto", enabled=auto_voice))
                    continue
                if kind == "reply.first":
                    if (
                        set(msg) != {"type", "epoch", "version"}
                        or type(msg["epoch"]) is not int
                        or type(msg["version"]) is not int
                    ):
                        raise ValueError
                    if (
                        first_audio
                        and first_audio[:2] == (msg["epoch"], msg["version"])
                        and stream.playback_epoch == msg["epoch"]
                    ):
                        now = time.perf_counter()
                        _, _, started, finished = first_audio
                        app.telemetry.record(
                            trace_id=stream.stream_id,
                            stage="reply_playback",
                            outcome="ok",
                            elapsed_ms=(now - started) * 1000,
                        )
                        if finished is not None:
                            app.telemetry.record(
                                trace_id=stream.stream_id,
                                stage="turn_playback",
                                outcome="ok",
                                elapsed_ms=(now - finished) * 1000,
                            )
                        first_audio = None
                    continue
                if kind == "reply.flushed":
                    if set(msg) != {"type", "epoch"} or type(msg["epoch"]) is not int:
                        raise ValueError
                    if cancel_at and cancel_at[0] == msg["epoch"]:
                        app.telemetry.record(
                            trace_id=stream.stream_id,
                            stage="cancel_flush",
                            outcome="ok",
                            elapsed_ms=(time.perf_counter() - cancel_at[1]) * 1000,
                        )
                        cancel_at = None
                    continue
                if kind == "reply.ack":
                    if (
                        set(msg) != {"type", "epoch", "version"}
                        or type(msg["epoch"]) is not int
                        or type(msg["version"]) is not int
                    ):
                        raise ValueError
                    state = app.turns.state(call_id, language)
                    ok = state["version"] == msg["version"] and voice.acknowledge(
                        msg["epoch"], msg["version"]
                    )
                    await ws.send_json(event("reply.ack", accepted=ok))
                    continue
                if set(msg) != {"type"}:
                    raise ValueError
                if kind == "stream.end":
                    await ws.send_json(event("stream.summary", **stream.summary()))
                    await ws.close(code=1000)
                    return
                if kind == "input.reset":
                    if sarvam_turn:
                        sarvam_turn.cancel()
                        sarvam_turn = None
                    stream.reset(app.streams.epoch())
                    if segmenter:
                        segmenter.clear()
                    generation += 1
                    if task and not task.done():
                        task.cancel()
                    await ws.send_json(event("input.reset.ok", input_epoch=stream.input_epoch))
                elif kind == "reply.cancel":
                    await cancel_reply()
                elif kind == "reply.read":
                    if speak_task and not speak_task.done():
                        speak_task.cancel()
                    stream.cancel(app.streams.epoch())
                    state = app.turns.state(call_id, language)
                    speak_task = asyncio.create_task(speak(stream.playback_epoch, state))
                else:
                    raise ValueError
            except (ValueError, TypeError):
                await ws.send_json(event("error", code="BAD_CONTROL"))
    except (TimeoutError, WebSocketDisconnect, RuntimeError):
        pass
    finally:
        if sarvam_turn:
            sarvam_turn.cancel()
        generation += 1
        if task and not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        if speak_task and not speak_task.done():
            speak_task.cancel()
            with suppress(asyncio.CancelledError):
                await speak_task
        app.streams.release(stream)
        if hasattr(app, "metrics"):
            app.metrics.set_active_streams(len(app.streams._active))
        app.telemetry.record(
            trace_id=stream.stream_id,
            stage="audio",
            outcome="ok",
            elapsed_ms=0
            if "deadline" not in locals()
            else max(0, (time.monotonic() - deadline + MAX_CALL_SECONDS) * 1000),
        )
