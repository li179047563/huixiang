"""声音供应商适配层：克隆 / ASR / TTS / 样本质检。

未接真实供应商时使用 MockVoiceProvider，所有结果明确标注 mock，
绝不伪装成真实克隆/转写/合成。接真实供应商时实现 VoiceProvider Protocol，
并以环境变量 VOICE_PROVIDER=<name> 切换（在 get_provider 中注册）。
"""
import hashlib
import os
from dataclasses import dataclass
from typing import Protocol


@dataclass
class QcResult:
    passed: bool
    mock: bool
    duration_ok: bool
    noise_level: str  # low / medium / high
    single_speaker: bool
    snr_db: float | None
    reasons: list[str]

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "mock": self.mock,
            "duration_ok": self.duration_ok,
            "noise_level": self.noise_level,
            "single_speaker": self.single_speaker,
            "snr_db": self.snr_db,
            "reasons": self.reasons,
        }


@dataclass
class CloneResult:
    provider_voice_id: str
    mock: bool


@dataclass
class TranscriptionResult:
    text: str
    confidence: float
    mock: bool


@dataclass
class SynthesisResult:
    storage_ref: str
    duration_seconds: float
    mock: bool


class VoiceProvider(Protocol):
    name: str
    is_mock: bool

    def qc_sample(
        self, storage_ref: str, duration_seconds: float | None, content_type: str | None
    ) -> QcResult: ...

    def clone_voice(self, sample_storage_ref: str, authorization_id: str) -> CloneResult: ...

    def transcribe(self, storage_ref: str) -> TranscriptionResult: ...

    def synthesize(self, provider_voice_id: str, text: str) -> SynthesisResult: ...


# 样本质检阈值（真实供应商接入后以其要求为准）
MIN_SAMPLE_SECONDS = 10
MAX_SAMPLE_SECONDS = 600


class MockVoiceProvider:
    """明确标注的 mock 实现：只做元信息层面的确定性校验，不处理真实音频。"""

    name = "mock"
    is_mock = True

    def qc_sample(self, storage_ref, duration_seconds, content_type) -> QcResult:
        reasons: list[str] = []
        duration_ok = True
        if duration_seconds is None:
            duration_ok = False
            reasons.append("缺少时长信息")
        elif duration_seconds < MIN_SAMPLE_SECONDS:
            duration_ok = False
            reasons.append(f"样本太短（需 ≥{MIN_SAMPLE_SECONDS} 秒）")
        elif duration_seconds > MAX_SAMPLE_SECONDS:
            duration_ok = False
            reasons.append(f"样本太长（需 ≤{MAX_SAMPLE_SECONDS} 秒）")
        if content_type and not content_type.startswith("audio/"):
            reasons.append("文件类型不是音频")
        passed = duration_ok and not reasons
        return QcResult(
            passed=passed,
            mock=True,
            duration_ok=duration_ok,
            # 以下为 mock 占位值，未做真实噪音/说话人检测
            noise_level="low",
            single_speaker=True,
            snr_db=28.5,
            reasons=reasons,
        )

    def clone_voice(self, sample_storage_ref, authorization_id) -> CloneResult:
        digest = hashlib.sha256(
            f"{sample_storage_ref}|{authorization_id}".encode()
        ).hexdigest()[:16]
        return CloneResult(provider_voice_id=f"mock-voice-{digest}", mock=True)

    def transcribe(self, storage_ref) -> TranscriptionResult:
        return TranscriptionResult(
            text="（mock 转写：尚未接入真实 ASR 供应商）",
            confidence=0.0,
            mock=True,
        )

    def synthesize(self, provider_voice_id, text) -> SynthesisResult:
        digest = hashlib.sha256(f"{provider_voice_id}|{text}".encode()).hexdigest()[:16]
        # 中文约 5 字/秒估算时长
        duration = max(len(text) / 5.0, 1.0)
        return SynthesisResult(
            storage_ref=f"mock://tts/{digest}.mp3",
            duration_seconds=round(duration, 2),
            mock=True,
        )


def get_provider() -> VoiceProvider:
    name = os.getenv("VOICE_PROVIDER", "mock")
    if name == "mock":
        return MockVoiceProvider()
    # TODO: 接入真实供应商后在此注册，如 if name == "tencent": return TencentVoiceProvider()
    raise RuntimeError(f"未知的声音供应商: {name}（目前仅支持 mock）")
