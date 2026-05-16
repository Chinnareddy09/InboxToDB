# AI-Powered Financial Document Ingestion & ETL Pipeline

An automated data engineering pipeline that monitors an email inbox for incoming financial documents (receipts and invoices), dynamically parses and decodes complex nested multipart attachments, extracts highly accurate structured text data using an LLM, and incrementally loads the sanitized data into a relational storage layer.

## 🏗️ System Architecture

The pipeline follows a classic **Extract, Transform, Load (ETL)** data pattern:

1. **Extract:** Connects to the Gmail REST API via OAuth 2.0 to fetch unread messages containing financial keywords. Triggers a deep recursive traversal engine to isolate files hidden inside nested multi-part MIME layers.
2. **Transform:** Passes raw file bytes to the Gemini API. Utilizes strict Pydantic runtime schema enforcement to structure completely raw data into rigid JSON objects, followed by programmatic float-cleansing routines.
3. **Load:** Converts data structures into Pandas DataFrames and attempts transactional insertion into an SQLite database, executing custom constraint error handling to prevent data duplication.

## 🚀 Key Technical Features & Implementation Details

* **Robust Multi-part Parsing:** Implements a recursive search algorithm to traverse deep, unpredictable email MIME structures, handling edge cases such as embedded inline images or compound PDF documents seamlessly.
* **Deterministic Structured AI Extraction:** Integrates `gemini-2.5-flash` natively bound to a **Pydantic `BaseModel` schema**. This forces the generative model to output strictly formatted JSON conforming exactly to data type expectations (`str`, `float`), eliminating unpredictable downstream parser breaks.
* **Idempotent Data Storage Strategy:** Incorporates relational database constraints (`UNIQUE` on the email message ID) handled programmatically via Python `sqlite3.IntegrityError` interceptions. If an email contains multiple records or is re-processed, the pipeline safely skips duplication without breaking the batch cycle.
* **Granular OAuth Access State Control:** Leverages secure OAuth 2.0 validation pathways (`gmail.modify`) to ensure execution adheres tightly to the Principle of Least Privilege, rotating and refreshing access tokens locally.

## 🛠️ Tech Stack & Dependencies

* **Core Language:** Python 3.x
* **AI & Validation:** Google GenAI SDK, Pydantic (BaseModel)
* **Data & Analytics:** Pandas, SQLite3
* **APIs & Protocols:** Google Workspace APIs (Gmail v1), OAuth 2.0 Auth Flow

## 📋 Local Setup & Installation

To run this pipeline locally, follow these steps:

### 1. Prerequisites
Ensure you have Python installed, then clone the repository and install the required dependencies:
```bash
pip install pandas google-genai google-auth-oauthlib google-api-python-client pydantic
