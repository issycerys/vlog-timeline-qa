from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "audit_timeline.py"
FIXTURE_PATH = REPO_ROOT / "fixtures" / "synthetic-vlog" / "synthetic_draft.json"

SPEC = importlib.util.spec_from_file_location("audit_timeline", SCRIPT_PATH)
if SPEC is None or SPEC.loader is None:  # pragma: no cover - import setup failure
    raise RuntimeError("Could not load audit_timeline module")
audit_timeline = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = audit_timeline
SPEC.loader.exec_module(audit_timeline)


class TimelineAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture_document = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    def setUp(self) -> None:
        self.report = audit_timeline.audit_document(self.fixture_document)

    def test_structural_summary_and_main_video_continuity(self) -> None:
        self.assertEqual(self.report["tracks"], {"count": 4, "types": {"audio": 2, "video": 2}})
        self.assertEqual(self.report["timeline"]["duration_us"], 12_000_000)
        self.assertEqual(self.report["timeline"]["duration_seconds"], 12.0)

        main_video = self.report["timeline"]["main_video"]
        self.assertEqual(
            main_video["selection"],
            {
                "method": "greatest union coverage; earliest track wins an exact tie",
                "candidate_count": 2,
                "ambiguous": False,
            },
        )
        self.assertEqual(main_video["segment_count"], 5)
        self.assertEqual(
            main_video["gaps"],
            [
                {
                    "start_us": 5_000_000,
                    "end_us": 6_000_000,
                    "duration_us": 1_000_000,
                    "position": "interior",
                },
                {
                    "start_us": 11_000_000,
                    "end_us": 12_000_000,
                    "duration_us": 1_000_000,
                    "position": "tail",
                },
            ],
        )
        self.assertEqual(
            main_video["overlaps"],
            [{"start_us": 7_500_000, "end_us": 8_000_000, "duration_us": 500_000}],
        )

    def test_source_audio_proxy_uses_only_declared_audio_state(self) -> None:
        runs = self.report["source_audio_proxy"]["runs"]
        self.assertEqual(
            [(run["state"], run["start_us"], run["end_us"]) for run in runs],
            [
                ("live", 0, 3_000_000),
                ("muted", 3_000_000, 5_000_000),
                ("unknown", 6_000_000, 8_000_000),
                ("live", 7_500_000, 10_000_000),
                ("unknown", 10_000_000, 11_000_000),
            ],
        )
        self.assertIn("metadata only", self.report["source_audio_proxy"]["method"])

    def test_related_audio_pieces_are_grouped_without_source_identifiers(self) -> None:
        groups = self.report["audio_cue_groups"]["groups"]
        self.assertEqual([group["kind"] for group in groups], ["music", "sound_effect", "voice", "unknown"])
        self.assertEqual(
            groups[0],
            {
                "start_us": 2_500_000,
                "end_us": 5_500_000,
                "duration_us": 3_000_000,
                "kind": "music",
                "piece_count": 2,
            },
        )
        self.assertNotIn("material_id", json.dumps(groups))
        self.assertNotIn("name", json.dumps(groups))

    def test_unresolved_references_are_counted_without_values(self) -> None:
        self.assertEqual(
            self.report["unresolved_references"],
            {
                "primary_material_references": 2,
                "extra_material_references": 1,
                "total": 3,
            },
        )
        self.assertIn("2 segment material references were unresolved.", self.report["warnings"])
        self.assertIn("1 extra material reference was unresolved.", self.report["warnings"])

    def test_report_omits_input_and_material_identifiers(self) -> None:
        serialized = json.dumps(self.report, sort_keys=True)
        for forbidden in (
            "DO_NOT_LEAK",
            "/Users/",
            ".mov",
            ".wav",
            "draft_name",
            "material_id",
            "track_id",
            "source_name",
            "filename",
            "path",
            "url",
        ):
            self.assertNotIn(forbidden, serialized)

    def test_report_states_semantic_limits_explicitly(self) -> None:
        limitation = self.report["semantic_limitations"].lower()
        for term in ("story", "speech", "b-roll", "human playback"):
            self.assertIn(term, limitation)

    def test_missing_duration_uses_latest_segment_end(self) -> None:
        document = {
            "materials": {
                "videos": [{"id": "internal", "type": "video", "has_audio": True}]
            },
            "tracks": [
                {
                    "type": "video",
                    "segments": [
                        {
                            "material_id": "internal",
                            "target_timerange": {"start": 1_000_000, "duration": 2_000_000},
                            "volume": 1.0,
                        }
                    ],
                }
            ],
        }
        report = audit_timeline.audit_document(document)
        self.assertEqual(report["timeline"]["duration_us"], 3_000_000)
        self.assertIn(
            "Timeline duration was missing or invalid; the latest segment end was used.",
            report["warnings"],
        )
        self.assertEqual(report["timeline"]["main_video"]["gaps"][0]["position"], "head")

    def test_cli_writes_only_to_stdout_and_does_not_change_input(self) -> None:
        before = FIXTURE_PATH.read_bytes()
        with tempfile.TemporaryDirectory() as temp_directory:
            result = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), str(FIXTURE_PATH), "--pretty"],
                cwd=temp_directory,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(list(Path(temp_directory).iterdir()), [])

        after = FIXTURE_PATH.read_bytes()
        self.assertEqual(before, after)
        cli_report = json.loads(result.stdout)
        self.assertEqual(cli_report, self.report)
        self.assertNotIn(str(FIXTURE_PATH), result.stdout)

    def test_rejects_documents_without_required_structural_containers(self) -> None:
        with self.assertRaises(audit_timeline.AuditError):
            audit_timeline.audit_document({"tracks": []})
        with self.assertRaises(audit_timeline.AuditError):
            audit_timeline.audit_document({"materials": {}, "tracks": "not-a-list"})

    def test_text_segment_without_material_id_is_not_an_unresolved_media_reference(self) -> None:
        document = {
            "duration": 1_000_000,
            "materials": {},
            "tracks": [
                {
                    "type": "text",
                    "segments": [
                        {"target_timerange": {"start": 0, "duration": 1_000_000}}
                    ],
                }
            ],
        }
        report = audit_timeline.audit_document(document)
        self.assertEqual(report["unresolved_references"]["total"], 0)
        self.assertEqual(report["timeline"]["main_video"]["segment_count"], 0)

    def test_cli_malformed_json_error_does_not_echo_the_input_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_directory:
            malformed = Path(temp_directory) / "DO_NOT_LEAK_PRIVATE_PROJECT.json"
            malformed.write_text("{not json", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), str(malformed)],
                cwd=temp_directory,
                check=False,
                capture_output=True,
                text=True,
            )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr.strip(), "error: input JSON is malformed")
        self.assertNotIn(str(malformed), result.stderr)


if __name__ == "__main__":
    unittest.main()
