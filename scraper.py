

import argparse
from datetime import datetime
from pathlib import Path
import time

import pandas as pd

from payroll_data import PAY_COLUMNS, clean_currency


REPOSITORY_DIR = Path(__file__).resolve().parent
DATA_DIR = REPOSITORY_DIR / "data"
OUTPUT_PATH = REPOSITORY_DIR / "Metro_Government.csv"


def get_shadow_root(driver, element):
    return driver.execute_script("return arguments[0].shadowRoot", element)


def build_firefox_options(download_dir: Path):
    from selenium import webdriver

    options = webdriver.FirefoxOptions()
    options.add_argument("-headless")
    options.set_preference("browser.download.folderList", 2)
    options.set_preference("browser.download.dir", str(download_dir))
    options.set_preference("browser.download.useDownloadDir", True)
    options.set_preference(
        "browser.helperApps.neverAsk.saveToDisk",
        "text/csv,application/csv,text/plain",
    )
    options.set_preference("browser.download.manager.showWhenStarting", False)
    return options


def run_selenium_extraction():
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.support.ui import WebDriverWait

    download_dir = DATA_DIR / "downloads" / datetime.now().strftime("%Y%m%d-%H%M%S")
    download_dir.mkdir(parents=True, exist_ok=True)

    options = build_firefox_options(download_dir)

    driver = webdriver.Firefox(options=options)
    wait = WebDriverWait(driver, 20)

    csv_clicked = False

    try:
        driver.get(
            "https://datanashvillegov-nashville.hub.arcgis.com/"
            "datasets/e413edb1a0854c5ab58102b001249e24_0/explore"
        )

        print("Polling DOM for nested Shadow roots...")

        download_btn = wait.until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, ".btn-default"))
        )
        download_btn.click()

        # Try for up to ~30 seconds
        for _ in range(60):
            try:
                hub_list = wait.until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, "arcgis-hub-download-list"))
                )

                for _ in range(30):
                    try:
                        list_shadow = hub_list.shadow_root
                        items = list_shadow.find_elements(By.CSS_SELECTOR, "arcgis-hub-download-list-item")

                        for item in items:
                            item_shadow = item.shadow_root
                            title_el = item_shadow.find_element(By.CSS_SELECTOR, ".download-option-card-title")

                            if "CSV" in title_el.text:
                                calcite_btn = item_shadow.find_element(By.CSS_SELECTOR, "calcite-button")
                                calcite_shadow = calcite_btn.shadow_root
                                native_button = calcite_shadow.find_element(By.CSS_SELECTOR, "button")

                                driver.execute_script("arguments[0].click();", native_button)
                                print("🎯 CSV download initiated successfully.")
                                csv_clicked = True
                                break

                        if csv_clicked:
                            break

                    except Exception:
                        time.sleep(0.5)

                if csv_clicked:
                    break

            except Exception:
                time.sleep(0.5)

        if not csv_clicked:
            raise RuntimeError("Failed to locate or click the CSV option within time limit.")

        # -------------------------
        # WAIT FOR DOWNLOAD
        # -------------------------
        print("Waiting for the 32MB file download to complete (Max 20 seconds)...")
        timeout = 300
        start_time = time.time()

        while time.time() - start_time < timeout:
            files = [path for path in download_dir.iterdir() if not path.name.startswith(".")]

            # Still downloading?
            if any(path.suffix == ".part" for path in files):
                time.sleep(2)
                continue

            # Completed CSV?
            csv_files = [path for path in files if path.suffix.lower() == ".csv"]
            if csv_files:
                target_file = csv_files[0]
                initial_size = target_file.stat().st_size
                time.sleep(2)

                if initial_size == target_file.stat().st_size and initial_size > 0:
                    print(
                        f"Pipeline extract complete: {target_file.name} "
                        f"({initial_size / (1024 * 1024):.2f} MB)"
                    )
                    return target_file

            time.sleep(1)

        raise TimeoutError("Download phase timed out.")

    finally:
        driver.quit()

