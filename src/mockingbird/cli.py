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
