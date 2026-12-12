# byesu-mcp (`v0.6.1`): Официальный MCP-сервер (15 инструментов), конвертер Strict JSON Schema, CI-сканер устаревших моделей и диагностика Claude Code

[English (`README.md`)](./README.md) · **Русский** · [فارسی (`README.fa.md`)](./README.fa.md)

> **Ключевые факты (проверено 12 декабря 2026 г.)**
> - **Официальный ID в MCP Registry `io.github.amdmsz/byesu-mcp` (`v0.6.1`, MIT)**: пакет на чистой стандартной библиотеке Python 3.9+ (`0` внешних зависимостей, `0` API-ключей для запуска), объединяющий **15 read-only MCP-инструментов**, **Composite GitHub Action** (`uses: amdmsz/byesu-mcp@v0.6.1`) и универсальный **Agent Skill** (`npx skills add amdmsz/byesu-mcp`).
> - **Офлайн-доктор окружения IDE-агентов (`diagnose_agent_env`)**: автоматически маскирует секреты в `sk-***` и находит ошибку `ANTHROPIC_BASE_URL` с лишним суффиксом `/v1` (`404 /v1/v1/messages`), отсутствие `/v1` в `OPENAI_BASE_URL`, конфликт `401` при двойной авторизации и отсутствие `ru.byesu.com,byesu.com` в `NO_PROXY`.
> - **Автоисправление `HTTP 400 invalid_json_schema` (`validate_strict_json_schema`) и Day-1 `gpt-6.3-astra`**: рекурсивно добавляет `"additionalProperties": false`, дополняет массив `"required"` всеми полями объекта (переводя опциональные ключи в `["string", "null"]`) и заменяет `oneOf` на `anyOf` для `gpt-6.3-astra` (`/v1/responses`), n8n, Dify и Claude 5.5.
> - **Симулятор ROI Batch `0.50x` против кэша `0.10x`/`0.05x` и живая телеметрия (`2026-12-12`, `CC BY 4.0`)**: точный расчёт точки окупаемости кэша промптов (`4–5` шагов), генератор апстрим-конфигов `New-API` Type-14 / `LiteLLM` (`generate_upstream_peering_config`) и доступ к актуальному срезу `TTFT p50/p95` ([byesu.com/benchmarks/ru](https://byesu.com/benchmarks/ru?aff=RULP&lang=ru)).

## Быстрое подключение в Claude Code, Codex CLI (`gpt-6.3-astra`), Cursor и CI

```bash
# 1) Подключение read-only MCP-сервера в Claude Code (ключ не требуется)
claude mcp add byesu-docs -- uvx --from git+https://github.com/amdmsz/byesu-mcp@v0.6.1 byesu-mcp

# 2) Установка универсального навыка для кодирующих агентов
npx skills add amdmsz/byesu-mcp

# 3) Однострочная диагностика окружения (~/.codex/config.toml на gpt-6.3-astra + ~/.claude/settings.json) и сканер отключённых моделей
curl -fsSL https://docs.byesu.com/setup/doctor-env.py | python3
curl -fsSL https://docs.byesu.com/setup/check-deprecations.py | python3 - .
```

## Связанные русскоязычные руководства

- Русский инженерный хаб (`amdmsz.github.io/ru`): [GPT-6.3 Astra в РФ](https://amdmsz.github.io/ru/gpt-6-3-astra-russia-api.html) · [Сравнение шлюзов РФ 2026](https://amdmsz.github.io/ru/ai-api-gateways-russia-comparison-2026.html) · [B2B Апстрим Telegram-ботов](https://amdmsz.github.io/ru/telegram-bot-b2b-llm-upstream.html) · [Обзор](https://amdmsz.github.io/ru/) · [Альтернативы OpenRouter](https://amdmsz.github.io/ru/openrouter-alternatives-russia/) · [Настройка Claude Code и Cursor](https://amdmsz.github.io/ru/claude-code-cursor-ru-setup/) · [Оплата USDT и СБП](https://amdmsz.github.io/ru/pay-llm-api-usdt-sbp/) · [n8n, Dify и Telegram](https://amdmsz.github.io/ru/n8n-dify-telegram-llm-api/)
- Консоль RU (8 языков), документация и прямой узел РФ: <https://byesu.com/ru?aff=RULP&lang=ru> · <https://docs.byesu.com/ru/> · <https://ru.byesu.com> · <https://byesu.com/benchmarks/ru>
