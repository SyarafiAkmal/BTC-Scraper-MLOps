from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time
import pandas as pd
from datetime import datetime, timedelta

def scrape_coinmarketcap_historical(days_back=30):
    chrome_options = Options()
    chrome_options.add_argument('--headless')
    chrome_options.add_argument('--no-sandbox')
    chrome_options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')
    
    driver = webdriver.Chrome(options=chrome_options)
    
    try:
        url = "https://coinmarketcap.com/currencies/bitcoin/historical-data/"
        print(f"Loading {url}...")
        driver.get(url)
        time.sleep(5)  # Wait for table to load
        
        # Find table body
        table_body = driver.find_element(By.TAG_NAME, "tbody")
        rows = table_body.find_elements(By.TAG_NAME, "tr")
        
        print(f"Found {len(rows)} rows")
        
        data = []
        for row in rows[:days_back]:  # Get specified number of days
            try:
                cols = row.find_elements(By.TAG_NAME, "td")
                if len(cols) >= 7:
                    row_data = {
                        'date': cols[0].text,
                        'open': cols[1].text.replace('$', '').replace(',', ''),
                        'high': cols[2].text.replace('$', '').replace(',', ''),
                        'low': cols[3].text.replace('$', '').replace(',', ''),
                        'close': cols[4].text.replace('$', '').replace(',', ''),
                        'volume': cols[5].text.replace('$', '').replace(',', ''),
                        'market_cap': cols[6].text.replace('$', '').replace(',', '')
                    }
                    data.append(row_data)
                    print(f"✓ Scraped: {row_data['date']} - Close: ${row_data['close']}")
            except Exception as e:
                print(f"Error parsing row: {e}")
                continue
        
        df = pd.DataFrame(data)
        
        # Convert to proper types
        df['date'] = pd.to_datetime(df['date'])
        numeric_cols = ['open', 'high', 'low', 'close', 'volume', 'market_cap']
        for col in numeric_cols:
            df[col] = pd.to_numeric(df[col], errors='coerce')
        
        # Sort by date
        # df = df.sort_values('date').reset_index(drop=True)
        
        return df
        
    finally:
        driver.quit()

# Scrape last 30 days
df = scrape_coinmarketcap_historical(days_back=30)
print(f"\nScraped {len(df)} days of data")
print(df.head())
df.to_csv('bitcoin_historical_cmc.csv', index=False)