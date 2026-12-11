# byesu-mcp (`v0.6.1`): Официальный MCP-сервер (15 инструментов), конвертер Strict JSON Schema, CI-сканер устаревших моделей и диагностика Claude Code

[English (`README.md`)](./README.md) · **Русский** · [فارسی (`README.fa.md`)](./README.fa.md)

> **Ключевые факты (проверено 12 декабря 2026 г.)**
> - **Официальный ID в MCP Registry `io.github.amdmsz/byesu-mcp` (`v0.6.1`, MIT)**: пакет на чистой стандартной библиотеке Python 3.9+ (`0` внешних зависимостей, `0` API-ключей для запуска), объединяющий **15 read-only MCP-инструментов**, **Composite GitHub Action** (`uses: amdmsz/byesu-mcp@v0.6.1`) и универсальный **Agent Skill** (`npx skills add amdmsz/byesu-mcp`).
> - **Офлайн-доктор окружения IDE-агентов (`diagnose_agent_env`)**: автоматически маскирует секреты в `sk-***` и находит ошибку `ANTHROPIC_BASE_URL` с лишним суффиксом `/v1` (`404 /v1/v1/messages`), отсутствие `/v1` в `OPENAI_BASE_URL`, конфликт `401` при двойной авторизации и отсутствие `ru.byesu.com,byesu.com` в `NO_PROXY`.
> - **Автоисправление `HTTP 400 invalid_json_schema` (`validate_strict_json_schema`)**: рекурсивно добавляет `"additionalProperties": false`, дополняет массив `"required"` всеми полями объекта (переводя опциональные ключи в `["string", "null"]`) и заменяет `oneOf` на `anyOf` для n8n, Dify, OpenAI `/v1/responses` и Claude.
> - **Симулятор ROI Batch `0.50x` против кэша `0.10x` и живая телеметрия 55 моделей (`CC BY 4.0`)**: точный расчёт точки окупаемости кэша промптов (`4–5` шагов) и доступ к актуальному срезу `TTFT p50/p95` ([byesu.com/benchmarks/ru](https://byesu.com/benchmarks/ru)).

## Быстрое подключение в Claude Code, Cursor и CI

```bash
# 1) Подключение read-only MCP-сервера в Claude Code (ключ не требуется)
claude mcp add byesu-docs -- uvx --from git+https://github.com/amdmsz/byesu-mcp@v0.6.1 byesu-mcp

# 2) Установка универсального навыка для кодирующих агентов
npx skills add amdmsz/byesu-mcp

# 3) Однострочная диагностика окружения и сканер отключённых моделей декабря 2026 (gpt-5, o3, gemini-4-argon)
curl -fsSL https://docs.byesu.com/setup/doctor-env.py | python3
curl -fsSL https://docs.byesu.com/setup/check-deprecations.py | python3 - .
```

## Связанные русскоязычные руководства

- Русский инженерный хаб (`amdmsz.github.io/ru`): [Обзор](https://amdmsz.github.io/ru/) · [Альтернативы OpenRouter](https://amdmsz.github.io/ru/openrouter-alternatives-russia/) · [Настройка Claude Code и Cursor](https://amdmsz.github.io/ru/claude-code-cursor-ru-setup/) · [Оплата USDT и СБП](https://amdmsz.github.io/ru/pay-llm-api-usdt-sbp/) · [n8n, Dify и Telegram](https://amdmsz.github.io/ru/n8n-dify-telegram-llm-api/)
- Документация и прямой узел РФ: <https://docs.byesu.com/ru/> · <https://byesu.com/start?lang=ru> · <https://ru.byesu.com> · <https://byesu.com/benchmarks/ru>
