"""
Generate PubMed RSS feed URLs for PIs defined in a JSON config.

Config file: pis_config.json
Format: list of objects with keys:
    name (str)            : PI name (for reporting)
    author_query (str)    : e.g. "Kepecs A[au]"
    filters (str, opt)    : e.g. "AND Washington University[ad]"
    items_displayed (int) : number of items in RSS (default: 100, max per UI: 100)
    enabled (bool)        : if false, PI is skipped

Requirements:
    pip install selenium
    ChromeDriver or GeckoDriver installed and on PATH
"""

import json
import os
import re
import time
import urllib.parse
from pathlib import Path

# Fix PostgreSQL SSL certificate issue if present
os.environ.pop('CURL_CA_BUNDLE', None)

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager


CONFIG_PATH = Path("pis_config.json")
OUTPUT_JSON = Path("pi_pubmed_rss.json")


# --- Selenium setup (Chrome headless by default) ---

def create_driver(headless: bool = True):
    options = Options()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--window-size=1280,1024")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option('useAutomationExtension', False)
    
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    return driver


def build_pubmed_search_url(full_query: str) -> str:
    encoded = urllib.parse.quote_plus(full_query)
    return f"https://pubmed.ncbi.nlm.nih.gov/?term={encoded}"


def get_rss_url_for_search(driver, search_url: str, items_displayed: int = 100) -> str:
    driver.get(search_url)
    wait = WebDriverWait(driver, 20)

    # 1) Click "Create RSS"
    create_rss_link = wait.until(
        EC.element_to_be_clickable((By.LINK_TEXT, "Create RSS"))
    )
    create_rss_link.click()

    # 2) Set "Number of items displayed" = items_displayed
    select_element = None
    selectors = [
        (By.CSS_SELECTOR, "select#rss-limit"),
        (By.CSS_SELECTOR, "select[name='rss_limit']"),
        (By.XPATH, "//label[contains(., 'Number of items displayed')]/following::select[1]"),
    ]
    for by, sel in selectors:
        try:
            select_element = wait.until(EC.presence_of_element_located((by, sel)))
            break
        except Exception:
            continue

    if select_element is None:
        raise RuntimeError("Could not find 'Number of items displayed' dropdown.")

    select = Select(select_element)
    value_str = str(items_displayed)
    try:
        select.select_by_value(value_str)
    except Exception:
        select.select_by_visible_text(value_str)

    # 3) Click the second "Create RSS" button
    create_rss_button = wait.until(
        EC.element_to_be_clickable(
            (By.XPATH, "//button[contains(., 'Create RSS')]")
        )
    )
    # scroll into view in case it is off-screen
    driver.execute_script("arguments[0].scrollIntoView(true);", create_rss_button)
    create_rss_button.click()

    # 4) Try multiple methods to extract the RSS URL (wait.until will handle timing)
    rss_url = None
    
    # Method 1: Try to get from input field with id="rss-link"
    try:
        rss_input = wait.until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "input#rss-link"))
        )
        rss_url = rss_input.get_attribute("value").strip()
        if rss_url:
            return rss_url
    except Exception:
        pass
    
    # Method 2: Try textContent from the input field
    try:
        rss_input = driver.find_element(By.CSS_SELECTOR, "input#rss-link")
        rss_url = driver.execute_script("return arguments[0].textContent || arguments[0].innerText || arguments[0].value;", rss_input).strip()
        if rss_url:
            return rss_url
    except Exception:
        pass
    
    # Method 3: Look for any element with href containing /rss/
    try:
        rss_link = driver.find_element(By.XPATH, "//a[contains(@href, '/rss/')]")
        rss_url = rss_link.get_attribute("href")
        if rss_url:
            return rss_url
    except Exception:
        pass
    
    # Method 4: Use JavaScript to find any text on page matching RSS pattern
    try:
        rss_url = driver.execute_script("""
            let text = document.body.innerText;
            let match = text.match(/https:\\/\\/pubmed\\.ncbi\\.nlm\\.nih\\.gov\\/rss\\/[^\\s\\n]+/);
            return match ? match[0] : null;
        """)
        if rss_url:
            return rss_url
    except Exception:
        pass
    
    # Method 5: Look for highlighted/yellow divs or spans that might contain URL
    try:
        highlighted = driver.find_elements(By.XPATH, "//*[contains(@style, 'yellow') or contains(@class, 'highlight') or contains(@class, 'rss')]")
        for elem in highlighted:
            text = elem.get_attribute("value") or elem.text
            if "pubmed" in text.lower() and "rss" in text.lower():
                return text.strip()
    except Exception:
        pass
    
    # Debug: if we still have no URL, print page HTML to understand structure
    if not rss_url:
        page_source = driver.page_source
        if "pubmed.ncbi.nlm.nih.gov/rss" in page_source:
            print("[DEBUG] RSS URL found in page source")
            # Extract from source
            import re
            match = re.search(r'https://pubmed\.ncbi\.nlm\.nih\.gov/rss/[^\s"<>]+', page_source)
            if match:
                rss_url = match.group(0)
                return rss_url
        raise RuntimeError("Could not find RSS URL on page after Create RSS button clicked.")
    
    return rss_url


def load_config(config_path: Path):
    with config_path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    # basic sanity
    if not isinstance(data, list):
        raise ValueError("Config must be a list of PI objects.")
    return data


def main():
    config = load_config(CONFIG_PATH)
    # Set headless=False to see what's happening (for debugging)
    driver = create_driver(headless=False)
    results = []

    try:
        for entry in config:
            name = entry.get("name", "").strip()
            enabled = entry.get("enabled", True)
            author_query = entry.get("author_query", "").strip()
            filters = entry.get("filters", "").strip()
            items_displayed = entry.get("items_displayed", 100)

            if not enabled:
                print(f"Skipping (disabled): {name}")
                results.append(entry)  # Keep the entry as-is
                continue
            if not name or not author_query:
                print(f"Skipping (missing name or author_query): {entry}")
                results.append(entry)  # Keep the entry as-is
                continue

            # Build full query: (author_query) + filters (if any)
            full_query = author_query
            if filters:
                full_query = f"({author_query}) {filters}"

            search_url = build_pubmed_search_url(full_query)

            print(f"Processing {name} ...")
            print(f"  Query:      {full_query}")
            print(f"  Search URL: {search_url}")

            try:
                rss_url = get_rss_url_for_search(
                    driver, search_url, items_displayed=items_displayed
                )
                print(f"  RSS URL:    {rss_url}")
            except Exception as e:
                print(f"  ERROR for {name}: {e}")
                rss_url = ""

            # Add rss_url to the entry and keep original data
            entry_with_rss = entry.copy()
            entry_with_rss["rss_url"] = rss_url
            results.append(entry_with_rss)

            # Be gentle with NCBI: brief delay between requests
            time.sleep(1)

    finally:
        driver.quit()

    # Write JSON
    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_JSON.open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    print(f"\nDone. Wrote {len(results)} entries to {OUTPUT_JSON}")


if __name__ == "__main__":
    main()