# Provider model compatibility

Reviewed: 2026-11-25.

YuBen uses models for keyword expansion and report text. It does not send temperature, sampling or tool parameters to current reasoning models. Specialized image, speech and tool-only models are outside this interface.

| Provider | Current behavior | Source |
| --- | --- | --- |
| OpenAI API | Live catalog, GPT-6.2 Sol default; Chat Completions with strict JSON output and format fallback | [GPT-6.2 migration](https://developers.openai.com/api/docs/guides/latest-model) |
| Anthropic API | Live model and capability metadata; Opus 5.5 default; Fable 5.2 in offline options | [Models](https://platform.claude.com/docs/en/models/overview) |
| Gemini API | Live catalog; Gemini 4 Hydrogen default; OpenAI-compatible streaming and JSON schema | [Compatibility](https://ai.google.dev/gemini-api/docs/openai), [models](https://ai.google.dev/gemini-api/docs/models) |
| OpenRouter | Live catalog and structured-output metadata; GPT-6.2 Sol default | [Models API](https://openrouter.ai/api/v1/models) |
| Ollama | Installed models; native chat API with model context size; explicit selections preserved | Existing native adapter |
| Claude Code | Rolling opus, sonnet, haiku and fable aliases, plus explicit IDs | [Model configuration](https://code.claude.com/docs/en/model-config) |
| Codex CLI | Account-visible catalog; explicit model passed through; reports an older CLI/catalog mismatch when the provider rejects a model | [Non-interactive mode](https://developers.openai.com/codex/noninteractive) |
| Cursor, opencode, Qwen, Copilot | Configured default or a custom model ID passed to the existing model flag | Existing CLI adapters |
| Amp | CLI-managed model selection | Existing CLI adapter |

Gemini CLI remains hidden and unimplemented; Google Gemini is supported through its API adapter. Qwen, Copilot and Amp retain their experimental status. A catalog entry does not guarantee account entitlement, credit or provider uptime. The model check validates the actual selected model before YouTube quota is used.

## Regression coverage

Tests cover warning-heavy CLI failures, older Codex catalog mismatch without blocking working models, credential/endpoint cache isolation, SDK pagination, explicit Default selection, provider switching, Ollama selections and diagnostic redaction. Frontend setup retains saved IDs missing from a temporary catalog and supports custom IDs.

Live Codex 0.172.0 / GPT-6.2 Astra smoke passed keyword expansion, structured narrative and verification in 92.9 seconds, using bundled videos and no YouTube quota. Setup also reports a successful live connection. The local backend suite, launcher tests and frontend lint/build passed. No API keys are configured for Anthropic, OpenAI, Gemini or OpenRouter here; those paths have automated adapter coverage, not live provider verification. Other uninstalled CLIs are likewise not live-verified.
