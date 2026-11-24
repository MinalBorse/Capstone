# Running the AI on this computer (a local model)

**Why:** with a local model every prompt, every tool result and every answer stays on this computer. Nothing goes to OpenRouter or a model provider, and there is no cost per answer. For real company data this is the strongest answer to "where does my data go?".

**Status: built, never run with a real local model.** The switch, the address handling and the "where does the data go" panel are tested with automated tests. No local model server was ever started in this project, so how well a small local model uses the tools is **not known**. You measure that with the same evaluation as for the cloud models (see step 4).

## 1. Install and start a local server (one of the two)

- **LM Studio:** download a model that supports tool calling (for example a Qwen 2.5 or Llama 3.1 instruct model), open the Developer tab and start the server. It listens on `http://localhost:1234/v1`.
- **Ollama:** install Ollama, run `ollama pull qwen2.5:7b-instruct`, then keep it running. It listens on `http://localhost:11434/v1`.

A model without tool calling cannot use the radar's tools. Your computer's memory limits the model size; a small model will be slower and usually worse at tools.

## 2. Tell the app (in `.env`)

```
LLM_PROVIDER=local
LOCAL_BASE_URL=http://localhost:1234/v1      # Ollama: http://localhost:11434/v1
LOCAL_MODEL=qwen2.5-7b-instruct              # the name your server shows
LANGSMITH_TRACING=false                      # IMPORTANT, see below
```

No API key is needed. The admin's cloud model choice and the cloud-only reasoning-effort setting are ignored in local mode.

## 3. Check where the data goes

Open **Admin** and its **Data and privacy** tab (admins only). The panel "Where does the data go?" shows:

- green: *Company data stays on this computer* (the model runs here and no tracing service gets the prompts)
- amber: lists every door the data still leaves through. **LangSmith tracing sends every prompt and tool result to a cloud service**, so a local model is not enough while `LANGSMITH_TRACING=true`.

## 4. Measure it

```powershell
uv run python evaluation/run_model_shortlist.py --local --models qwen2.5-7b-instruct
uv run python evaluation/run_settings_experiment.py --local --model qwen2.5-7b-instruct
uv run python evaluation/run_agent_vs_graph.py --local --model qwen2.5-7b-instruct
```

The shortlist applies the rule that was written down first: a model is eligible only if it passes at least 95% of the basic and 80% of the hard cases, makes no forbidden tool call and crashes on no case. A local model that fails the rule is a valid result: it tells you the price of keeping data at home.

## Honest limits

- Untested with a real local model.
- Small models often call tools badly or ignore the answer format.
- Answers are slower on a normal laptop, and your tests are already slow there.
- The number check, the input guard and the access rules work the same, because they are code and not part of the model.
