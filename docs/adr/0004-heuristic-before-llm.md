# 0004. Heuristic first, LLM second, validation always

**Status:** accepted

## Context
Selectors break when a competitor changes markup. An LLM can propose a new one but can also be
confidently wrong, and costs money per call.

## Decision
1. Find the DOM node whose text parses to the last known price and build a stable CSS path.
2. Only if that fails, ask Gemini with a sanitised, size-limited DOM (scripts, styles and most
   attributes removed).
3. Validate every candidate locally on the saved HTML: it must parse and be within 40 % of the
   last price. A human approves the resulting YAML diff.

## Consequences
Most breakages are fixed without a model call, and a wrong model answer cannot reach production
without passing the same check and a human.

---

**Рішення.** Спершу детермінована евристика, потім Gemini з очищеним DOM; кожного кандидата
перевіряємо локально (парситься, ціна в межах 40 %), а diff погоджує людина.
