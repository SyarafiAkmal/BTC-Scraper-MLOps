# data-collection/scheduled_historical_fetcher.py

import requests
import json
from datetime import datetime
import redis
import os
import logging
import pandas as pd
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
import pytz

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class ScheduledHistoricalFetcher:
    """Fetch and store historical Bitcoin prices on a schedule"""
    
    def __init__(self):
        self.redis_client = redis.Redis(
            host=os.getenv('REDIS_HOST', 'localhost'),
            port=int(os.getenv('REDIS_PORT', 6379)),
            decode_responses=True
        )
        
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'application/json',
            'Origin': 'https://coinmarketcap.com',
            'Referer': 'https://coinmarketcap.com/currencies/bitcoin/'
        })
        
        # CSV file path (mounted volume)
        self.csv_path = os.getenv('CSV_PATH', '/data/btc_prices.csv')
        
        # Timezone for scheduling
        self.timezone = pytz.timezone(os.getenv('TIMEZONE', 'Asia/Jakarta'))
    
    def fetch_historical_data(self, time_range='1D'):
        """Fetch historical price data"""
        try:
            url = "https://api.coinmarketcap.com/data-api/v3/cryptocurrency/detail/chart"
            
            params = {
                'id': '1',  # Bitcoin
                'range': time_range
            }
            
            logger.info(f"Fetching {time_range} historical data...")
            response = self.session.get(url, params=params, timeout=15)
            
            if response.status_code != 200:
                logger.error(f"API error: {response.status_code}")
                return None
            
            data = response.json()
            
            if 'data' not in data or 'points' not in data['data']:
                logger.error("Invalid response structure")
                return None
            
            points = data['data']['points']
            historical_prices = []
            
            for timestamp_str, point_data in points.items():
                if point_data and 'v' in point_data:
                    price_point = {
                        'timestamp': datetime.fromtimestamp(int(timestamp_str)).isoformat(),
                        'unix_timestamp': int(timestamp_str),
                        'price': point_data['v'][0],
                        'volume_24h': point_data['v'][1] if len(point_data['v']) > 1 else 0,
                        'market_cap': point_data['v'][2] if len(point_data['v']) > 2 else 0,
                        'source': 'coinmarketcap_api',
                        'range': time_range,
                        'collected_at': datetime.now(self.timezone).isoformat()
                    }
                    historical_prices.append(price_point)
            
            # Sort by timestamp
            historical_prices.sort(key=lambda x: x['unix_timestamp'])
            
            logger.info(f"✓ Fetched {len(historical_prices)} data points")
            
            if historical_prices:
                logger.info(f"  First: {historical_prices[0]['timestamp']} - ${historical_prices[0]['price']:,.2f}")
                logger.info(f"  Last:  {historical_prices[-1]['timestamp']} - ${historical_prices[-1]['price']:,.2f}")
            
            return historical_prices
            
        except Exception as e:
            logger.error(f"Fetch error: {e}")
            return None
    
    def append_to_csv(self, data):
        """Append data to CSV file (create if doesn't exist)"""
        try:
            df_new = pd.DataFrame(data)
            
            # Select and order columns
            df_new = df_new[['timestamp', 'unix_timestamp', 'price', 'volume_24h', 'market_cap', 'source', 'range', 'collected_at']]
            
            # Check if file exists
            if os.path.exists(self.csv_path):
                # Read existing data
                df_existing = pd.read_csv(self.csv_path)
                
                # Remove duplicates based on unix_timestamp
                df_combined = pd.concat([df_existing, df_new], ignore_index=True)
                df_combined = df_combined.drop_duplicates(subset=['unix_timestamp'], keep='last')
                df_combined = df_combined.sort_values('unix_timestamp')
                df_combined = df_combined['timestamp price volume_24h market_cap collected_at'.split()]
                
                logger.info(f"Existing records: {len(df_existing)}, New records: {len(df_new)}")
                logger.info(f"After deduplication: {len(df_combined)} total records")
                
                # Save combined data
                df_combined.to_csv(self.csv_path, index=False)
                logger.info(f"✓ Appended to existing CSV: {self.csv_path}")
            else:
                # Create new file
                df_new.to_csv(self.csv_path, index=False)
                logger.info(f"✓ Created new CSV: {self.csv_path}")
            
        except Exception as e:
            logger.error(f"CSV error: {e}")
    
    def store_in_redis(self, data):
        """Store historical data in Redis"""
        try:
            for point in data:
                self.redis_client.lpush('bitcoin:price_history', json.dumps(point))
            
            self.redis_client.ltrim('bitcoin:price_history', 0, 1439)
            logger.info(f"✓ Stored {len(data)} points in Redis")
            
        except Exception as e:
            logger.error(f"Redis error: {e}")
    
    def daily_job(self):
        """Job that runs every midnight"""
        logger.info("=" * 70)
        logger.info(f"🕐 DAILY JOB STARTED - {datetime.now(self.timezone)}")
        logger.info("=" * 70)
        
        try:
            # Fetch last 24 hours data
            data_24h = self.fetch_historical_data('1D')
            
            if data_24h:
                # Append to CSV
                self.append_to_csv(data_24h)
                
                # Store in Redis
                self.store_in_redis(data_24h)
                
                logger.info("Daily job completed successfully")
            else:
                logger.warning("No data fetched")
                
        except Exception as e:
            logger.error(f"Daily job failed: {e}")
        
        logger.info("=" * 70)
    
    def run_scheduler(self):
        """Start the scheduler"""
        scheduler = BlockingScheduler(timezone=self.timezone)
        
        # Schedule job to run every day at midnight
        job = scheduler.add_job(
            self.daily_job,
            trigger=CronTrigger(hour=17, minute=0),  # 10:00 every day
            id='daily_bitcoin_fetch',
            name='Fetch Bitcoin prices at midnight',
            replace_existing=True
        )
        
        logger.info("=" * 70)
        logger.info("SCHEDULER STARTED")
        logger.info(f"Timezone: {self.timezone}")
        logger.info(f"CSV Path: {self.csv_path}")
        logger.info(f"Schedule: Daily at 00:00 (midnight)")
        
        # Get scheduled jobs info
        try:
            jobs = scheduler.get_jobs()
            logger.info(f"Total scheduled jobs: {len(jobs)}")
            for j in jobs:
                logger.info(f"   - {j.name} (ID: {j.id})")
        except Exception as e:
            logger.debug(f"Could not get job details: {e}")
        
        logger.info("=" * 70)
        
        # Run immediately on startup (optional)
        run_on_startup = os.getenv('RUN_ON_STARTUP', 'true').lower() == 'true'
        if run_on_startup:
            logger.info("Running initial job on startup...")
            self.daily_job()
        
        # Start scheduler (blocks forever)
        try:
            logger.info("Waiting for scheduled jobs...")
            scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            logger.info("⏹ Scheduler stopped")

if __name__ == "__main__":
    fetcher = ScheduledHistoricalFetcher()
    fetcher.run_scheduler()