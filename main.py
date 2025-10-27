import http.client
import json
from datetime import datetime, timedelta
import os
from dotenv import load_dotenv
import pandas as pd
import time
from collections import deque
import threading

# Load environment variables
load_dotenv()

API_KEY = os.getenv('CAPITAL_API_KEY')
LOGIN = os.getenv('CAPITAL_LOGIN')
PASSWORD = os.getenv('CAPITAL_PASSWORD')

class RateLimiter:
    def __init__(self, max_requests, time_window):
        self.max_requests = max_requests
        self.time_window = time_window
        self.requests = deque()
        self.lock = threading.Lock()

    def wait_if_needed(self):
        with self.lock:
            now = time.time()
            # Remove old requests
            while self.requests and now - self.requests[0] > self.time_window:
                self.requests.popleft()
            
            # If we've hit the limit, wait
            if len(self.requests) >= self.max_requests:
                sleep_time = self.requests[0] + self.time_window - now
                if sleep_time > 0:
                    time.sleep(sleep_time)
            
            # Add current request
            self.requests.append(now)

def make_api_request(url, headers, max_retries=3):
    """Make API request with retry mechanism"""
    for attempt in range(max_retries):
        try:
            conn = http.client.HTTPSConnection("api-capital.backend-capital.com")
            conn.request("GET", url, headers=headers)
            res = conn.getresponse()
            data = res.read()
            return json.loads(data.decode("utf-8"))
        except Exception as e:
            if attempt == max_retries - 1:
                print(f"Failed after {max_retries} attempts: {str(e)}")
                return None
            print(f"Attempt {attempt + 1} failed, retrying...")
            time.sleep(1)
    return None

def fetch_historical_data(symbol, start_date, end_date, headers):
    """Fetch historical data in chunks of 100 bars"""
    all_data = []
    current_end = end_date
    rate_limiter = RateLimiter(max_requests=10, time_window=1)  # 10 requests per second
    
    while current_end > start_date:
        # Calculate the start date for this chunk (100 minutes before current_end)
        chunk_start = current_end - timedelta(minutes=100)
        if chunk_start < start_date:
            chunk_start = start_date
            
        # Format dates for API request
        from_date = chunk_start.strftime("%Y-%m-%dT%H:%M:%S")
        to_date = current_end.strftime("%Y-%m-%dT%H:%M:%S")
        
        print(f"Requesting data from {from_date} to {to_date}")
        
        # Wait for rate limit
        rate_limiter.wait_if_needed()
        
        # Make API request
        url = f"/api/v1/prices/{symbol}?resolution=MINUTE&max=100&from={from_date}&to={to_date}"
        response_data = make_api_request(url, headers)
        
        if response_data and 'prices' in response_data and response_data['prices']:
            all_data.extend(response_data['prices'])
            print(f"Successfully fetched {len(response_data['prices'])} bars")
        else:
            print(f"No data available for period {from_date} to {to_date}")
            # If we get no data, try a smaller chunk
            if current_end - chunk_start > timedelta(minutes=10):
                current_end = chunk_start + timedelta(minutes=10)
                continue
        
        # Update end date for next chunk
        current_end = chunk_start
        
        # Save intermediate results every 10000 bars
        if len(all_data) >= 10000:
            print(f"Saving intermediate results... ({len(all_data)} bars so far)")
            temp_df = convert_to_mt5_format({'prices': all_data})
            temp_df.to_csv(f"US30_M1_temp_{len(all_data)}.csv", index=False)
            all_data = []  # Clear the list to free memory
    
    return {'prices': all_data}

def convert_to_mt5_format(data):
    """Convert Capital.com API response to MT5-compatible format"""
    mt5_data = []
    
    for price in data['prices']:
        # Calculate spread (difference between ask and bid)
        open_spread = price['openPrice']['ask'] - price['openPrice']['bid']
        close_spread = price['closePrice']['ask'] - price['closePrice']['bid']
        high_spread = price['highPrice']['ask'] - price['highPrice']['bid']
        low_spread = price['lowPrice']['ask'] - price['lowPrice']['bid']
        
        # Use average spread
        spread = (open_spread + close_spread + high_spread + low_spread) / 4
        
        mt5_row = {
            'DateTime': price['snapshotTimeUTC'],
            'Open': price['openPrice']['bid'],  # Using bid price for Open
            'High': price['highPrice']['bid'],  # Using bid price for High
            'Low': price['lowPrice']['bid'],    # Using bid price for Low
            'Close': price['closePrice']['bid'], # Using bid price for Close
            'Tick Volume': price['lastTradedVolume'],
            'Real Volume': 0,  # Not available in the API response
            'Spread': round(spread, 1)  # Round to 1 decimal place
        }
        mt5_data.append(mt5_row)
    
    return pd.DataFrame(mt5_data)

# Authentication
conn = http.client.HTTPSConnection("api-capital.backend-capital.com")
session_url = '/api/v1/session'
headers = {
    'X-CAP-API-KEY': API_KEY,
    'Content-Type': 'application/json'
}
payload = json.dumps({
    "encryptedPassword": False,
    "identifier": LOGIN,
    "password": PASSWORD
})

conn.request("POST", session_url, body=payload, headers=headers)
response = conn.getresponse()
data = response.read()
response_data = json.loads(data.decode("utf-8"))
security_token = response.getheader('X-SECURITY-TOKEN')
cst_token = response.getheader('CST')

print("Security Token:", security_token)
print("CST Token:", cst_token)

# Now make the historical data request
if security_token and cst_token:
    headers = {
        'X-SECURITY-TOKEN': security_token,
        'CST': cst_token,
        'Content-Type': 'application/json'
    }
    
    # Calculate date range for 3 years
    end_date = datetime.now()
    start_date = end_date - timedelta(days=150)  # 3 years
    
    print(f"\nFetching 3 years of data from {start_date} to {end_date}")
    response_data = fetch_historical_data("US30", start_date, end_date, headers)
    
    if response_data['prices']:
        # Convert to MT5 format
        mt5_df = convert_to_mt5_format(response_data)
        
        # Sort by DateTime
        mt5_df = mt5_df.sort_values('DateTime')
        
        # Save to CSV
        output_filename = "US30_M1_3Y_MT5.csv"
        mt5_df.to_csv(output_filename, index=False)
        print(f"\nData saved to {output_filename}")
        print(f"Total number of bars: {len(mt5_df)}")
        print("\nFirst few rows of the data:")
        print(mt5_df.head())
        print("\nLast few rows of the data:")
        print(mt5_df.tail())
    else:
        print("No data was fetched. Please check the date range and try again.")
