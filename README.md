# Capital.com Historical Data Fetcher

This script fetches historical M1 (1-minute) data for US30 and NASDAQ from Capital.com's API.

## Setup

1. Install the required dependencies:

```bash
pip install -r requirements.txt
```

2. Create a `.env` file in the project root with your Capital.com API key:

```
CAPITAL_API_KEY=your_api_key_here
```

## Usage

Run the script:

```bash
python main.py
```

The script will:

1. Fetch M1 data for US30 and NASDAQ from 2022 to the current date
2. Save the data in CSV format with filenames:
   - US30_M1_2022-01-01_to_current.csv
   - NAS100_M1_2022-01-01_to_current.csv

## Notes

- You need a valid Capital.com API key to use this script
- The data is fetched in 1-minute intervals (M1 timeframe)
- The script will automatically use the current date as the end date
- Make sure you have sufficient API quota for the requested data range
