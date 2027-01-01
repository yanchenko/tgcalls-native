import importlib.util
import pathlib
import unittest

spec = importlib.util.spec_from_file_location("check_x86_actions", pathlib.Path(__file__).with_name("check-x86-compile-actions.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

PREFIX = "third-party/webrtc/webrtc/"
AVX2 = [
    PREFIX + path for path in (
        "common_audio/fir_filter_avx2.cc",
        "common_audio/resampler/sinc_resampler_avx2.cc",
        "modules/audio_processing/aec3/adaptive_fir_filter_avx2.cc",
        "modules/audio_processing/aec3/adaptive_fir_filter_erl_avx2.cc",
        "modules/audio_processing/aec3/fft_data_avx2.cc",
        "modules/audio_processing/aec3/matched_filter_avx2.cc",
        "modules/audio_processing/aec3/vector_math_avx2.cc",
        "modules/audio_processing/agc2/rnn_vad/vector_math_avx2.cc",
    )
]
CRC = "third-party/webrtc/crc32c/third_party/crc32c/src/crc32c_sse42.cc"
SSE2 = [
    PREFIX + path for path in (
        "common_audio/fir_filter_sse.cc",
        "common_audio/resampler/sinc_resampler_sse.cc",
        "common_audio/third_party/ooura/fft_size_128/ooura_fft_sse2.cc",
    )
]

def action(path, *flags):
    return {"mnemonic": "CppCompile", "arguments": ["/usr/bin/clang", *flags, "-c", path]}

def graph():
    return {"actions": [action(path, "-mavx2", "-mfma") for path in AVX2]
            + [action(path) for path in SSE2]
            + [action(CRC, "-msse4.2"), action(PREFIX + "rtc_base/cpu_info.cc")]}

class CompileActions(unittest.TestCase):
    def test_native_fallback_with_isolated_optimized_objects(self):
        m.check(graph())

    def test_missing_required_optimized_object(self):
        data = graph()
        data["actions"].pop(0)
        with self.assertRaises(ValueError):
            m.check(data)

    def test_leaked_avx2_into_generic_cpu_dispatch(self):
        data = graph()
        data["actions"][-1]["arguments"].insert(1, "-mavx2")
        with self.assertRaises(ValueError):
            m.check(data)

    def test_leaked_crc_flag_into_generic_webrtc(self):
        data = graph()
        data["actions"][-1]["arguments"].insert(1, "-msse4.2")
        with self.assertRaises(ValueError):
            m.check(data)

    def test_leaked_avx2_outside_webrtc(self):
        data = graph()
        data["actions"].append(action("submodules/TgVoipWebrtc/tgcalls/tgcalls/Instance.cpp",
                                      "-mavx2", "-mfma"))
        with self.assertRaises(ValueError):
            m.check(data)

    def test_unidentifiable_source_with_isa_flag(self):
        data = graph()
        data["actions"].append({"mnemonic": "CppCompile", "arguments": ["clang", "-msse4.2"]})
        with self.assertRaises(ValueError):
            m.check(data)

    def test_runtime_enable_avx2_is_not_part_of_first_candidate(self):
        data = graph()
        data["actions"][-1]["arguments"].insert(1, "-DWEBRTC_ENABLE_AVX2=1")
        with self.assertRaises(ValueError):
            m.check(data)

    def test_wrong_architecture_neon(self):
        data = graph()
        data["actions"][-1]["arguments"].insert(1, "-DWEBRTC_HAS_NEON")
        with self.assertRaises(ValueError):
            m.check(data)

    def test_missing_fma_flag(self):
        data = graph()
        data["actions"][0]["arguments"].remove("-mfma")
        with self.assertRaises(ValueError):
            m.check(data)

    def test_missing_crc_flag(self):
        data = graph()
        data["actions"][-2]["arguments"].remove("-msse4.2")
        with self.assertRaises(ValueError):
            m.check(data)

    def test_refuse_developer_macros_even_outside_webrtc(self):
        data = graph()
        data["actions"].append(action("submodules/TgVoipWebrtc/tgcalls/tgcalls/Instance.cpp",
                                      "-DTGCALLS_ALLOW_EXTERNAL_WASM_CORE=1"))
        with self.assertRaises(ValueError):
            m.check(data)

    def test_expand_bazel_parameter_file(self):
        data = graph()
        a = data["actions"][0]
        args = a["arguments"][1:]
        a["arguments"] = [a["arguments"][0], "@out/params"]
        a["paramFiles"] = [{"execPath": "out/params", "arguments": args}]
        m.check(data)


    def test_nested_unresolved_parameter_file_refused(self):
        data = graph()
        a = data["actions"][0]
        args = a["arguments"][1:]
        a["arguments"] = [a["arguments"][0], "@out/params"]
        a["paramFiles"] = [{"execPath": "out/params", "arguments": [*args, "@out/hidden"]}]
        with self.assertRaises(ValueError):
            m.check(data)

if __name__ == "__main__":
    unittest.main()
