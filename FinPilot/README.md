# FinPilot

FinPilot is a financial market intelligence platform built using FastAPI that provides real-time stock prices, historical market data, market summaries, financial news, and market search capabilities through a unified REST API.

## Features

* Real-time stock price retrieval
* Historical market data analysis
* Market index and summary information
* Financial news aggregation
* Market movers tracking (top gainers and losers)
* Stock and market search functionality
* RESTful API architecture
* FastAPI-powered backend

## Tech Stack

* Python
* FastAPI
* Yahoo Finance (yfinance)
* Alpha Vantage API
* SerpAPI
* Uvicorn

## Project Structure

```text
FinPilot/
├── api/
│   ├── search/
│   │   ├── __init__.py
│   │   └── search.py
│   └── stock/
│       ├── __init__.py
│       ├── price.py
│       ├── history.py
│       ├── market_summary.py
│       └── vantage.py
├── main.py
├── requirements.txt
├── .env.example
└── README.md
```

## API Endpoints

### Stock Data

| Endpoint                    | Description                     |
| --------------------------- | ------------------------------- |
| `/api/stock/price`          | Retrieve real-time stock prices |
| `/api/stock/history`        | Fetch historical stock data     |
| `/api/stock/market-summary` | Get market overview and indices |

### Market Intelligence

| Endpoint                           | Description                        |
| ---------------------------------- | ---------------------------------- |
| `/api/stock/vantage/news`          | Retrieve stock-related news        |
| `/api/stock/vantage/market-movers` | View top gainers and losers        |
| `/api/search`                      | Search market information and news |

## Installation

### Clone Repository

```bash
git clone https://github.com/SeshantSyal/FinPilot.git
cd FinPilot
```

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Configure Environment Variables

Create a `.env` file:

```env
ALPHA_VANTAGE_API_KEY=your_key
SERPAPI_API_KEY=your_key
```

### Run Server

```bash
uvicorn main:app --reload
```

## API Documentation

After starting the server, visit:

```text
http://localhost:8000/docs
```

FastAPI automatically generates interactive Swagger documentation for testing endpoints.

## Future Improvements

* Technical indicators (RSI, EMA, MACD)
* Portfolio tracking
* Watchlist management
* Stock comparison tools
* Buy/Hold/Sell signal generation
* Data caching and performance optimization

## Learning Outcomes

* REST API Development
* FastAPI Framework
* Financial Data Aggregation
* Third-Party API Integration
* Backend System Design
* JSON Data Processing
* Environment-Based Configuration Management

```
```
