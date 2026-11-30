# 1. Start with a lightweight official Python 3.12 Linux image
FROM python:3.12-slim

# 2. Create and move into the /app folder inside the container
WORKDIR /app

# 3. Copy your package list and install all Python libraries
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 4. Copy the rest of your dashboard code into /app
COPY . .

# 5. Open port 8501 so your browser can connect to Streamlit
EXPOSE 8501


ENV STREAMLIT_SERVER_HEADLESS=true
ENV STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

# 7. The command that automatically starts your dashboard when the container boots
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
