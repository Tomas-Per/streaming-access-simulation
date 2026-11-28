"""Canonical export schema, integrity, privacy and saved-replay regression guards."""

import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlparse

import case_adapter as adapter
from audit_saved_tables import COLUMNS, audit_tables, reconstruct_tables
from case_adapter import (
    REPO,
    ROOT,
    digest,
    load_market,
    read,
    read_json,
    verify_frozen,
    verify_integrity,
)
from market_data import load_document
from run_cases import (
    TABLE_FIELDS,
    append_tables,
    execute_job,
    paired_contrasts,
    write_csv,
    write_json,
)
from test_cases import SC, small_household
from verify_saved_results import (
    validate_provenance,
    validate_saved_envelope,
    validate_source_files,
    verify,
)


class PublicSchemaTests(unittest.TestCase):
    def test_market_schema_is_explicit_and_portable(self):
        doc = load_document()
        self.assertEqual(
            set(doc),
            {
                "schema_version",
                "dataset_id",
                "region",
                "currency",
                "scope",
                "temporal_status",
                "titles",
                "offers",
                "source_registry",
                "assumption_registry",
                "base_assumption_ids",
                "account_playback_tested",
            },
        )
        offer_fields = {
            "id",
            "provider",
            "mode",
            "price_gbp",
            "covers",
            "cycles",
            "ads",
            "contract_id",
            "price_observation_window",
            "sources",
            "assumptions",
        }
        self.assertTrue(all(set(row) == offer_fields for row in doc["offers"]))
        self.assertEqual(set(doc["source_registry"]), {f"S{i:03d}" for i in range(1, 22)})
        unknown_dates = []
        for source_id, record in doc["source_registry"].items():
            if "url" in record:
                self.assertEqual(set(record), {"url", "retrieved_at_utc", "description"})
                parsed = urlparse(record["url"])
                self.assertEqual(parsed.scheme, "https")
                self.assertTrue(parsed.netloc)
                self.assertIsNone(parsed.username)
                self.assertIsNone(parsed.password)
            else:
                self.assertEqual(set(record), {"observation_date", "description"})
                self.assertIsNone(record["observation_date"])
                unknown_dates.append(source_id)
        self.assertEqual(unknown_dates, ["S018", "S019", "S020", "S021"])
        self.assertIs(doc["account_playback_tested"], False)

    def test_input_hash_map_is_portable_and_has_only_inputs(self):
        market, _, _ = load_market()
        self.assertEqual(
            set(market.input_hashes),
            {
                "data/uk_market/market.json",
                "experiments/uk_case/inputs/protocol.json",
                "experiments/uk_case/inputs/resource_limits.json",
            },
        )
        for name, sha in market.input_hashes.items():
            self.assertFalse(Path(name).is_absolute())
            self.assertEqual(digest(REPO / name), sha)

    def test_case_metadata_has_only_the_canonical_schema(self):
        _, _, metadata = adapter.prepare(small_household(), SC["unified_5"])
        self.assertEqual(
            set(metadata),
            {
                "adapter_version",
                "dataset_id",
                "scenario",
                "scope",
                "temporal_status",
                "base_household",
                "effective_household",
                "original_household_effort_weights",
                "transformations",
                "legal_titles_before_intervention",
                "unknown_or_unclassified_titles",
                "hypothetical_source_registry",
                "assumption_registry",
                "source_registry",
                "base_offer_table",
                "model_assumptions",
                "account_playback_tested",
                "effective_offer_table",
                "ads_semantics",
            },
        )
        self.assertEqual(set(metadata["hypothetical_source_registry"]), {"DESIGN_PROTOCOL"})
        design = metadata["hypothetical_source_registry"]["DESIGN_PROTOCOL"]
        self.assertEqual(set(design), {"source_kind", "path", "sha256"})
        self.assertEqual(design["path"], "experiments/uk_case/inputs/protocol.json")
        self.assertEqual(design["sha256"], digest(REPO / design["path"]))
        self.assertIs(metadata["account_playback_tested"], False)

    def test_existing_output_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileExistsError):
                verify(Path(tmp))

    def test_job_and_provenance_schema_have_exact_coverage(self):
        jobs = read("inputs/planned_jobs.json")
        self.assertEqual(len(jobs), 216)
        self.assertTrue(all(set(j) == {"id", "configuration_id", "scenario_id"} for j in jobs))
        # A hash-format fixture tests identity/coverage, never substitutes for saved results.
        provenance = [{"job_id": job["id"], "sha256": digest(adapter.MARKET_FILE)} for job in jobs]
        self.assertEqual(set(validate_provenance(provenance, jobs)), {j["id"] for j in jobs})
        for bad in (provenance[:-1], provenance + provenance[:1], [{**provenance[0], "extra": 1}]):
            with self.assertRaises(ValueError):
                validate_provenance(bad, jobs)
        bad = deepcopy(provenance)
        bad[0]["sha256"] = "not-a-hash"
        with self.assertRaises(ValueError):
            validate_provenance(bad, jobs)


class IntegrityUnitTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.item = self.root / "inputs/item.json"
        write_json(self.item, {"fixture": True})
        self.manifest = {"schema_version": 1, "files": {"inputs/item.json": digest(self.item)}}
        self.save_manifest()

    def save_manifest(self):
        write_json(self.root / "INTEGRITY.json", self.manifest)

    def test_valid_manifest_checks_real_file_bytes(self):
        checked = verify_integrity(self.root, required=["inputs/item.json"])
        self.assertIs(checked["passed"], True)
        self.assertEqual(checked["hash_entries_checked"], 1)

    def test_missing_manifest_is_not_skipped(self):
        (self.root / "INTEGRITY.json").unlink()
        with self.assertRaises(FileNotFoundError):
            verify_integrity(self.root)

    def test_missing_mismatched_or_omitted_file_fails(self):
        write_json(self.item, {"fixture": False})
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            verify_integrity(self.root)
        self.item.unlink()
        with self.assertRaisesRegex(ValueError, "Missing package file"):
            verify_integrity(self.root)
        with self.assertRaisesRegex(ValueError, "omits required"):
            verify_integrity(self.root, ["inputs/required.json"])

    def test_unsafe_paths_are_rejected(self):
        for name in (
            "../outside.json",
            "/absolute.json",
            "inputs/../item.json",
            "./item.json",
            "inputs//item.json",
            "inputs\\item.json",
            "C:item.json",
            "INTEGRITY.json",
            ".git/config",
        ):
            with self.subTest(path=name):
                self.manifest["files"] = {name: digest(self.item)}
                self.save_manifest()
                with self.assertRaises(ValueError):
                    verify_integrity(self.root)

    def test_symlink_and_directory_targets_rejected(self):
        link = self.root / "inputs/link.json"
        link.symlink_to(self.item)
        for name in ("inputs/link.json", "inputs"):
            self.manifest["files"] = {name: digest(self.item)}
            self.save_manifest()
            with self.assertRaises(ValueError):
                verify_integrity(self.root)

    def test_invalid_schema_hash_or_empty_map_rejected(self):
        for manifest in (
            {"schema_version": True, "files": self.manifest["files"]},
            {"schema_version": 1, "files": {}},
            {"schema_version": 1, "files": {"inputs/item.json": "bad"}},
            {"schema_version": 1, "files": [], "extra": 1},
        ):
            write_json(self.root / "INTEGRITY.json", manifest)
            with self.assertRaises(ValueError):
                verify_integrity(self.root)

    def test_duplicate_manifest_keys_rejected(self):
        (self.root / "INTEGRITY.json").write_text(
            '{"schema_version":1,"schema_version":1,"files":{}}', encoding="utf-8"
        )
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            verify_integrity(self.root)


class SavedEnvelopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.configuration = {"id": "tiny", "household": small_household()}
        cls.envelopes = []
        for scenario in ("baseline", "unified_5"):
            job = {"id": "tiny__" + scenario, "configuration_id": "tiny", "scenario_id": scenario}
            cls.envelopes.append(execute_job(job, cls.configuration, SC[scenario]))

    def check_saved(self, saved):
        return validate_saved_envelope(
            saved, saved["job"], self.configuration, SC[saved["job"]["scenario_id"]]
        )

    def test_replay_uses_no_optimiser(self):
        with (
            patch("run_cases.plan", side_effect=AssertionError("Optimiser called during replay")),
            patch("engine.plan", side_effect=AssertionError("Optimiser called during replay")),
        ):
            for saved in self.envelopes:
                replay, ledger = self.check_saved(saved)
                self.assertIs(replay["passed"], True)
                self.assertIs(ledger["passed"], True)

    def test_exact_execution_settings_and_scenario_metadata_are_checked(self):
        for field, value in (
            ("money_weight", "2"),
            ("max_states", 100001),
            ("max_states", 100000.0),
            ("allow_ads", 1),
            ("prefer_unlicensed_on_tie", True),
        ):
            saved = deepcopy(self.envelopes[0])
            saved["engine_result"]["household"][field] = value
            with self.assertRaisesRegex(ValueError, "execution settings"):
                self.check_saved(saved)
        for field, value in (
            ("dataset_id", "different"),
            ("scenario", SC["price_075"]),
            ("effective_offer_table", []),
            ("source_registry", {}),
        ):
            saved = deepcopy(self.envelopes[0])
            saved["case_metadata"][field] = value
            with self.assertRaisesRegex(ValueError, "metadata"):
                self.check_saved(saved)

    def test_input_hashes_and_saved_checks_cannot_be_rebound(self):
        saved = deepcopy(self.envelopes[0])
        saved["engine_result"]["input_sha256"]["data/uk_market/market.json"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "input hash"):
            self.check_saved(saved)
        saved = deepcopy(self.envelopes[0])
        saved["trace_replay"]["checks"] += 1
        with self.assertRaisesRegex(ValueError, "trace-replay report"):
            self.check_saved(saved)
        saved = deepcopy(self.envelopes[0])
        saved["ledger_reconciliation"]["household_cash_pence"] += 1
        with self.assertRaisesRegex(ValueError, "ledger-reconciliation"):
            self.check_saved(saved)

    def test_accounting_and_source_tampering_are_rejected(self):
        saved = deepcopy(self.envelopes[1])
        saved["engine_result"]["trace"][0]["subscription_events"][0]["source_ids"] = ["S001"]
        with self.assertRaises(ValueError):
            self.check_saved(saved)
        saved = deepcopy(self.envelopes[0])
        saved["engine_result"]["trace"][0]["remaining_budget_gbp"] = "0.00"
        with self.assertRaises(ValueError):
            self.check_saved(saved)

    def make_tables(self, path):
        tables = {key: [] for key in TABLE_FIELDS}
        for saved in self.envelopes:
            write_json(path / "runs" / (saved["job"]["id"] + ".json"), saved)
            append_tables(tables, saved)
        tables["paired_contrasts"] = paired_contrasts(tables["summary"])
        for name, rows in tables.items():
            write_csv(path / (name + ".csv"), rows, TABLE_FIELDS[name])
        for name in ("summary", "paired_contrasts"):
            write_json(path / (name + ".json"), tables[name])
        return tables

    def test_independent_reconstruction_matches_runner_without_its_helpers(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            tables = self.make_tables(path)
            self.assertEqual(COLUMNS, TABLE_FIELDS)
            with (
                patch("run_cases.summarise", side_effect=AssertionError("Shared reconstruction")),
                patch(
                    "run_cases.paired_contrasts",
                    side_effect=AssertionError("Shared reconstruction"),
                ),
            ):
                self.assertEqual(reconstruct_tables(self.envelopes), tables)
                checked = audit_tables(path, [saved["job"] for saved in self.envelopes])
            self.assertEqual(
                checked["export_rows"], {key: len(rows) for key, rows in tables.items()}
            )

    def test_every_csv_column_is_checked_even_when_row_counts_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            tables = self.make_tables(path)
            jobs = [saved["job"] for saved in self.envelopes]
            for name, rows in tables.items():
                self.assertTrue(rows, name)
                for field in TABLE_FIELDS[name]:
                    with self.subTest(table=name, column=field):
                        bad = deepcopy(rows)
                        bad[0][field] = "changed"
                        write_csv(path / (name + ".csv"), bad, TABLE_FIELDS[name])
                        with self.assertRaisesRegex(ValueError, "CSV field mismatch"):
                            audit_tables(path, jobs)
                        write_csv(path / (name + ".csv"), rows, TABLE_FIELDS[name])

    def test_json_rows_and_csv_headers_are_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            tables = self.make_tables(path)
            jobs = [saved["job"] for saved in self.envelopes]
            for name in ("summary", "paired_contrasts"):
                write_json(path / (name + ".json"), tables[name][1:])
                with self.assertRaisesRegex(ValueError, "JSON field mismatch"):
                    audit_tables(path, jobs)
                write_json(path / (name + ".json"), tables[name])
            write_csv(
                path / "cycle_ledger.csv",
                tables["cycle_ledger"],
                tuple(reversed(TABLE_FIELDS["cycle_ledger"])),
            )
            with self.assertRaisesRegex(ValueError, "CSV header mismatch"):
                audit_tables(path, jobs)


class PackagedResultTests(unittest.TestCase):
    def test_root_integrity_is_required_and_complete(self):
        self.assertIs(verify_frozen()["passed"], True)
        actual_digest = adapter.digest
        with patch(
            "case_adapter.digest",
            side_effect=lambda path: (
                "0" * 64 if Path(path) == adapter.MARKET_FILE else actual_digest(path)
            ),
        ):
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                verify_frozen()

    def test_saved_trace_set_and_hashes_are_complete(self):
        jobs = read("inputs/planned_jobs.json")
        provenance = read("saved_results/provenance.json")
        hashes = validate_provenance(provenance, jobs)
        files = validate_source_files(ROOT / "saved_results", jobs)
        self.assertEqual(len(hashes), 216)
        for job in jobs:
            self.assertEqual(files["runs/" + job["id"] + ".json"], hashes[job["id"]])

    def test_tampered_saved_hash_fails_before_creating_output(self):
        target = read("inputs/planned_jobs.json")[0]["id"] + ".json"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "fresh"
            with patch(
                "verify_saved_results.digest",
                side_effect=lambda path: "0" * 64 if Path(path).name == target else digest(path),
            ):
                with self.assertRaisesRegex(ValueError, "Saved result hash mismatch"):
                    verify(out)
            self.assertFalse(out.exists())

    def test_complete_replay_uses_no_optimiser_and_exact_grid(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "fresh"
            with (
                patch(
                    "run_cases.plan", side_effect=AssertionError("Optimiser called during replay")
                ),
                patch("engine.plan", side_effect=AssertionError("Optimiser called during replay")),
            ):
                report = verify(out)
            self.assertEqual(report["verified_result_files"], 216)
            self.assertEqual(report["paired_contrasts"], 192)
            self.assertEqual(report["optimiser_calls"], 0)
            manifest = read_json(out / "execution_manifest.json")
            self.assertEqual(
                set(manifest),
                {
                    "suite",
                    "status",
                    "jobs",
                    "completed_jobs",
                    "failures",
                    "dataset_id",
                    "mode",
                    "integrity_sha256",
                    "purpose",
                },
            )
            self.assertEqual(manifest["mode"], "saved_trace_replay")
            self.assertEqual(manifest["failures"], [])
            audit = read_json(out / "complete_export_audit.json")
            self.assertIs(audit["all_completed_trace_exports_match_every_field"], True)


if __name__ == "__main__":
    unittest.main()
