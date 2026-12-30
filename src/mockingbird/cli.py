"""Command-line interface for the Mockingbird appliance."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

from mockingbird import DISPLAY_VERSION
from mockingbird.audio.devices import list_devices, microphone_accessible
from mockingbird.audio.wav import load_wav
from mockingbird.config import ConfigurationError, load_settings
from mockingbird.errors import MockingbirdError
from mockingbird.logging import setup_logging
from mockingbird.providers.registry import build_registry
from mockingbird.runtime.appliance import Appliance


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mockingbird",
        description=(
            "Mockingbird is the voice-first ambient interface to Gamehendge. "
            "It is not an operating system, a language model, or an autonomous agent."
        ),
    )
    parser.add_argument("--version", action="version", version=f"mockingbird {DISPLAY_VERSION}")
    parser.add_argument("--config", help="Path to a TOML configuration file")
    parser.add_argument("--log-level", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("doctor", help="Check configuration, providers, and local audio readiness")
    serve = sub.add_parser("serve", help="Run the appliance HTTP API, UI, and runtime")
    serve.add_argument("--host", help="Override bind address")
    serve.add_argument("--port", type=int, help="Override bind port")

    chat = sub.add_parser("chat", help="Conduct a multi-turn text conversation")
    chat.add_argument("--once", help="Send a single prompt and exit")

    listen = sub.add_parser("listen", help="Capture or load audio and transcribe it")
    listen.add_argument("--file", type=Path, help="Transcribe a WAV file instead of the microphone")
    listen.add_argument("--provider", help="Override the STT provider for this invocation")

    speak = sub.add_parser("speak", help="Synthesize and play a spoken sentence")
    speak.add_argument("text", help="Text to speak")

    sub.add_parser("devices", help="Enumerate capture and playback devices")
    sub.add_parser("status", help="Print provider health and configuration summary")

    bench = sub.add_parser("benchmark", help="Measure the simulated conversation pipeline")
    bench.add_argument("--iterations", type=int, default=5)

    simulate = sub.add_parser("simulate", help="Run one mock wake-to-idle conversation")
    simulate.add_argument("--file", type=Path, help="Optional WAV fixture")

    intend = sub.add_parser("intend", help="Run a text intent through the household pipeline")
    intend.add_argument("text", help="Spoken or typed request")

    wakeword = sub.add_parser("wakeword", help="Local wake-word diagnostics and offline evaluation")
    wake_sub = wakeword.add_subparsers(dest="wakeword_command", required=True)
    wake_sub.add_parser("doctor", help="Check local wake-word provider readiness")
    wake_sub.add_parser("models", help="List configured wake-word model paths and keywords")
    evaluate = wake_sub.add_parser("evaluate", help="Evaluate a WAV file with the local detector")
    evaluate.add_argument("--file", type=Path, required=True, help="WAV file to evaluate")
    evaluate.add_argument("--model", help="Override wakeword.model_path")
    evaluate.add_argument("--keywords", help="Override wakeword.keywords_file")
    evaluate.add_argument("--threshold", type=float, help="Override detection threshold")
    evaluate.add_argument("--provider", help="Override wake-word provider")
    bench = wake_sub.add_parser("benchmark", help="Measure offline or streaming detector cost")
    bench.add_argument("--manifest", type=Path, help="Dataset manifest for offline evaluation")
    bench.add_argument("--seconds", type=float, default=30.0, help="Streaming benchmark duration")
    bench.add_argument("--split", default="validation")
    bench.add_argument("--file", type=Path, help="Optional WAV used as the streaming source")
    bench.add_argument(
        "--realtime",
        action="store_true",
        help="Pace streaming frames at the audio clock for resource measurement",
    )
    calibrate = wake_sub.add_parser(
        "calibrate", help="Sweep thresholds on the validation split only"
    )
    calibrate.add_argument("--manifest", type=Path, required=True)
    calibrate.add_argument("--split", default="validation")
    listen_wake = wake_sub.add_parser(
        "listen",
        help="Explicitly open the microphone for local wake-word listening",
    )
    listen_wake.add_argument(
        "--converse",
        action="store_true",
        help="After activation, run the full conversation pipeline",
    )
    listen_wake.add_argument("--seconds", type=float, default=15.0)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    overrides: dict[str, Any] = {}
    if args.log_level:
        overrides.setdefault("logging", {})["level"] = args.log_level
    if getattr(args, "host", None):
        overrides.setdefault("server", {})["host"] = args.host
    if getattr(args, "port", None):
        overrides.setdefault("server", {})["port"] = args.port
    if getattr(args, "provider", None):
        overrides.setdefault("stt", {})["provider"] = args.provider
    try:
        settings = load_settings(config_path=args.config, cli_overrides=overrides)
    except ConfigurationError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2
    setup_logging(settings.logging)
    try:
        return asyncio.run(_dispatch(args, settings))
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130
    except MockingbirdError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


async def _dispatch(args: argparse.Namespace, settings: Any) -> int:
    command = args.command
    if command == "doctor":
        return await cmd_doctor(settings)
    if command == "serve":
        return await cmd_serve(settings)
    if command == "chat":
        return await cmd_chat(settings, once=args.once)
    if command == "listen":
        return await cmd_listen(settings, wav_path=args.file)
    if command == "speak":
        return await cmd_speak(settings, args.text)
    if command == "devices":
        return cmd_devices()
    if command == "status":
        return await cmd_status(settings)
    if command == "benchmark":
        return await cmd_benchmark(settings, iterations=args.iterations)
    if command == "simulate":
        return await cmd_simulate(settings, wav_path=args.file)
    if command == "intend":
        return await cmd_intend(settings, args.text)
    if command == "wakeword":
        return await cmd_wakeword(args, settings)
    print(f"unknown command: {command}", file=sys.stderr)
    return 2


async def cmd_doctor(settings: Any) -> int:
    print(f"Mockingbird {DISPLAY_VERSION}")
    print(f"config: {settings.config_path or 'defaults'}")
    print(f"audio backend: {settings.audio.backend}")
    print(f"stt provider: {settings.stt.provider}")
    print(f"llm provider: {settings.llm.provider}")
    print(f"tts provider: {settings.tts.provider}")
    print(f"privacy retain_audio: {settings.privacy.retain_audio}")
    print(f"bind: {settings.server.host}:{settings.server.port}")
    registry = build_registry(settings)
    appliance = Appliance(settings, registry=registry)
    try:
        status = await appliance.refresh_health()
    finally:
        await appliance.stop()
    failures = 0
    for kind, info in status.items():
        mark = "ok" if info["available"] else "UNAVAILABLE"
        if not info["available"] and kind in {"stt", "llm", "tts"}:
            failures += 1
        print(f"{kind}: {info['provider']} [{mark}] {info['detail']}")
    if settings.audio.backend == "alsa":
        ok, detail = microphone_accessible(settings.audio.capture_device)
        print(f"microphone: {'ok' if ok else 'UNAVAILABLE'} {detail}")
        if not ok:
            failures += 1
    else:
        print("microphone: mock backend; physical capture not required")
    if failures:
        print("doctor found unavailable mandatory providers")
        return 1
    print("doctor completed without mandatory provider failures")
    return 0


async def cmd_serve(settings: Any) -> int:
    import uvicorn

    from mockingbird.api.app import create_app

    appliance = Appliance(settings)
    await appliance.start()
    await appliance.start_idle_loop()
    app = create_app(settings, appliance)
    config = uvicorn.Config(
        app,
        host=settings.server.host,
        port=settings.server.port,
        log_level=settings.logging.level.lower(),
        timeout_keep_alive=5,
    )
    server = uvicorn.Server(config)
    try:
        await server.serve()
    finally:
        await appliance.stop()
    return 0


async def cmd_chat(settings: Any, once: str | None) -> int:
    appliance = Appliance(settings)
    await appliance.start()
    try:
        if once:
            print(await appliance.chat_text(once))
            return 0
        print("Mockingbird chat. Type /quit to exit.")
        while True:
            try:
                text = (await asyncio.to_thread(input, "you> ")).strip()
            except EOFError:
                break
            if not text:
                continue
            if text in {"/quit", "/exit"}:
                break
            reply = await appliance.chat_text(text)
            print(f"mockingbird> {reply}")
    finally:
        await appliance.stop()
    return 0


async def cmd_listen(settings: Any, wav_path: Path | None) -> int:
    appliance = Appliance(settings)
    await appliance.start()
    try:
        if wav_path is not None:
            audio = load_wav(wav_path, max_bytes=settings.audio.max_upload_bytes)
        else:
            audio = await appliance.capture.record(max_seconds=settings.audio.max_utterance_seconds)
        result = await appliance.registry.stt.transcribe(audio, language=settings.stt.language)
        print(
            json.dumps(
                {
                    "text": result.text,
                    "language": result.language,
                    "duration": result.duration,
                    "provider": result.provider,
                    "model": result.model,
                    "latency_ms": result.latency_ms,
                    "confidence": result.confidence,
                },
                indent=2,
            )
        )
        return 0
    finally:
        await appliance.stop()


async def cmd_speak(settings: Any, text: str) -> int:
    appliance = Appliance(settings)
    await appliance.start()
    try:
        await appliance.speak_text(text)
        print(f"spoke via {settings.tts.provider}: {text}")
        return 0
    finally:
        await appliance.stop()


def cmd_devices() -> int:
    print("capture:")
    for device in list_devices("capture"):
        print(f"  {device.backend:12} {device.identifier:28} {device.name}")
    print("playback:")
    for device in list_devices("playback"):
        print(f"  {device.backend:12} {device.identifier:28} {device.name}")
    return 0


async def cmd_status(settings: Any) -> int:
    appliance = Appliance(settings)
    try:
        status = await appliance.refresh_health()
        print(json.dumps({"state": appliance.state.value, "providers": status}, indent=2))
        return 0
    finally:
        await appliance.stop()


async def cmd_benchmark(settings: Any, iterations: int) -> int:
    samples: list[float] = []
    for _ in range(max(1, iterations)):
        appliance = Appliance(settings)
        await appliance.start()
        started = time.perf_counter()
        try:
            await appliance.simulate()
        finally:
            await appliance.stop()
        samples.append(time.perf_counter() - started)
    samples.sort()
    median = samples[len(samples) // 2]
    p95 = samples[min(len(samples) - 1, int(len(samples) * 0.95))]
    print(
        json.dumps(
            {
                "iterations": len(samples),
                "median_seconds": median,
                "p95_seconds": p95,
                "samples": samples,
                "note": "Simulated pipeline timings are not physical appliance measurements.",
            },
            indent=2,
        )
    )
    return 0


async def cmd_simulate(settings: Any, wav_path: Path | None) -> int:
    appliance = Appliance(settings)
    await appliance.start()
    try:
        snap = await appliance.run_conversation(wav_path=wav_path, trigger="simulate")
        print(
            json.dumps(
                {
                    "state": snap.state,
                    "transcript": snap.transcript,
                    "response": snap.response,
                    "simulated": True,
                    "demo_mode": snap.demo_mode,
                    "providers": {
                        "stt": settings.stt.provider,
                        "llm": settings.llm.provider,
                        "tts": settings.tts.provider,
                        "audio": settings.audio.backend,
                        "monitoring": "mock" if not settings.monitoring.enabled else "prometheus",
                    },
                },
                indent=2,
            )
        )
        return 0 if snap.state == "IDLE" else 1
    finally:
        await appliance.stop()


async def cmd_intend(settings: Any, text: str) -> int:
    appliance = Appliance(settings)
    await appliance.start()
    try:
        result = await appliance.household.handle_text(text, source="cli")
        print(json.dumps(result, indent=2, default=str))
        return 0 if result.get("handled") else 1
    finally:
        await appliance.stop()


async def cmd_wakeword(args: argparse.Namespace, settings: Any) -> int:
    from mockingbird.providers.wakeword.base import build_wakeword
    from mockingbird.wakeword.evaluate import evaluate_wav
    from mockingbird.wakeword.harness import evaluate_manifest, threshold_sweep

    command = args.wakeword_command
    if command == "doctor":
        provider = build_wakeword(settings.wakeword)
        health = provider.health()
        print(f"provider: {health.name}")
        print(f"enabled: {settings.wakeword.enabled}")
        print(f"available: {health.available}")
        print(f"detail: {health.detail}")
        print(f"model_path: {settings.wakeword.model_path}")
        print(f"keywords_file: {settings.wakeword.keywords_file}")
        print("audio remains local; this command does not open the microphone")
        closer = getattr(provider, "close", None)
        if callable(closer):
            closer()
        return 0 if health.available or settings.wakeword.provider == "disabled" else 1
    if command == "models":
        print(
            json.dumps(
                {
                    "provider": settings.wakeword.provider,
                    "enabled": settings.wakeword.enabled,
                    "phrase": settings.wakeword.phrase,
                    "model_path": settings.wakeword.model_path,
                    "keywords_file": settings.wakeword.keywords_file,
                    "threshold": settings.wakeword.threshold,
                    "keywords_score": settings.wakeword.keywords_score,
                    "bundled_keywords": [
                        "config/keywords/mockingbird.txt",
                        "config/keywords/hey-mockingbird.txt",
                        "config/keywords/mockingbird-both.txt",
                        "config/keywords/hey-jarvis.txt",
                    ],
                },
                indent=2,
            )
        )
        return 0
    if command == "evaluate":
        if args.model:
            settings.wakeword.model_path = args.model
        if args.keywords:
            settings.wakeword.keywords_file = args.keywords
        if args.threshold is not None:
            settings.wakeword.threshold = args.threshold
        if args.provider:
            settings.wakeword.provider = args.provider
        report = evaluate_wav(settings, args.file)
        print(json.dumps(report, indent=2))
        return 0 if report["health"]["available"] else 1
    if command == "benchmark":
        if args.manifest:
            report = evaluate_manifest(settings, args.manifest, split=args.split)
            summary = {key: value for key, value in report.items() if key != "items"}
            print(json.dumps(summary, indent=2))
            return 0
        return await cmd_wakeword_stream_benchmark(
            settings,
            seconds=args.seconds,
            wav_path=args.file,
            realtime=args.realtime,
        )
    if command == "calibrate":
        if args.split == "test":
            print("refusing to calibrate against the held-out test split", file=sys.stderr)
            return 2
        report = threshold_sweep(settings, args.manifest, split=args.split)
        print(json.dumps(report, indent=2))
        return 0
    if command == "listen":
        return await cmd_wakeword_listen(settings, converse=args.converse, seconds=args.seconds)
    print(f"unknown wakeword command: {command}", file=sys.stderr)
    return 2


def _current_rss_mib() -> float:
    status = Path("/proc/self/status")
    if status.is_file():
        for line in status.read_text(encoding="utf-8").splitlines():
            if line.startswith("VmRSS:"):
                parts = line.split()
                return float(parts[1]) / 1024.0
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


async def cmd_wakeword_stream_benchmark(
    settings: Any,
    *,
    seconds: float,
    wav_path: Path | None = None,
    realtime: bool = False,
) -> int:
    import os
    import resource

    from mockingbird.audio.wav import load_wav, silence
    from mockingbird.providers.wakeword.base import build_wakeword
    from mockingbird.wakeword.evaluate import OFFLINE_WAV_MAX_BYTES, frames_from_buffer

    provider = build_wakeword(settings.wakeword)
    frame_ms = settings.wakeword.detector_frame_ms
    if wav_path is not None:
        buffer = load_wav(wav_path, max_bytes=OFFLINE_WAV_MAX_BYTES)
        duration = buffer.duration_seconds
        source = str(wav_path)
    else:
        duration = max(1.0, seconds)
        buffer = silence(duration)
        source = "silence"
    frames = frames_from_buffer(buffer, frame_ms)
    rss_before = _current_rss_mib()
    rss_samples = [rss_before]
    cpu0 = os.times()
    wall0 = time.perf_counter()
    detections = 0
    infer: list[float] = []
    reset = getattr(provider, "reset", None)
    if callable(reset):
        reset()
    frame_period = frame_ms / 1000.0
    next_deadline = time.perf_counter()
    for index, frame in enumerate(frames):
        started = time.perf_counter()
        event = provider.process(frame)
        infer.append(time.perf_counter() - started)
        if event.detected:
            detections += 1
            if callable(reset):
                reset()
        if index % 100 == 0:
            rss_samples.append(_current_rss_mib())
        if realtime:
            next_deadline += frame_period
            delay = next_deadline - time.perf_counter()
            if delay > 0:
                await asyncio.sleep(delay)
    wall = time.perf_counter() - wall0
    cpu1 = os.times()
    cpu_seconds = (cpu1.user + cpu1.system) - (cpu0.user + cpu0.system)
    cores = os.cpu_count() or 1
    rss_after = _current_rss_mib()
    rss_peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    rss_samples.append(rss_after)
    report = {
        "provider": provider.name,
        "source": source,
        "realtime": realtime,
        "duration_seconds": duration,
        "frames": len(frames),
        "detections": detections,
        "processing_seconds": wall,
        "real_time_factor": wall / duration if duration else 0.0,
        "mean_frame_latency_seconds": (sum(infer) / len(infer)) if infer else 0.0,
        "max_frame_latency_seconds": max(infer) if infer else 0.0,
        "cpu_percent_one_core": (cpu_seconds / wall) * 100.0 if wall else 0.0,
        "cpu_percent_host": ((cpu_seconds / wall) * 100.0 / cores) if wall else 0.0,
        "host_cores": cores,
        "rss_mib_before": rss_before,
        "rss_mib_after": rss_after,
        "rss_mib_peak": rss_peak,
        "rss_mib_max_sample": max(rss_samples),
        "rss_mib_growth": rss_after - rss_before,
        "health": provider.health().detail,
        "note": (
            "Streaming resource benchmark; not physical microphone acceptance. "
            "CPU percent of one core is process CPU time divided by wall time."
        ),
    }
    print(json.dumps(report, indent=2))
    available = provider.health().available or settings.wakeword.provider == "disabled"
    closer = getattr(provider, "close", None)
    if callable(closer):
        closer()
    return 0 if available else 1


async def cmd_wakeword_listen(settings: Any, *, converse: bool, seconds: float) -> int:
    from mockingbird.providers.wakeword.base import build_wakeword, wakeword_enabled

    if settings.audio.backend == "alsa":
        print("MICROPHONE CAPTURE IS ACTIVE. Audio stays on this device.")
        print("Wake-word processing is local. Ambient audio is not transmitted.")
    else:
        print("Mock audio backend; physical microphone is not opened.")
    if not converse:
        print("Full conversation is disabled. Use --converse to submit audio after activation.")
    provider = build_wakeword(settings.wakeword)
    health = provider.health()
    if not health.available:
        print(f"detector unavailable: {health.detail}", file=sys.stderr)
        return 1
    appliance = Appliance(settings)
    await appliance.start()
    try:
        await appliance.capture.start_stream(frame_ms=settings.vad.frame_ms)
        deadline = time.monotonic() + max(1.0, seconds)
        detected = False
        while time.monotonic() < deadline:
            frame = await appliance.capture.read_frame(frame_ms=settings.vad.frame_ms)
            event = provider.process(frame)
            if event.detected:
                detected = True
                print(
                    json.dumps(
                        {
                            "detected": True,
                            "phrase": event.phrase,
                            "confidence": event.confidence,
                            "metadata": event.metadata,
                        }
                    )
                )
                if converse:
                    if not wakeword_enabled(settings.wakeword):
                        print("wake word is not enabled in configuration", file=sys.stderr)
                        return 2
                    await appliance.run_conversation(trigger="wakeword")
                break
        if not detected:
            print(json.dumps({"detected": False}))
        return 0
    finally:
        await appliance.capture.close()
        closer = getattr(provider, "close", None)
        if callable(closer):
            closer()
        await appliance.stop()
