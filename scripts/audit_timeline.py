#!/usr/bin/env python3
"""Produce an identifier-minimised structural report for a CapCut-like timeline.

The input is read only. The report intentionally excludes project names, paths,
material names, filenames, URLs, and identifiers. It uses timeline metadata to
describe structure; it does not infer story quality, speech meaning, B-roll
status, privacy, or emotional fit. Those decisions require human playback.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional, Sequence


MICROS_PER_SECOND = 1_000_000
MUTE_EPSILON = 0.001
CUE_JOIN_GAP_US = 250_000
REPORT_SCHEMA_VERSION = "1.0"

SAFE_TRACK_TYPES = {"video", "audio", "text", "sticker", "effect"}
MUSIC_TYPES = {"music", "bgm", "extract_music"}
SOUND_EFFECT_TYPES = {"sound", "sound_effect", "sfx"}
VOICE_TYPES = {"voice", "voiceover", "record", "tts", "narration"}


class AuditError(ValueError):
    """Raised when an input document cannot be structurally audited."""


@dataclass(frozen=True)
class Segment:
    """Internal normalized segment.

    Material identifiers are retained only in memory so related audio pieces can
    be grouped. They are never included in a report.
    """

    start_us: int
    end_us: int
    material_id: Optional[str]
    volume: Optional[float]
    extra_refs: tuple[str, ...]

    @property
    def duration_us(self) -> int:
        return self.end_us - self.start_us


@dataclass(frozen=True)
class Track:
    kind: str
    order: int
    segments: tuple[Segment, ...]


def finite_number(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        parsed = float(value)
    elif isinstance(value, str):
        try:
            parsed = float(value)
        except ValueError:
            return None
    else:
        return None
    return parsed if math.isfinite(parsed) else None


def nonnegative_int(value: Any) -> Optional[int]:
    parsed = finite_number(value)
    if parsed is None or parsed < 0:
        return None
    return int(round(parsed))


def normalized_track_type(value: Any) -> str:
    candidate = str(value).strip().lower() if value is not None else ""
    return candidate if candidate in SAFE_TRACK_TYPES else "other"


def parse_segment(raw: Any) -> Optional[Segment]:
    if not isinstance(raw, Mapping):
        return None
    timerange = raw.get("target_timerange")
    if not isinstance(timerange, Mapping):
        timerange = raw.get("render_timerange")
    if not isinstance(timerange, Mapping):
        return None
    start_us = nonnegative_int(timerange.get("start"))
    duration_us = nonnegative_int(timerange.get("duration"))
    if start_us is None or duration_us is None or duration_us == 0:
        return None

    material_id = raw.get("material_id")
    if not isinstance(material_id, str) or not material_id:
        material_id = None
    volume = finite_number(raw.get("volume"))
    extra_raw = raw.get("extra_material_refs")
    extra_refs = (
        tuple(ref for ref in extra_raw if isinstance(ref, str) and ref)
        if isinstance(extra_raw, list)
        else ()
    )
    return Segment(
        start_us=start_us,
        end_us=start_us + duration_us,
        material_id=material_id,
        volume=volume,
        extra_refs=extra_refs,
    )


def normalize_tracks(raw_tracks: Any, warnings: list[str]) -> list[Track]:
    if not isinstance(raw_tracks, list):
        raise AuditError("The input must contain a tracks list.")

    tracks: list[Track] = []
    invalid_tracks = 0
    invalid_segments = 0
    for order, raw_track in enumerate(raw_tracks):
        if not isinstance(raw_track, Mapping):
            invalid_tracks += 1
            continue
        raw_segments = raw_track.get("segments")
        if raw_segments is None:
            raw_segments = []
        if not isinstance(raw_segments, list):
            invalid_tracks += 1
            continue
        parsed_segments: list[Segment] = []
        for raw_segment in raw_segments:
            segment = parse_segment(raw_segment)
            if segment is None:
                invalid_segments += 1
                continue
            parsed_segments.append(segment)
        parsed_segments.sort(key=lambda item: (item.start_us, item.end_us))
        tracks.append(
            Track(
                kind=normalized_track_type(raw_track.get("type")),
                order=order,
                segments=tuple(parsed_segments),
            )
        )

    if invalid_tracks:
        warnings.append(f"Skipped {invalid_tracks} malformed track entries.")
    if invalid_segments:
        warnings.append(f"Skipped {invalid_segments} malformed segment entries.")
    if not tracks:
        raise AuditError("No usable tracks were found.")
    return tracks


def build_material_index(raw_materials: Any) -> dict[str, Mapping[str, Any]]:
    if not isinstance(raw_materials, Mapping):
        raise AuditError("The input must contain a materials object.")
    material_index: dict[str, Mapping[str, Any]] = {}
    for items in raw_materials.values():
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, Mapping):
                continue
            material_id = item.get("id")
            if isinstance(material_id, str) and material_id and material_id not in material_index:
                material_index[material_id] = item
    return material_index


def interval_union_duration(intervals: Iterable[tuple[int, int]]) -> int:
    ordered = sorted((start, end) for start, end in intervals if end > start)
    if not ordered:
        return 0
    total = 0
    current_start, current_end = ordered[0]
    for start, end in ordered[1:]:
        if start > current_end:
            total += current_end - current_start
            current_start, current_end = start, end
        else:
            current_end = max(current_end, end)
    return total + current_end - current_start


def choose_main_video_track(tracks: Sequence[Track], warnings: list[str]) -> Optional[Track]:
    candidates = [track for track in tracks if track.kind == "video" and track.segments]
    if not candidates:
        warnings.append("No populated video track was available for main-video analysis.")
        return None

    ranked = sorted(
        candidates,
        key=lambda track: (
            interval_union_duration((segment.start_us, segment.end_us) for segment in track.segments),
            len(track.segments),
            -track.order,
        ),
        reverse=True,
    )
    if len(ranked) > 1:
        first_coverage = interval_union_duration(
            (segment.start_us, segment.end_us) for segment in ranked[0].segments
        )
        second_coverage = interval_union_duration(
            (segment.start_us, segment.end_us) for segment in ranked[1].segments
        )
        if first_coverage == second_coverage:
            warnings.append(
                "Main video track selection was ambiguous; the earliest highest-coverage track was used."
            )
    return ranked[0]


def interval_event(start_us: int, end_us: int, **details: Any) -> dict[str, Any]:
    event: dict[str, Any] = {
        "start_us": start_us,
        "end_us": end_us,
        "duration_us": max(0, end_us - start_us),
    }
    event.update(details)
    return event


def main_video_continuity(
    segments: Sequence[Segment], timeline_duration_us: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    gaps: list[dict[str, Any]] = []
    overlaps: list[dict[str, Any]] = []
    cursor = 0

    for segment in sorted(segments, key=lambda item: (item.start_us, item.end_us)):
        if segment.start_us > cursor:
            position = "head" if cursor == 0 else "interior"
            gaps.append(interval_event(cursor, segment.start_us, position=position))
        elif segment.start_us < cursor:
            overlap_end = min(cursor, segment.end_us)
            if overlap_end > segment.start_us:
                overlaps.append(interval_event(segment.start_us, overlap_end))
        cursor = max(cursor, segment.end_us)

    if cursor < timeline_duration_us:
        gaps.append(interval_event(cursor, timeline_duration_us, position="tail"))
    return gaps, overlaps


def source_audio_state(
    segment: Segment, material_index: Mapping[str, Mapping[str, Any]]
) -> str:
    if segment.material_id is None:
        return "unknown"
    material = material_index.get(segment.material_id)
    if material is None or material.get("has_audio") is not True:
        return "unknown"
    if segment.volume is None:
        return "unknown"
    return "muted" if segment.volume <= MUTE_EPSILON else "live"


def source_audio_proxy_runs(
    segments: Sequence[Segment], material_index: Mapping[str, Mapping[str, Any]]
) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    for segment in sorted(segments, key=lambda item: (item.start_us, item.end_us)):
        state = source_audio_state(segment, material_index)
        if (
            runs
            and runs[-1]["state"] == state
            and segment.start_us <= runs[-1]["end_us"]
        ):
            runs[-1]["end_us"] = max(runs[-1]["end_us"], segment.end_us)
            runs[-1]["duration_us"] = runs[-1]["end_us"] - runs[-1]["start_us"]
            runs[-1]["clip_count"] += 1
        else:
            runs.append(
                interval_event(
                    segment.start_us,
                    segment.end_us,
                    state=state,
                    clip_count=1,
                )
            )
    return runs


def cue_kind(material: Optional[Mapping[str, Any]]) -> str:
    if material is None:
        return "unknown"
    raw_type = str(material.get("type") or "").strip().lower()
    if raw_type in MUSIC_TYPES:
        return "music"
    if raw_type in SOUND_EFFECT_TYPES:
        return "sound_effect"
    if raw_type in VOICE_TYPES:
        return "voice"
    return "unknown"


def build_audio_cue_groups(
    tracks: Sequence[Track], material_index: Mapping[str, Mapping[str, Any]]
) -> list[dict[str, Any]]:
    pieces_by_source: dict[tuple[str, str], list[Segment]] = {}
    anonymous_counter = 0
    for track in tracks:
        if track.kind != "audio":
            continue
        for segment in track.segments:
            material = material_index.get(segment.material_id) if segment.material_id else None
            kind = cue_kind(material)
            if segment.material_id is None:
                anonymous_counter += 1
                internal_source = f"anonymous-{anonymous_counter}"
            else:
                internal_source = segment.material_id
            pieces_by_source.setdefault((internal_source, kind), []).append(segment)

    groups: list[dict[str, Any]] = []
    for (_, kind), pieces in pieces_by_source.items():
        ordered = sorted(pieces, key=lambda item: (item.start_us, item.end_us))
        current: Optional[dict[str, Any]] = None
        for piece in ordered:
            if current and piece.start_us <= current["end_us"] + CUE_JOIN_GAP_US:
                current["end_us"] = max(current["end_us"], piece.end_us)
                current["duration_us"] = current["end_us"] - current["start_us"]
                current["piece_count"] += 1
            else:
                current = interval_event(
                    piece.start_us,
                    piece.end_us,
                    kind=kind,
                    piece_count=1,
                )
                groups.append(current)
    groups.sort(key=lambda item: (item["start_us"], item["end_us"], item["kind"]))
    return groups


def unresolved_reference_summary(
    tracks: Sequence[Track], material_index: Mapping[str, Mapping[str, Any]]
) -> dict[str, int]:
    primary = 0
    extra = 0
    for track in tracks:
        for segment in track.segments:
            if track.kind in {"video", "audio"} and (
                segment.material_id is None or segment.material_id not in material_index
            ):
                primary += 1
            extra += sum(ref not in material_index for ref in segment.extra_refs)
    return {
        "primary_material_references": primary,
        "extra_material_references": extra,
        "total": primary + extra,
    }


def audit_document(document: Mapping[str, Any]) -> dict[str, Any]:
    """Return a structural report without carrying identifiers into the result."""

    if not isinstance(document, Mapping):
        raise AuditError("The input JSON must be an object.")

    warnings: list[str] = []
    tracks = normalize_tracks(document.get("tracks"), warnings)
    material_index = build_material_index(document.get("materials"))

    computed_end_us = max(
        (segment.end_us for track in tracks for segment in track.segments), default=0
    )
    declared_duration_us = nonnegative_int(document.get("duration"))
    if declared_duration_us is None:
        timeline_duration_us = computed_end_us
        warnings.append("Timeline duration was missing or invalid; the latest segment end was used.")
    elif declared_duration_us < computed_end_us:
        timeline_duration_us = computed_end_us
        warnings.append(
            "Declared timeline duration ended before a segment; the latest segment end was used."
        )
    else:
        timeline_duration_us = declared_duration_us

    main_track = choose_main_video_track(tracks, warnings)
    if main_track is None:
        gaps: list[dict[str, Any]] = []
        overlaps: list[dict[str, Any]] = []
        proxy_runs: list[dict[str, Any]] = []
        main_segment_count = 0
    else:
        gaps, overlaps = main_video_continuity(main_track.segments, timeline_duration_us)
        proxy_runs = source_audio_proxy_runs(main_track.segments, material_index)
        main_segment_count = len(main_track.segments)

    unresolved = unresolved_reference_summary(tracks, material_index)
    if unresolved["primary_material_references"]:
        count = unresolved["primary_material_references"]
        noun = "reference" if count == 1 else "references"
        warnings.append(
            f"{count} segment material {noun} {'was' if count == 1 else 'were'} unresolved."
        )
    if unresolved["extra_material_references"]:
        count = unresolved["extra_material_references"]
        noun = "reference" if count == 1 else "references"
        warnings.append(
            f"{count} extra material {noun} {'was' if count == 1 else 'were'} unresolved."
        )

    type_counts = Counter(track.kind for track in tracks)
    populated_video_tracks = [
        track for track in tracks if track.kind == "video" and track.segments
    ]
    video_coverages = [
        interval_union_duration(
            (segment.start_us, segment.end_us) for segment in track.segments
        )
        for track in populated_video_tracks
    ]
    top_coverage_ties = (
        video_coverages.count(max(video_coverages)) if video_coverages else 0
    )
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "semantic_limitations": (
            "Structural metadata only. This report does not infer story quality, speech meaning, "
            "B-roll status, privacy, or emotional fit; those require human playback."
        ),
        "tracks": {
            "count": len(tracks),
            "types": dict(sorted(type_counts.items())),
        },
        "timeline": {
            "duration_us": timeline_duration_us,
            "duration_seconds": round(timeline_duration_us / MICROS_PER_SECOND, 6),
            "main_video": {
                "selection": {
                    "method": "greatest union coverage; earliest track wins an exact tie",
                    "candidate_count": len(populated_video_tracks),
                    "ambiguous": top_coverage_ties > 1,
                },
                "segment_count": main_segment_count,
                "gaps": gaps,
                "overlaps": overlaps,
            },
        },
        "source_audio_proxy": {
            "method": (
                "Main-video material has_audio and segment volume metadata only. "
                "Unknown includes missing evidence or no declared source audio."
            ),
            "runs": proxy_runs,
        },
        "audio_cue_groups": {
            "method": (
                "Audio pieces sharing one internal material reference are joined when separated "
                "by no more than 250 milliseconds; identifiers and names are omitted."
            ),
            "groups": build_audio_cue_groups(tracks, material_index),
        },
        "unresolved_references": unresolved,
        "warnings": sorted(set(warnings)),
    }


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Read a CapCut-like draft JSON and print an identifier-minimised structural report. "
            "The input is never modified."
        )
    )
    parser.add_argument("input", type=Path, help="path to a draft JSON file")
    parser.add_argument("--pretty", action="store_true", help="indent the JSON report")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    try:
        with args.input.open("r", encoding="utf-8") as handle:
            document = json.load(handle)
        report = audit_document(document)
    except OSError:
        print("error: input file could not be read", file=sys.stderr)
        return 2
    except json.JSONDecodeError:
        print("error: input JSON is malformed", file=sys.stderr)
        return 2
    except AuditError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    json.dump(report, sys.stdout, ensure_ascii=False, indent=2 if args.pretty else None)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
