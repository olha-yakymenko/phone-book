# Phone Book

An intelligent contact management web application that leverages Google Gemini AI to understand and execute natural language commands for managing contacts.


## Overview

Phone Book is a web application that enables users to manage contact records using natural language commands. The application integrates Google's Gemini AI to parse user input and perform corresponding database operations. When AI services are unavailable, the system automatically falls back to a regex-based parser to maintain core functionality.

This project was developed as a demonstration of LLM integration with traditional web applications, showcasing how artificial intelligence can enhance user experience through natural language interfaces.

## Features

- **Natural Language Command Processing**: Users can interact with the application using everyday language
- **Complete Contact Management**: Add, edit, delete, search, and list contacts
- **AI-Powered Parsing**: Google Gemini AI interprets user commands
- **Automatic Fallback Mode**: Regex-based parser activates when AI services are unavailable
- **Real-Time Updates**: Contact list refreshes immediately after operations
- **Responsive Web Interface**: Modern design that works across all device sizes
- **Persistent Storage**: SQLite database for reliable data storage
- **RESTful API**: Comprehensive API endpoints for all contact operations

## Technology Stack

| Component | Technology |
|-----------|------------|
| Backend Framework | Flask (Python) |
| Database | SQLite |
| AI Service | Google Gemini AI (gemini-2.0-flash) |
| Frontend | HTML5, CSS3, JavaScript |
| Styling | Custom CSS with Flexbox/Grid |
| Icons | Font Awesome |
| Fonts | Google Fonts (Inter) |

## Installation

### Prerequisites

- Python 3.8 or higher
- Google Gemini API key

### Step 1: Clone the Repository

```bash
git clone https://github.com/olha-yakymenko/phone-book.git
cd phone-book
```

### Step 2: Create Virtual Environment

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### Step 3: Install Dependencies
```bash
pip install flask google-generativeai python-dotenv
```

### Step 4: Configure Environment Variables

Create a .env file in the root directory:

```bash
GEMINI_API_KEY=your_gemini_api_key_here
```


### Step 5: Initialize Database

The database will be created automatically when the application starts. The schema includes:

contacts table with id, name, and phone columns

### Step 6: Run the Application

```bash
python app.py
```
The application will start at http://localhost:5000