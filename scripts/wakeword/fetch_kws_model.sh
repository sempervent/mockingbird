#!/usr/bin/env bash
# Fetch the Apache-2.0 sherpa-onnx English KWS model into var/ (not Git).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DEST="$ROOT/var/wakeword/models"
mkdir -p "$DEST"
ARCHIVE="$DEST/kws.tar.bz2"
URL="https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01.tar.bz2"
EXPECTED="f170013b4716e41b62b9bfd809687c207cef798ef9bc6534d524e17af9b6561a"
if [[ ! -f "$ARCHIVE" ]]; then
  curl -fL --retry 3 -o "$ARCHIVE" "$URL"
fi
ACTUAL="$(sha256sum "$ARCHIVE" | awk '{print $1}')"
if [[ "$ACTUAL" != "$EXPECTED" ]]; then
  echo "checksum mismatch: $ACTUAL" >&2
  exit 1
fi
tar -xjf "$ARCHIVE" -C "$DEST"
echo "model ready: $DEST/sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01"
