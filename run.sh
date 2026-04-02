#!/bin/bash

# Git Service Tester - Run Script

# Check if virtual environment exists, if not create one
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
source venv/bin/activate

# Install dependencies
echo "Installing dependencies..."
pip install -q fastapi uvicorn httpx pydantic sqlalchemy python-multipart

# Run the app
echo ""
echo "Starting Git Service Tester..."
echo "Open http://localhost:8888 in your browser"
echo ""
python main.py
