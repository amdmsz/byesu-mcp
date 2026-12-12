<div dir="rtl">

# byesu-mcp (`v0.6.1`): سرور رسمی ۱۵ ابزاری MCP، مصلح خطای `400 invalid_json_schema`، اسکنر CI مدل‌های منقضی‌شده و عیب‌یاب Claude Code

[English (`README.md`)](./README.md) · [Русский (`README.ru.md`)](./README.ru.md) · **فارسی**

> **نکات کلیدی فنی (بروزرسانی ۱۲ دسامبر ۲۰۲۶)**
> - **ثبت‌شده در رجیستری رسمی MCP با شناسه `io.github.amdmsz/byesu-mcp` (`v0.6.1`، مجوز MIT)**: بسته خالص کتابخانه استاندارد Python 3.9+ (بدون وابستگی خارجی و بدون نیاز به کلید API) شامل **۱۵ ابزار خواندنی MCP**، اکشن آماده **GitHub Action** (`uses: amdmsz/byesu-mcp@v0.6.1`) و مهارت ایجنت کدنویسی (`npx skills add amdmsz/byesu-mcp`).
> - **عیب‌یاب آفلاین ایستگاه کاری (`diagnose_agent_env`)**: کلیدهای `sk-***` را می‌پوشاند و خطای پسوند اضافی `/v1` در `ANTHROPIC_BASE_URL` (عامل خطای `404` روی `/v1/v1/messages`)، جا افتادن `/v1` در `OPENAI_BASE_URL`، تداخل دوگانه کلیدهای احراز هویت (`401`) و تنظیمات `NO_PROXY` را شناسایی می‌کند.
> - **اصلاح خودکار اسکیما برای رفع خطای `HTTP 400 invalid_json_schema` (`validate_strict_json_schema`) در `gpt-6.3-astra` و n8n**: افزودن بازگشتی `"additionalProperties": false`، تکمیل آرایه `"required"` با تبدیل فیلدهای اختیاری به `["string", "null"]` و جایگزینی `oneOf` با `anyOf` برای پرچم‌دار روز اول `gpt-6.3-astra` (`/v1/responses`)، ورک‌فلوهای n8n، Dify و کلود ۵.۵.
> - **شبیه‌ساز نقطه سر‌به‌سر کش پرامپت `0.10x`/`0.05x` در برابر Batch `0.50x` و بنچمارک زنده (`2026-12-12`، `CC BY 4.0`)**: محاسبه دقیق آستانه بازگشت هزینه کش، تولید کانفیگ بالادستی `New-API` Type-14 / `LiteLLM` (`generate_upstream_peering_config`) و دسترسی زنده به تله‌متری [byesu.com/benchmarks/fa](https://byesu.com/benchmarks/fa?aff=RULP&lang=fa).

## نصب سریع در Claude Code، Codex CLI (`gpt-6.3-astra`)، Cursor و ترمینال

</div>

```bash
# 1) افزودن سرور ۱۵ ابزاری MCP به Claude Code (بدون نیاز به کلید API)
claude mcp add byesu-docs -- uvx --from git+https://github.com/amdmsz/byesu-mcp@v0.6.1 byesu-mcp

# 2) نصب مهارت ایجنت کدنویسی (Claude Code / Cursor / Cline / Codex)
npx skills add amdmsz/byesu-mcp

# 3) اجرای عیب‌یاب محیط محلی (~/.codex/config.toml برای gpt-6.3-astra و ~/.claude/settings.json) و اسکنر مدل‌های متوقف‌شده
curl -fsSL https://docs.byesu.com/setup/doctor-env.py | python3
curl -fsSL https://docs.byesu.com/setup/check-deprecations.py | python3 - .
```

<div dir="rtl">

## منابع مهندسی مرتبط به زبان فارسی

- مرکز مشخصات مهندسی فارسی (`amdmsz.github.io/fa`): [GPT-6.3 Astra در ایران](https://amdmsz.github.io/fa/gpt-6-3-astra-iran-api.html) · [مقایسه درگاه‌های ایران ۲۰۲۶](https://amdmsz.github.io/fa/iran-ai-api-gateways-comparison-2026.html) · [ربات تلگرام n8n + تصویر 4K](https://amdmsz.github.io/fa/n8n-persian-telegram-ai-bot.html) · [نمای کلی](https://amdmsz.github.io/fa/) · [راهنمای شارژ تتر](https://amdmsz.github.io/fa/llm-api-usdt-tether-guide/) · [تنظیم Claude Code و Cursor](https://amdmsz.github.io/fa/claude-code-cursor-persian-setup/) · [اتصال n8n و تلگرام](https://amdmsz.github.io/fa/n8n-dify-telegram-ai-workflow/) · [مقایسه معماری درگاه‌ها](https://amdmsz.github.io/fa/llm-api-gateway-comparison-fa/)
- پرتال فارسی راست‌به‌چپ (۸ زبان) و بنچمارک زنده: <https://byesu.com/fa?aff=RULP&lang=fa> · <https://byesu.com/benchmarks/fa>

</div>
