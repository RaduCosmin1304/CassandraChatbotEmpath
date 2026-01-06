Empathy Chatbot — CLI (memory + local Ollama CLI)
1. What this application is

A small CLI empathy chatbot that:

Detects emotional associations and targets in user text (local rule-based analyzer).

Optionally calls a local Ollama CLI to extract associations or to produce replies.

Persists a simple topic → sentiment memory in emotion_memory.json next to the script.

Is designed to avoid suggesting topics the user has previously marked as negative and to reinforce positive topics.

Is friendly for low-resource environments: when Ollama CLI is not available it falls back to purely local logic and simple replies.

This script is the terminal/CLI variant (not a GUI). It is separate from your GUI multi-chat versions (not monolithic).

2. Platform / testing

Target OS: Windows 10

This application is written for and intended to be used on Windows 10.
(Do not state support for other OS unless you test them.)

3. Minimum Python

Python 3.9+

The script uses only Python standard library modules (typing, pathlib, json, re, subprocess, etc.), so no pip packages are required for the script itself.

4. Required external software

Ollama CLI (optional but recommended for better results).

The script uses subprocess to call ollama run <model> when use_llm is enabled.

If ollama is not present in PATH, the script will run in local fallback mode.

A local Ollama model (example model name used in code: llama3). If you want LLM processing, ensure a model is available locally.

5. Files created / used

emotion_memory.json — stored in the same directory as the script. Created automatically if missing. Stores a mapping of topic -> "positive" / "negative".

6. CLI commands & interactive usage

Run the script and interact in the terminal. Supported special commands:

/quit or /exit — exit the program (memory saved if persist is on).

/show — print current memory.

/reset — clear memory (interactive confirmation).

/forget <topic> — remove <topic> from memory.

/persist on|off — enable/disable auto-saving memory to disk.

/confirm on|off — if enabled, confirm before saving newly detected memory items.

While typing normal messages, the bot will:

Extract associations (via LLM if available, otherwise local analyzer).

Update emotion_memory.json (respecting persist and confirm settings).

Generate a reply (via LLM if available, otherwise the script’s fallback reply generator).

Print the reply.

7. How memory updating works (brief)

The script attempts to extract feelings/targets either via the Ollama CLI extraction prompt or via a local rule-based multi-clause analyzer.

When associations include explicit positive/negative feelings, these are mapped and saved to emotion_memory.json as "positive" or "negative".

Saved negative topics are avoided in future suggestions; positive topics are reinforced.

8. Example CMD commands (copy & paste)

(Recommended) create + activate a virtual environment

python -m venv venv
venv\Scripts\activate


Start Ollama server (if you use Ollama) and pull a model — example

# Start Ollama service (depends on your Ollama installation)
ollama serve

# Pull a model (example)
ollama pull llama3.2


Run the script

python your_script_filename.py


Notes:

The script calls ollama run <model> and expects ollama on PATH. If you use a different model name change the default in the code (call_ollama_cli(..., model="llama3")) or call with your preferred model name.

No pip install commands are required for this script itself because it only uses the Python standard library.

9. Privacy & behavior notes

Memory (emotion_memory.json) is stored locally next to the script.

LLM calls are performed by invoking the local Ollama CLI; this script does not call external web APIs itself. If you use an external TTS/transcription or different LLM setup, check their privacy implications separately.

When Ollama CLI is missing or the model is unavailable, the script falls back to local detection and reply generation.

10. Troubleshooting

If you see [llm] Ollama CLI not found — running in local fallback mode., ensure ollama is installed and available in your PATH.

If memory file becomes corrupted (invalid JSON), the script moves it to emotion_memory.json.json.corrupt and creates a fresh emotion_memory.json.

If you want LLM-based extraction but get no output, check the model name used in call_ollama_cli and your Ollama model list.

11. Quick developer notes (what the code actually does)

load_memory() / save_memory_atomic() — safe local JSON memory handling.

detect_emotion_multi_local() — local clause-splitting emotion detector returning per-target info and overall emotion.

extract_associations_llm() — attempts to run a small prompt through ollama run <model> and parse a JSON response.

generate_reply() — uses Ollama for full reply if available, otherwise uses fallback_reply_multi() that crafts a safe multi-target reply with suggestions and facts for some topics.

CLI control flags: persist (auto-save), confirm_save (ask before saving detected memory), use_llm (automatic detection based on whether ollama CLI is available at startup).
