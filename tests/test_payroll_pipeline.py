import tempfile
import unittest
import zipfile
from pathlib import Path

import pandas as pd

from payroll_data import (
    clean_currency,
    load_and_prepare_payroll_data,
    load_payroll_data,
    prepare_payroll_data,
)
from scraper import PAY_COLUMNS, build_firefox_options, process_csv


class PayrollDataTests(unittest.TestCase):
    def test_clean_currency_repairs_scientific_notation_and_rejects_bad_values(self):
        parsed = clean_currency(pd.Series(["$1,234.50", "-3.45-13", None, "—"]))

        self.assertEqual(parsed.iloc[0], 1234.5)
        self.assertAlmostEqual(parsed.iloc[1], -3.45e-13)
        self.assertEqual(parsed.iloc[2], 0.0)
        self.assertEqual(parsed.iloc[3], 0.0)
        with self.assertRaisesRegex(ValueError, "Unrecognized currency"):
            clean_currency(pd.Series(["not-a-number"]))

    def test_processed_csv_takes_precedence_over_bundled_zip(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            pd.DataFrame({"source": ["processed"]}).to_csv(
                root / "Metro_Government.csv", index=False
            )
            with zipfile.ZipFile(root / "Metro_Government.csv.zip", "w") as archive:
                archive.writestr(
                    "Metro_Government.csv", "source\nbundled\n"
                )

            loaded = load_payroll_data(root)

            self.assertEqual(loaded.loc[0, "source"], "processed")

    def test_zip_reader_ignores_macos_metadata_entries(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            archive_path = root / "Metro_Government.csv.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("__MACOSX/._Metro_Government.csv", "")
                archive.writestr("Metro_Government.csv", "source\nbundled\n")

            loaded = load_payroll_data(root)

            self.assertEqual(loaded.loc[0, "source"], "bundled")

    def test_prepare_data_computes_totals_and_validates_dashboard_schema(self):
        row = {
            "Employee Name": "Jordan Lee",
            "Job Class": "Analyst",
            "Branch": "Business & Finance",
            "Description": "Finance Department",
            "Fiscal Year": "2025",
            **{column: "0" for column in PAY_COLUMNS},
        }
        row.update(
            {
                "Regular Pay": "$80,000.00",
                "Overtime Pay": "$5,000.00",
                "Supplemental Pay": "$1,000.00",
            }
        )

        prepared = prepare_payroll_data(pd.DataFrame([row]))

        self.assertEqual(prepared.loc[0, "Total Pay"], 86000.0)
        self.assertEqual(prepared.loc[0, "Extra Pay"], 1000.0)
        self.assertEqual(prepared.loc[0, "Fiscal Year"], 2025)

        with self.assertRaisesRegex(ValueError, "missing columns"):
            prepare_payroll_data(pd.DataFrame({"Fiscal Year": [2025]}))


class PayrollPipelineTests(unittest.TestCase):
    def test_firefox_options_enable_headless_downloads(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            download_dir = Path(temporary_directory)

            options = build_firefox_options(download_dir)

            self.assertIn("-headless", options.arguments)
            self.assertEqual(
                options.preferences["browser.download.dir"], str(download_dir)
            )
            self.assertTrue(
                options.preferences["browser.download.useDownloadDir"]
            )

    def test_process_csv_writes_normalized_output_to_requested_path(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source.csv"
            output = root / "Metro_Government.csv"
            row = {
                "Employee Name": "Jordan Lee",
                "Job Class": "Analyst",
                "Home Business Unit": "BFC Finance Department",
                "Fiscal Year": "2025",
                **{column: "0" for column in PAY_COLUMNS},
            }
            row["Regular Pay"] = "$80,000.00"
            row["Overtime Pay"] = "$5,000.00"
            row["Supplemental Pay"] = "$1,000.00"
            pd.DataFrame([row]).to_csv(source, index=False)

            returned_path = process_csv(source, output)
            normalized = load_and_prepare_payroll_data(root)

            self.assertEqual(returned_path, output.resolve())
            self.assertEqual(normalized.loc[0, "Branch"], "Business & Finance")
            self.assertEqual(normalized.loc[0, "Total Pay"], 86000.0)
            self.assertEqual(normalized.loc[0, "Extra Pay"], 1000.0)

    def test_process_csv_reports_missing_input_columns(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "incomplete.csv"
            pd.DataFrame({"Employee Name": ["Jordan Lee"]}).to_csv(source, index=False)

            with self.assertRaisesRegex(ValueError, "missing required columns"):
                process_csv(source, root / "output.csv")


if __name__ == "__main__":
    unittest.main()
