#!/usr/bin/env python3
"""Verify exact ISA and forbidden macros in the native x86 shim action graph."""
import json
import sys

WEBRTC = "third-party/webrtc/webrtc/"
CRC32C = "third-party/webrtc/crc32c/third_party/crc32c/src/"
AVX2 = {WEBRTC + name for name in (
    "common_audio/fir_filter_avx2.cc",
    "common_audio/resampler/sinc_resampler_avx2.cc",
    "modules/audio_processing/aec3/adaptive_fir_filter_avx2.cc",
    "modules/audio_processing/aec3/adaptive_fir_filter_erl_avx2.cc",
    "modules/audio_processing/aec3/fft_data_avx2.cc",
    "modules/audio_processing/aec3/matched_filter_avx2.cc",
    "modules/audio_processing/aec3/vector_math_avx2.cc",
    "modules/audio_processing/agc2/rnn_vad/vector_math_avx2.cc",
)}
SSE2 = {WEBRTC + name for name in (
    "common_audio/fir_filter_sse.cc",
    "common_audio/resampler/sinc_resampler_sse.cc",
    "common_audio/third_party/ooura/fft_size_128/ooura_fft_sse2.cc",
)}
CRC = CRC32C + "crc32c_sse42.cc"


def arguments(action):
    param = {f["execPath"]: f["arguments"] for f in action.get("paramFiles", [])}
    expanded = []
    for token in action.get("arguments", []):
        if token.startswith("@"):
            if token[1:] not in param:
                raise ValueError("missing compile parameter file: " + token)
            expanded.extend(param[token[1:]])
        else:
            expanded.append(token)
    if any(token.startswith("@") for token in expanded):
        raise ValueError("nested compile parameter file is not supported")
    return expanded


def check(graph):
    seen = set()
    for action in graph["actions"]:
        if action["mnemonic"] != "CppCompile":
            continue
        args = arguments(action)
        # Bazel emits actual per-action argv; allow both spellings of -D.
        macros = {arg[2:].split("=", 1)[0] for arg in args if arg.startswith("-D") and len(arg) > 2}
        macros.update(args[i + 1].split("=", 1)[0] for i, arg in enumerate(args[:-1]) if arg == "-D")
        if macros & {"TGCALLS_ALLOW_EXTERNAL_WASM_CORE", "TGCALLS_ALLOW_TEST_KNOBS"}:
            raise ValueError("native shim uses developer test macros")
        isa = set(args) & {"-mavx2", "-mfma", "-msse4.2"}
        if args.count("-c") != 1 or args.index("-c") == len(args) - 1:
            if isa or any(arg.startswith((WEBRTC, CRC32C)) for arg in args):
                raise ValueError("cannot identify compile source")
            continue
        source = args[args.index("-c") + 1]
        if source.startswith(WEBRTC) and macros & {
            "WEBRTC_ARCH_ARM64", "WEBRTC_HAS_NEON", "LIBYUV_NEON", "WEBRTC_ENABLE_AVX2"
        }:
            raise ValueError("unexpected WebRTC architecture or dispatch macro: " + source)
        expected = {"-mavx2", "-mfma"} if source in AVX2 else {"-msse4.2"} if source == CRC else set()
        if isa != expected:
            raise ValueError("incorrect per-source ISA flags: " + source)
        seen.add(source)
    missing = (AVX2 | SSE2 | {CRC}) - seen
    if missing:
        raise ValueError("missing optimized compile actions: " + ", ".join(sorted(missing)))


if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        check(json.load(f))
    print("PASS native x86 compile graph: exact SIMD objects, scoped flags, no developer macros")
