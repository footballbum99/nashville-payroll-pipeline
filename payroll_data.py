from pathlib import Path
import zipfile

import pandas as pd


PAY_COLUMNS = (
    "Regular Pay",
    "Overtime Pay",
    "Supplemental Pay",
    "Longevity",
    "Bonuses",
    "Payouts",
    "Other Pay",
)

REQUIRED_DASHBOARD_COLUMNS = (
    "Employee Name",
    "Job Class",
    "Branch",
    "Description",
    "Fiscal Year",
    *PAY_COLUMNS,
)


def clean_currency(values: pd.Series) -> pd.Series:
    original = values.astype("string").str.strip()
    cleaned = original.str.replace(r"[^\d.\-Ee]", "", regex=True)
    malformed_exponents = cleaned.str.match(r"^-?\d*\.\d+-\d+$", na=False)
    cleaned.loc[malformed_exponents] = cleaned.loc[malformed_exponents].str.replace(
        r"(-?\d*\.\d+)-(\d+)$", r"\1E-\2", regex=True
    )

    empty_values = original.isna() | original.str.casefold().isin(
        {"", "-", "–", "—", ".", "nan", "none", "null", "n/a"}
    )
    amounts = pd.to_numeric(cleaned.mask(empty_values), errors="coerce")
    invalid = amounts.isna() & ~empty_values
    if invalid.any():
        examples = original.loc[invalid].drop_duplicates().head(5).tolist()
        raise ValueError(f"Unrecognized currency value(s): {examples}")

    return amounts.fillna(0.0).astype(float)


def load_payroll_data(repository_dir: Path) -> pd.DataFrame:
    csv_path = repository_dir / "Metro_Government.csv"
    archive_path = repository_dir / "Metro_Government.csv.zip"

    if csv_path.is_file():
        return pd.read_csv(csv_path)
    if not archive_path.is_file():
        raise FileNotFoundError(
            f"Payroll data not found: expected {csv_path} or {archive_path}"
        )

    with zipfile.ZipFile(archive_path) as archive:
        csv_members = [
            member
            for member in archive.namelist()
            if member.lower().endswith(".csv")
            and not member.startswith("__MACOSX/")
        ]
        if not csv_members:
            raise ValueError(f"No CSV file found inside {archive_path}")
        with archive.open(csv_members[0]) as source:
            return pd.read_csv(source)


def prepare_payroll_data(data: pd.DataFrame) -> pd.DataFrame:
    missing_columns = [
        column for column in REQUIRED_DASHBOARD_COLUMNS if column not in data.columns
    ]
    if missing_columns:
        raise ValueError(f"Payroll data is missing columns: {missing_columns}")
    if data.empty:
        raise ValueError("Payroll data contains no records.")

    prepared = data.copy()
    for column in PAY_COLUMNS:
        prepared[column] = clean_currency(prepared[column])

    fiscal_years = pd.to_numeric(prepared["Fiscal Year"], errors="coerce")
    if fiscal_years.isna().any():
        raise ValueError("Payroll data contains an invalid Fiscal Year value.")
    prepared["Fiscal Year"] = fiscal_years.astype("int64")
    prepared["Total Pay"] = prepared[list(PAY_COLUMNS)].sum(axis=1)
    prepared["Extra Pay"] = (
        prepared["Total Pay"] - prepared["Regular Pay"] - prepared["Overtime Pay"]
    )
    return prepared.drop(columns=["OBJECTID"], errors="ignore")


def load_and_prepare_payroll_data(repository_dir: Path) -> pd.DataFrame:
    return prepare_payroll_data(load_payroll_data(repository_dir))
