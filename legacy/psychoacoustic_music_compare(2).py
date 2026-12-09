#!/usr/bin/env python3
"""
Psychoacoustic and auditory-texture comparison for two mastered music files.

The script combines:
  * ITU-style integrated loudness matching via pyloudnorm
  * MoSQITo stationary Zwicker loudness (ISO 532-1 method)
  * MoSQITo DIN 45692 sharpness
  * MoSQITo Daniel-Weber roughness on selected 1-second windows
  * ERB-spaced auditory-band descriptors
  * spectral entropy, occupancy, temporal stability and transient flux
  * short-time mid/side warmth, presence and air ratios

Important calibration note:
Master files are not calibrated microphone recordings in pascals. For the
MoSQITo window comparison, each complete song is globally scaled to an
80 dB SPL-equivalent RMS level. Therefore loudness, sharpness and roughness
are best treated as RELATIVE A/B values, not certified acoustic measurements.

Dependencies:
  numpy scipy soundfile librosa matplotlib pyloudnorm mosqito

Example:
  python psychoacoustic_music_compare.py target.wav reference.wav \
      --output-prefix /mnt/data/my_comparison
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import pickle
import subprocess
import sys
import tempfile
import warnings
from dataclasses import dataclass
from typing import Any

import librosa
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pyloudnorm as pyln
import soundfile as sf
from mosqito import loudness_zwst, roughness_dw, sharpness_din_st
from scipy.signal import resample_poly

EPS = 1e-20


@dataclass
class AudioData:
    path: str
    samples: np.ndarray
    sample_rate: int
    integrated_lufs: float


def read_audio(path: str) -> AudioData:
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    y, sr = sf.read(path, always_2d=True)
    y = y.astype(np.float64, copy=False)
    if y.shape[1] == 1:
        y = np.repeat(y, 2, axis=1)
    meter = pyln.Meter(sr)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        lufs = float(meter.integrated_loudness(y))
    return AudioData(os.path.abspath(path), y, int(sr), lufs)


def resample_audio(y: np.ndarray, source_sr: int, target_sr: int) -> np.ndarray:
    if source_sr == target_sr:
        return y
    g = math.gcd(int(source_sr), int(target_sr))
    return resample_poly(y, target_sr // g, source_sr // g, axis=0)


def summarize(values: np.ndarray) -> dict[str, float]:
    values = np.asarray(values, dtype=np.float64)
    values = values[np.isfinite(values)]
    if values.size == 0:
        return {k: float("nan") for k in ("median", "p10", "p90", "p95", "std")}
    return {
        "median": float(np.median(values)),
        "p10": float(np.percentile(values, 10)),
        "p90": float(np.percentile(values, 90)),
        "p95": float(np.percentile(values, 95)),
        "std": float(np.std(values)),
    }


def hz_to_erb(hz: np.ndarray | float) -> np.ndarray:
    return 21.4 * np.log10(1.0 + 0.00437 * np.asarray(hz, dtype=np.float64))


def erb_to_hz(erb: np.ndarray | float) -> np.ndarray:
    return (10.0 ** (np.asarray(erb, dtype=np.float64) / 21.4) - 1.0) / 0.00437


def erb_filterbank(
    freqs: np.ndarray,
    bands: int = 32,
    fmin: float = 30.0,
    fmax: float = 15000.0,
) -> tuple[np.ndarray, np.ndarray]:
    fmax = min(float(fmax), float(freqs[-1]) * 0.98)
    edges = erb_to_hz(np.linspace(hz_to_erb(fmin), hz_to_erb(fmax), bands + 2))
    fb = np.zeros((bands, len(freqs)), dtype=np.float64)
    centers = edges[1:-1]
    for i in range(bands):
        left, center, right = edges[i : i + 3]
        rise = (freqs - left) / max(center - left, EPS)
        fall = (right - freqs) / max(right - center, EPS)
        fb[i] = np.maximum(0.0, np.minimum(rise, fall))
    fb /= np.maximum(fb.sum(axis=1, keepdims=True), EPS)
    return fb, centers


def band_ratio_db(
    energy: np.ndarray,
    centers: np.ndarray,
    numerator: tuple[float, float],
    denominator: tuple[float, float],
) -> np.ndarray:
    a = (centers >= numerator[0]) & (centers < numerator[1])
    b = (centers >= denominator[0]) & (centers < denominator[1])
    return 10.0 * np.log10(
        (energy[a].sum(axis=0) + EPS) / (energy[b].sum(axis=0) + EPS)
    )


def modulation_ratio(
    envelopes: np.ndarray,
    frame_rate: float,
    lo_hz: float,
    hi_hz: float,
) -> np.ndarray:
    x = envelopes - envelopes.mean(axis=1, keepdims=True)
    if x.shape[1] < 16:
        return np.zeros(x.shape[0])
    window = np.hanning(x.shape[1])
    spectrum = np.abs(np.fft.rfft(x * window[None, :], axis=1)) ** 2
    mf = np.fft.rfftfreq(x.shape[1], d=1.0 / frame_rate)
    wanted = (mf >= lo_hz) & (mf < hi_hz)
    total = (mf >= 0.25) & (mf < min(frame_rate / 2.0, max(hi_hz * 2.0, 10.0)))
    return spectrum[:, wanted].sum(axis=1) / (spectrum[:, total].sum(axis=1) + EPS)


def auditory_features(mono: np.ndarray, sr: int) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    n_fft = 2048
    hop = 1024
    stft = librosa.stft(
        mono.astype(np.float32),
        n_fft=n_fft,
        hop_length=hop,
        win_length=n_fft,
        window="hann",
        center=True,
    )
    magnitude = np.abs(stft)
    power = magnitude**2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft)
    fb, centers = erb_filterbank(freqs)
    energy = fb @ power
    total = energy.sum(axis=0) + EPS
    distribution = energy / total[None, :]
    frame_level = 10.0 * np.log10(total)
    active = frame_level > np.percentile(frame_level, 20)
    if not np.any(active):
        active[:] = True

    energy = energy[:, active]
    distribution = distribution[:, active]
    total = total[active]

    entropy = -(distribution * np.log2(distribution + EPS)).sum(axis=0) / np.log2(
        distribution.shape[0]
    )
    occupancy = (10.0 * np.log10(distribution + EPS) > -20.0).sum(axis=0) / distribution.shape[0]

    d0, d1 = distribution[:, :-1], distribution[:, 1:]
    stability = (d0 * d1).sum(axis=0) / (
        np.sqrt((d0 * d0).sum(axis=0) * (d1 * d1).sum(axis=0)) + EPS
    )

    log_energy = 10.0 * np.log10(energy + EPS)
    positive_flux = np.sqrt(np.mean(np.maximum(np.diff(log_energy, axis=1), 0.0) ** 2, axis=0))

    crowd_500 = band_ratio_db(energy, centers, (400, 650), (180, 400))
    forwardness = band_ratio_db(energy, centers, (1500, 4000), (200, 1000))
    presence = band_ratio_db(energy, centers, (1800, 3200), (700, 1500))
    air = band_ratio_db(energy, centers, (7000, 14000), (1000, 4000))

    onset = librosa.onset.onset_strength(
        S=librosa.amplitude_to_db(magnitude, ref=np.max), sr=sr, hop_length=hop
    )
    contrast = librosa.feature.spectral_contrast(S=magnitude, sr=sr, n_fft=n_fft)
    flatness = librosa.feature.spectral_flatness(S=magnitude)[0]
    centroid = librosa.feature.spectral_centroid(S=magnitude, sr=sr)[0]

    envelopes = np.sqrt(energy + EPS)
    envelopes /= envelopes.mean(axis=1, keepdims=True) + EPS
    frame_rate = sr / hop
    fluct_proxy_bands = modulation_ratio(envelopes, frame_rate, 0.5, 8.0)
    weights = energy.mean(axis=1) + EPS

    metrics = {
        "auditory_entropy": summarize(entropy),
        "auditory_band_occupancy": summarize(occupancy),
        "auditory_temporal_stability": summarize(stability),
        "auditory_positive_flux": summarize(positive_flux),
        "five_hundred_hz_crowding_db": summarize(crowd_500),
        "upper_mid_forwardness_db": summarize(forwardness),
        "presence_1p8_3p2k_db": summarize(presence),
        "air_7_14k_db": summarize(air),
        "onset_strength": summarize(onset),
        "spectral_contrast_db": summarize(contrast.ravel()),
        "spectral_flatness": summarize(flatness),
        "spectral_centroid_hz": summarize(centroid),
        "fluctuation_strength_proxy": float(np.average(fluct_proxy_bands, weights=weights)),
    }
    curves = {
        "centers_hz": centers,
        "mean_auditory_distribution": np.average(distribution, axis=1, weights=total),
    }
    return metrics, curves


def spatial_features(mid: np.ndarray, side: np.ndarray, sr: int) -> dict[str, Any]:
    n_fft = 2048
    hop = 1024
    pm = np.abs(librosa.stft(mid.astype(np.float32), n_fft=n_fft, hop_length=hop)) ** 2
    ps = np.abs(librosa.stft(side.astype(np.float32), n_fft=n_fft, hop_length=hop)) ** 2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft)
    output: dict[str, Any] = {}
    for label, lo, hi in (
        ("warmth_150_1000", 150, 1000),
        ("presence_1_4k", 1000, 4000),
        ("air_4_14k", 4000, 14000),
    ):
        mask = (freqs >= lo) & (freqs < hi)
        ratio = 10.0 * np.log10(
            (ps[mask].sum(axis=0) + EPS) / (pm[mask].sum(axis=0) + EPS)
        )
        output[label + "_side_to_mid_db"] = summarize(ratio)
    return output


def select_windows(mono: np.ndarray, sr: int, seconds: float = 1.0) -> list[float]:
    """Return six identical normalized song positions for a fair A/B sample."""
    duration = len(mono) / sr
    fractions = (0.12, 0.28, 0.44, 0.60, 0.76, 0.90)
    return [
        float(max(0.0, min(duration - seconds, fraction * duration - seconds / 2.0)))
        for fraction in fractions
    ]


def standards_windows(audio: AudioData) -> dict[str, Any]:
    mono = audio.samples.mean(axis=1)
    # Global calibration to 80 dB SPL-equivalent RMS (0.2 Pa).
    mono_pa = mono * (0.2 / (np.sqrt(np.mean(mono**2)) + EPS))
    starts = select_windows(mono_pa, audio.sample_rate, seconds=1.0)
    rows: list[dict[str, float]] = []

    for start in starts:
        a = int(start * audio.sample_rate)
        b = a + audio.sample_rate
        segment_48k = mono_pa[a:b]
        if len(segment_48k) < audio.sample_rate:
            continue

        loudness = float(loudness_zwst(segment_48k, audio.sample_rate)[0])
        sharpness = float(sharpness_din_st(segment_48k, audio.sample_rate))

        # Roughness is the slowest metric. Downsample only this 1-second window.
        # Both files receive identical processing, so the comparison remains consistent.
        rough_segment = resample_audio(segment_48k[:, None], audio.sample_rate, 24000)[:, 0]
        rough_values = np.asarray(roughness_dw(rough_segment, 24000)[0], dtype=np.float64)
        if rough_values.size > 3:
            rough_values = rough_values[1:-1]

        rows.append(
            {
                "start_sec": float(start),
                "loudness_sone": loudness,
                "sharpness_acum": sharpness,
                "roughness_asper_median": float(np.median(rough_values)),
                "roughness_asper_p90": float(np.percentile(rough_values, 90)),
            }
        )

    summary: dict[str, Any] = {}
    for key in (
        "loudness_sone",
        "sharpness_acum",
        "roughness_asper_median",
        "roughness_asper_p90",
    ):
        summary[key] = summarize(np.array([row[key] for row in rows]))
    return {"calibration": "Each complete song scaled to 80 dB SPL-equivalent RMS", "windows": rows, "summary": summary}


def analyze(audio: AudioData, feature_sr: int = 22050) -> dict[str, Any]:
    # Match digital loudness before the lightweight auditory-feature pass.
    gain_db = -14.0 - audio.integrated_lufs
    matched = audio.samples * 10.0 ** (gain_db / 20.0)
    fast = resample_audio(matched, audio.sample_rate, feature_sr)
    left, right = fast[:, 0], fast[:, 1]
    mid = (left + right) * 0.5
    side = (left - right) * 0.5

    auditory, curves = auditory_features(mid, feature_sr)
    spatial = spatial_features(mid, side, feature_sr)
    standards = standards_windows(audio)
    return {
        "path": audio.path,
        "duration_sec": float(len(audio.samples) / audio.sample_rate),
        "sample_rate": audio.sample_rate,
        "integrated_lufs": audio.integrated_lufs,
        "feature_level_match_gain_db": gain_db,
        "auditory": auditory,
        "spatial": spatial,
        "standards_windows": standards,
        "_curves": curves,
    }


def difference(target: Any, reference: Any) -> Any:
    if isinstance(target, dict) and isinstance(reference, dict):
        return {
            key: difference(target[key], reference[key])
            for key in target.keys() & reference.keys()
            if not key.startswith("_") and key not in {"path", "calibration", "windows"}
        }
    if isinstance(target, (int, float)) and isinstance(reference, (int, float)):
        return float(target - reference)
    return None


def strip_private(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: strip_private(v) for k, v in obj.items() if not k.startswith("_")}
    if isinstance(obj, list):
        return [strip_private(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return obj


def write_summary_csv(report: dict[str, Any], path: str) -> None:
    rows = []
    pairs = [
        ("auditory_entropy_median", ("auditory", "auditory_entropy", "median")),
        ("auditory_occupancy_median", ("auditory", "auditory_band_occupancy", "median")),
        ("temporal_stability_p10", ("auditory", "auditory_temporal_stability", "p10")),
        ("auditory_flux_p95", ("auditory", "auditory_positive_flux", "p95")),
        ("500hz_crowding_p95_db", ("auditory", "five_hundred_hz_crowding_db", "p95")),
        ("upper_mid_forwardness_p95_db", ("auditory", "upper_mid_forwardness_db", "p95")),
        ("presence_p95_db", ("auditory", "presence_1p8_3p2k_db", "p95")),
        ("air_median_db", ("auditory", "air_7_14k_db", "median")),
        ("onset_strength_p95", ("auditory", "onset_strength", "p95")),
        ("side_air_median_db", ("spatial", "air_4_14k_side_to_mid_db", "median")),
        ("sharpness_median_acum", ("standards_windows", "summary", "sharpness_acum", "median")),
        ("roughness_median_asper", ("standards_windows", "summary", "roughness_asper_median", "median")),
        ("roughness_p90_asper", ("standards_windows", "summary", "roughness_asper_p90", "median")),
    ]

    def get(root: dict[str, Any], keys: tuple[str, ...]) -> float:
        value: Any = root
        for key in keys:
            value = value[key]
        return float(value)

    for label, keys in pairs:
        target = get(report["target"], keys)
        reference = get(report["reference"], keys)
        rows.append((label, target, reference, target - reference))

    with open(path, "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["metric", "target", "reference", "target_minus_reference"])
        writer.writerows(rows)


def make_chart(target: dict[str, Any], reference: dict[str, Any], path: str) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(14, 9))

    tc = target["_curves"]
    rc = reference["_curves"]
    axes[0, 0].semilogx(
        tc["centers_hz"],
        10.0 * np.log10(tc["mean_auditory_distribution"] + EPS),
        label="Target",
    )
    axes[0, 0].semilogx(
        rc["centers_hz"],
        10.0 * np.log10(rc["mean_auditory_distribution"] + EPS),
        label="Reference",
    )
    axes[0, 0].set_title("Level-matched auditory-band distribution")
    axes[0, 0].set_xlabel("Frequency (Hz)")
    axes[0, 0].set_ylabel("Relative auditory energy (dB)")
    axes[0, 0].grid(True, alpha=0.3)
    axes[0, 0].legend()

    labels = ["Entropy", "Occupancy", "Stability p10", "Flux p95"]
    target_values = [
        target["auditory"]["auditory_entropy"]["median"],
        target["auditory"]["auditory_band_occupancy"]["median"],
        target["auditory"]["auditory_temporal_stability"]["p10"],
        target["auditory"]["auditory_positive_flux"]["p95"] / 20.0,
    ]
    reference_values = [
        reference["auditory"]["auditory_entropy"]["median"],
        reference["auditory"]["auditory_band_occupancy"]["median"],
        reference["auditory"]["auditory_temporal_stability"]["p10"],
        reference["auditory"]["auditory_positive_flux"]["p95"] / 20.0,
    ]
    x = np.arange(len(labels))
    width = 0.38
    axes[0, 1].bar(x - width / 2, target_values, width, label="Target")
    axes[0, 1].bar(x + width / 2, reference_values, width, label="Reference")
    axes[0, 1].set_xticks(x)
    axes[0, 1].set_xticklabels(labels, rotation=20, ha="right")
    axes[0, 1].set_title("Continuity and spectral filling")
    axes[0, 1].grid(True, axis="y", alpha=0.3)
    axes[0, 1].legend()

    labels = ["500 Hz p95", "Forward p95", "Presence p95", "Onset p95"]
    target_values = [
        target["auditory"]["five_hundred_hz_crowding_db"]["p95"],
        target["auditory"]["upper_mid_forwardness_db"]["p95"],
        target["auditory"]["presence_1p8_3p2k_db"]["p95"],
        target["auditory"]["onset_strength"]["p95"],
    ]
    reference_values = [
        reference["auditory"]["five_hundred_hz_crowding_db"]["p95"],
        reference["auditory"]["upper_mid_forwardness_db"]["p95"],
        reference["auditory"]["presence_1p8_3p2k_db"]["p95"],
        reference["auditory"]["onset_strength"]["p95"],
    ]
    axes[1, 0].bar(x - width / 2, target_values, width, label="Target")
    axes[1, 0].bar(x + width / 2, reference_values, width, label="Reference")
    axes[1, 0].set_xticks(x)
    axes[1, 0].set_xticklabels(labels, rotation=20, ha="right")
    axes[1, 0].set_title("Peak aggressiveness descriptors")
    axes[1, 0].grid(True, axis="y", alpha=0.3)
    axes[1, 0].legend()

    labels = ["Sharpness", "Rough median", "Rough peak", "Side air"]
    target_values = [
        target["standards_windows"]["summary"]["sharpness_acum"]["median"],
        target["standards_windows"]["summary"]["roughness_asper_median"]["median"],
        target["standards_windows"]["summary"]["roughness_asper_p90"]["median"],
        target["spatial"]["air_4_14k_side_to_mid_db"]["median"] / 10.0,
    ]
    reference_values = [
        reference["standards_windows"]["summary"]["sharpness_acum"]["median"],
        reference["standards_windows"]["summary"]["roughness_asper_median"]["median"],
        reference["standards_windows"]["summary"]["roughness_asper_p90"]["median"],
        reference["spatial"]["air_4_14k_side_to_mid_db"]["median"] / 10.0,
    ]
    axes[1, 1].bar(x - width / 2, target_values, width, label="Target")
    axes[1, 1].bar(x + width / 2, reference_values, width, label="Reference")
    axes[1, 1].set_xticks(x)
    axes[1, 1].set_xticklabels(labels, rotation=20, ha="right")
    axes[1, 1].set_title("Standardized windows and spatial air")
    axes[1, 1].grid(True, axis="y", alpha=0.3)
    axes[1, 1].legend()

    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def _run_isolated_analysis(audio_path: str, pickle_path: str) -> None:
    audio = read_audio(audio_path)
    result = analyze(audio)
    with open(pickle_path, "wb") as handle:
        pickle.dump(result, handle, protocol=pickle.HIGHEST_PROTOCOL)


def _analyze_in_worker(audio_path: str, label: str) -> dict[str, Any]:
    # MoSQITo's roughness implementation can slow dramatically when two long
    # music analyses run sequentially in the same interpreter. Running each
    # file in a fresh process makes runtime stable and prevents state leakage.
    with tempfile.NamedTemporaryFile(suffix=".pkl", delete=False) as temp:
        pickle_path = temp.name
    try:
        command = [
            sys.executable,
            os.path.abspath(__file__),
            "--analyze-one",
            audio_path,
            "--pickle-output",
            pickle_path,
        ]
        print(f"Analyzing {label}...", flush=True)
        completed = subprocess.run(command, check=False)
        if completed.returncode != 0:
            raise RuntimeError(f"{label} worker failed with exit code {completed.returncode}")
        with open(pickle_path, "rb") as handle:
            return pickle.load(handle)
    finally:
        try:
            os.remove(pickle_path)
        except FileNotFoundError:
            pass



def _analyze_pair_in_workers(target_path: str, reference_path: str) -> tuple[dict[str, Any], dict[str, Any]]:
    # Run both independent analyses concurrently. In some scientific Python builds,
    # MoSQITo roughness calls can become pathologically slow when two worker
    # processes are launched sequentially from the same parent shell. Concurrent
    # isolated workers avoid that issue and also shorten total runtime.
    temp_paths: list[str] = []
    processes: list[tuple[str, subprocess.Popen[Any], str]] = []
    env = os.environ.copy()
    env.setdefault("OMP_NUM_THREADS", "1")
    env.setdefault("OPENBLAS_NUM_THREADS", "1")
    env.setdefault("MKL_NUM_THREADS", "1")
    try:
        for label, audio_path in (("target", target_path), ("reference", reference_path)):
            with tempfile.NamedTemporaryFile(suffix=".pkl", delete=False) as temp:
                pickle_path = temp.name
            temp_paths.append(pickle_path)
            command = [
                sys.executable,
                os.path.abspath(__file__),
                "--analyze-one",
                audio_path,
                "--pickle-output",
                pickle_path,
            ]
            print(f"Analyzing {label}...", flush=True)
            process = subprocess.Popen(command, env=env)
            processes.append((label, process, pickle_path))

        results: dict[str, dict[str, Any]] = {}
        for label, process, pickle_path in processes:
            return_code = process.wait()
            if return_code != 0:
                raise RuntimeError(f"{label} worker failed with exit code {return_code}")
            with open(pickle_path, "rb") as handle:
                results[label] = pickle.load(handle)
        return results["target"], results["reference"]
    finally:
        for _, process, _ in processes:
            if process.poll() is None:
                process.terminate()
        for pickle_path in temp_paths:
            try:
                os.remove(pickle_path)
            except FileNotFoundError:
                pass

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("target", nargs="?")
    parser.add_argument("reference", nargs="?")
    parser.add_argument("--output-prefix", default="/mnt/data/psychoacoustic_music")
    parser.add_argument("--analyze-one", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--pickle-output", default=None, help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.analyze_one is not None:
        if not args.pickle_output:
            parser.error("--pickle-output is required with --analyze-one")
        _run_isolated_analysis(args.analyze_one, args.pickle_output)
        return

    if not args.target or not args.reference:
        parser.error("target and reference are required")

    target, reference = _analyze_pair_in_workers(args.target, args.reference)
    print("Both worker analyses loaded.", flush=True)

    report = {
        "method": {
            "description": "Relative psychoacoustic and auditory-texture A/B analysis",
            "standards_note": (
                "MoSQITo loudness and sharpness use 48 kHz windows. Roughness windows are "
                "downsampled identically to 24 kHz for practical runtime. Master files are "
                "globally scaled to an 80 dB SPL-equivalent RMS level; results are comparative."
            ),
        },
        "target": strip_private(target),
        "reference": strip_private(reference),
        "target_minus_reference": difference(strip_private(target), strip_private(reference)),
    }

    print("Assembling outputs...", flush=True)
    json_path = args.output_prefix + "_report.json"
    csv_path = args.output_prefix + "_summary.csv"
    png_path = args.output_prefix + "_charts.png"
    with open(json_path, "w") as handle:
        json.dump(report, handle, indent=2)
    write_summary_csv(report, csv_path)
    print("Writing chart...", flush=True)
    make_chart(target, reference, png_path)
    print("Finished outputs.", flush=True)

    print(json.dumps({"json": json_path, "csv": csv_path, "chart": png_path}, indent=2))


if __name__ == "__main__":
    main()
