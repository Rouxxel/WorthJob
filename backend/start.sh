#!/bin/bash

# WorthJob API - Development Startup Script (Unix)
# Run from the backend/ folder: ./start.sh

set -e

echo "WorthJob API - Development Setup"
echo "================================"

# Check if Python is installed
if ! command -v python3 &> /dev/null; then
    echo "Python 3 is not installed. Please install Python 3.12+ and try again."
    exit 1
fi
echo "Python found: $(python3 --version)"

# Create the virtual environment if needed
if [ ! -d ".venv" ]; then
    echo "Creating virtual environment (.venv)..."
    python3 -m venv .venv
fi

echo "Activating virtual environment..."
source .venv/bin/activate

echo "Installing dependencies..."
pip install -q -r requirements-dev.txt

# Create .env from .env.example on first run
if [ ! -f ".env" ]; then
    echo "Creating .env from .env.example - fill in your values (see documentation/DEVELOPMENT.md)"
    cp .env.example .env
fi

mkdir -p logs

echo ""
echo "Setup complete. Choose how to run:"
echo "1. Development mode (with reload)"
echo "2. Production mode"
echo "3. Docker mode"
echo ""
read -p "Enter choice (1-3): " choice

case $choice in
    2)
        echo "Starting in production mode..."
        python main.py
        ;;
    3)
        echo "Starting with Docker..."
        docker compose up --build
        ;;
    *)
        echo "Starting in development mode with hot reload..."
        uvicorn main:app --host 127.0.0.1 --port "${SERVER_PORT:-8000}" --reload --loop asyncio:SelectorEventLoop
        ;;
esac
