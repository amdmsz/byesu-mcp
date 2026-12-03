FROM python:3.12-alpine
WORKDIR /app
COPY byesu_mcp.py /app/byesu_mcp.py
ENTRYPOINT ["python3", "/app/byesu_mcp.py"]