def process_csv(
    source_path: Path | str | None = None,
    output_path: Path | str = OUTPUT_PATH,
) -> Path:
    if source_path is None:
        candidates = sorted(DATA_DIR.glob("*.csv"), key=lambda path: path.stat().st_mtime)
        if not candidates:
            raise FileNotFoundError(
                f"No source CSV found in {DATA_DIR}. Download one or pass --input."
            )
        source = candidates[-1]
    else:
        source = Path(source_path).expanduser().resolve()
        if not source.is_file():
            raise FileNotFoundError(f"Source CSV does not exist: {source}")

    df = pd.read_csv(source)

    required_columns = {
        "Employee Name",
        "Job Class",
        "Home Business Unit",
        "Fiscal Year",
        *PAY_COLUMNS,
    }
    missing_columns = sorted(required_columns - set(df.columns))
    if missing_columns:
        raise ValueError(f"{source.name} is missing required columns: {missing_columns}")

    for column in PAY_COLUMNS:
        df[column] = clean_currency(df[column])

    fiscal_years = pd.to_numeric(df["Fiscal Year"], errors="coerce")
    if fiscal_years.isna().any():
        raise ValueError(f"{source.name} contains an invalid Fiscal Year value.")
    df["Fiscal Year"] = fiscal_years.astype("int64")

    df["Branch"] = df["Home Business Unit"].astype("string").str.split().str[0].str.upper()
    df["Description"] = df["Home Business Unit"].astype("string").str.split(n=1).str[1]

    prefix_map = {
        "AGE": "Agriculture & Extension",
        "BBD": "Business & Building Development",
        "BFC": "Business & Finance",
        "ARENA": "Bridgestone Arena",
        "CIR": "Circuit Court Clerk",
        "CEC": "Community Education Admin",
        "COD": "Codes Administration",
        "CHA": "Community Health Assessment",
        "CRB": "Community Review Board",
        "ADM": "County Clerk / Administration",
        "TRU": "County Trustee",
        "CCC": "Criminal Court Clerk",
        "CJP": "Criminal Justice Planning",
        "FIN": "Department of Finance",
        "LAW": "Department of Law",
        "DA": "District Attorney General",
        "EBDA": "East Bank Development Authority",
        "ELE": "Election Commission",
        "ECC": "Emergency Communications Center (911)",
        "GSD": "General Services Department",
        "FAR": "Farmers Market",
        "FIR": "Fire Department",
        "GSR": "General Services Department",
        "GSC": "General Sessions Court",
        "HEA": "Health Department",
        "HEALTH": "Health Equity",
        "HIS": "Historical Commission",
        "HRC": "Human Relations Commission",
        "HR": "Human Resources",
        "ITS": "Information Technology Services",
        "IA": "Internal Audit / Internal Affairs",
        "JIS": "Justice Integration Services",
        "JUV": "Juvenile Court",
        "JCC": "Juvenile Court Clerk",
        "MAY": "Mayor’s Office",
        "NCAC": "Youth Development",
        "MCO": "Medical Examiner / Coroner's Office",
        "ART": "Metro Arts (Arts Commission)",
        "COU": "Metro Council",
        "MCL": "Metro Council Liaison",
        "MNPS": "Metro Nashville Public Schools",
        "MAC": "Metropolitan Action Commission",
        "MUN": "Municipal Auditorium",
        "NDOT": "Nashville Department of Transportation",
        "MTA": "Nashville Metropolitan Transit Authority (WeGo)",
        "LIB": "Nashville Public Library",
        "NWS": "National Weather Service / Water Stormwater",
        "OEM": "Office of Emergency Management",
        "OFS": "Office of Family Safety",
        "OFM": "Office of Fleet Management",
        "OHS": "Office of Homeless Services",
        "PAR": "Parks and Recreation",
        "PLA": "Planning Department",
        "POL": "Police Department (MNPD)",
        "ASR": "Property Assessor",
        "PDF": "Public Defender",
        "SHE": "Sheriff's Office",
        "SOC": "Social Services",
        "SWC": "SWC Administration",

        "SPA": "Sports Facilities",
        "STC": "State Trial Courts",
        "VCIF": "Violent Crime Intervention Fund",
        "W&S": "Water and Sewer Services"
    }

    prefixes = df["Home Business Unit"].astype("string").str.split().str[0].str.upper()
    df["Branch"] = prefixes.map(prefix_map)

    unknown_prefixes = sorted(set(prefixes.dropna()) - set(prefix_map))
    if unknown_prefixes:
        print(f"Unmapped department prefixes: {unknown_prefixes}")

    df["Total Pay"] = df[list(PAY_COLUMNS)].sum(axis=1)
    df["Extra Pay"] = df["Total Pay"] - df["Regular Pay"] - df["Overtime Pay"]
    df = df.drop(columns=["OBJECTID", "Home Business Unit"], errors="ignore")

    first_columns = ["Employee Name", "Job Class", "Branch", "Description"]
    df = df[first_columns + [column for column in df.columns if column not in first_columns]]

    df = df.sort_values(by=["Employee Name", "Fiscal Year"])

    columns_to_fill = ["Branch", "Description"]
    df[columns_to_fill] = (
        df.groupby("Employee Name", dropna=False)[columns_to_fill].ffill().bfill()
    )

    destination = Path(output_path).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_output = destination.with_suffix(".csv.tmp")
    df.to_csv(temporary_output, index=False)
    temporary_output.replace(destination)
    print(f"Processed {len(df):,} rows from {source} -> {destination}")
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description="Download and normalize Metro payroll data.")
    parser.add_argument(
        "--input",
        type=Path,
        help="Process an existing source CSV instead of downloading a fresh copy.",
    )
    arguments = parser.parse_args()

    source = arguments.input or run_selenium_extraction()
    process_csv(source)


if __name__ == "__main__":
    main()
