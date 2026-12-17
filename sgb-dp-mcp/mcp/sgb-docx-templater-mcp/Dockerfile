# Use a slim Python image
FROM python:3.12-slim

# Set working directory
WORKDIR /app

# Copy pyproject.toml and install dependencies using pip
# We use -e to keep it editable or just install it
COPY pyproject.toml .
COPY wheels* ./wheels/
RUN pip install --no-cache-dir --find-links=./wheels .

# Copy the source code
COPY ["src", "/app/src"]

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

# Expose the port that Cloud Run expects (default 8080)
EXPOSE 8080

# Run the FastMCP server
# We use the 'dev' command which starts an HTTP server with SSE transport
# In a production Cloud Run environment, this will listen for incoming requests
CMD ["python", "src/docx_templater_mcp/server.py", "dev", "--host", "0.0.0.0", "--port", "8080"]
