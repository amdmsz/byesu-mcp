FROM python:3.12-alpine
LABEL io.modelcontextprotocol.server.name="io.github.amdmsz/byesu-mcp"
LABEL org.opencontainers.image.source="https://github.com/amdmsz/byesu-mcp"
LABEL org.opencontainers.image.version="0.6.1"
LABEL org.opencontainers.image.description="15-tool read-only MCP server & CI auditor for LLM API benchmarks, Batch vs Cache ROI, agent env doctor, 34 error guides, and 46 client setups."
WORKDIR /app
COPY byesu_mcp.py /app/byesu_mcp.py
ENTRYPOINT ["python3", "/app/byesu_mcp.py"]
