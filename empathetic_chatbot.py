
from __future__ import annotations
import json, re, subprocess, sys
from pathlib import Path
from typing import List, Dict, Any, Tuple, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
MEM_FILE = SCRIPT_DIR / "emotion_memory.json"

def load_memory() -> Dict[str, str]:
    try:
        MEM_FILE.parent.mkdir(parents=True, exist_ok=True)
        if not MEM_FILE.exists() or MEM_FILE.stat().st_size == 0:
            MEM_FILE.write_text("{}")
            print(f"[memory] created new memory file: {MEM_FILE}")
            return {}
        raw = MEM_FILE.read_text()
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("Memory file not a dict.")
        print(f"[memory] loaded {len(data)} entries from: {MEM_FILE}")
        return data
    except json.JSONDecodeError:
        corrupt = MEM_FILE.with_suffix(".json.corrupt")
        try:
            MEM_FILE.replace(corrupt)
            print(f"[memory] corrupted memory moved to: {corrupt}")
        except Exception:
            print(f"[memory] failed to backup corrupted file: {MEM_FILE}")
        MEM_FILE.write_text("{}")
        return {}
    except Exception as e:
        print(f"[memory] error loading memory: {e}")
        try:
            MEM_FILE.write_text("{}")
        except Exception:
            pass
        return {}

def save_memory_atomic(data: Dict[str, str]) -> None:
    try:
        tmp = MEM_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False))
        tmp.replace(MEM_FILE)
        print(f"[memory] saved {len(data)} entries to: {MEM_FILE}")
    except Exception as e:
        print(f"[memory] failed to save memory: {e}")

def call_ollama_cli(prompt: str, model: str = "llama3") -> Optional[str]:
    try:
        proc = subprocess.run(["ollama", "run", model], input=prompt.encode("utf-8"),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        out = proc.stdout.decode("utf-8", errors="ignore").strip()
        if out:
            return out
        err = proc.stderr.decode("utf-8", errors="ignore").strip()
        if err:
            return None
        return None
    except FileNotFoundError:
        return None
    except Exception:
        return None

_EMO_LEX = {
    "angry": ["angry","furious","irritat","mad","annoy","pissed","rage","frustrat","hate","loathe","despise","can't stand","cant stand"],
    "sad": ["sad","depress","unhappy","down","sorrow","miserable","tear","cry","lonely","hopeless","grief","heartbroken"],
    "worried": ["worried","anxious","anxiety","concern","nervous","scared","fear","panic","uneasy","afraid","stressed","worry"],
    "happy": ["happy","glad","joy","joyful","excited","great","awesome","yay","delighted","pleased","love","adore","enjoy"]
}
_EMO_VERB_TO_EMO = {
    "love": "happy", "like": "happy", "enjoy": "happy", "adore": "happy",
    "hate": "angry", "dislike": "angry", "loathe": "angry", "cant stand": "angry", "can't stand": "angry",
    "worry": "worried", "worried": "worried", "fear": "worried", "scared": "worried",
    "sad": "sad", "cry": "sad", "depressed": "sad"
}
_CLAUSE_SPLIT_RE = re.compile(r'\s*(?:\bbut\b|\bhowever\b|\balthough\b|\bwhile\b|\byet\b|[.;\n])\s*', flags=re.IGNORECASE)

POLITE_WORDS = {"please","thanks","thank","thankyou","cheers","pls"}
PRONOUNS = {"they","them","it","he","she","his","her","those","these","itself","theirs","their"}

def split_clauses(text: str) -> List[str]:
    return [p.strip() for p in _CLAUSE_SPLIT_RE.split(text) if p and p.strip()]

def _words(text: str) -> List[str]:
    return re.findall(r"[A-Za-z0-9']+", text)

def extract_targets_after_verb(clause: str, verb_match_span: Tuple[int,int]) -> List[str]:
    after = clause[verb_match_span[1]:].strip()
    after = re.split(r'[.,;]|(?:\bbut\b)|(?:\band\b)|(?:\bwhile\b)', after, flags=re.IGNORECASE)[0].strip()
    if not after:
        return []
    toks = _words(after)
    if not toks:
        return []
    maxlen = min(4, len(toks))
    cand = " ".join(toks[:maxlen]).strip()
    if cand.lower() in POLITE_WORDS:
        return []
    return [cand.lower()]

def extract_targets_from_clause(clause: str) -> List[str]:
    clause_l = clause.lower()
    m = re.search(r'\btell me about\s+([A-Za-z0-9\-\s]{1,120})', clause_l)
    if m:
        t = m.group(1).strip().split('.')[0].strip()
        if t and t.lower() not in POLITE_WORDS:
            return [t.lower()]
    m2 = re.search(r'\babout\s+([A-Za-z0-9\-\s]{1,120})', clause_l)
    if m2:
        t = m2.group(1).strip().split('.')[0].strip()
        if t and t.lower() not in POLITE_WORDS:
            return [t.lower()]
    for verb in sorted(_EMO_VERB_TO_EMO.keys(), key=lambda x: -len(x)):
        vm = re.search(r'\b' + re.escape(verb) + r'\b', clause_l)
        if vm:
            targs = extract_targets_after_verb(clause, vm.span())
            if targs:
                return targs
    m3 = re.search(r'([A-Za-z][A-Za-z0-9\s\-]{0,80}?)\s+(?:are|is|seem|seems)\b', clause)
    if m3:
        cand = m3.group(1).strip()
        toks = _words(cand)
        if toks:
            candidate = " ".join(toks[-3:]).lower()
            if candidate not in POLITE_WORDS:
                return [candidate]
    toks = _words(clause)
    for w in toks[:12]:
        lw = w.lower()
        if len(lw) > 2 and lw not in {"i","im","i'm","you","we","they","the","a","an","it"} and lw not in POLITE_WORDS:
            return [lw]
    return []

def analyze_clause(clause: str) -> Dict[str, Any]:
    txt = clause.lower()
    scores = {k:0.0 for k in ("angry","sad","worried","happy")}
    for emo, lex in _EMO_LEX.items():
        for w in lex:
            if w in txt:
                scores[emo] += 1.0
    for verb, emo in _EMO_VERB_TO_EMO.items():
        if verb in txt:
            scores[emo] += 1.2
    cap_words = re.findall(r"[A-Z]{2,}", clause)
    scores["angry"] += min(len(cap_words)*0.5, 1.5)
    excl = clause.count("!")
    scores["angry"] += min(excl*0.3, 1.0)
    max_score = max(scores.values())
    if max_score <= 0.0:
        top = "neutral"; confidence = 0.0
    else:
        top = max(scores, key=lambda k: scores[k])
        ssorted = sorted(scores.values(), reverse=True)
        second = ssorted[1] if len(ssorted) > 1 else 0.0
        rel = (max_score - second) / (max_score + 1e-9)
        confidence = min(1.0, 0.35 + 0.65 * ((max_score)/(max_score+1.0)) * max(0.2, rel))
    targets = extract_targets_from_clause(clause)
    return {"clause": clause.strip(), "emotion": top, "confidence": round(confidence,2),
            "targets": targets, "scores": scores}

def detect_emotion_multi_local(text: str) -> Dict[str, Any]:
    clauses = split_clauses(text)
    clause_infos = [analyze_clause(c) for c in clauses]
    per_target: Dict[str, Dict[str,Any]] = {}
    for ci in clause_infos:
        targ_list = ci.get("targets") or ["_general"]
        for t in targ_list:
            key = t.lower()
            if key not in per_target:
                per_target[key] = {"counts": {}, "clauses": [], "confidences": []}
            per_target[key]["clauses"].append(ci["clause"])
            per_target[key]["counts"][ci["emotion"]] = per_target[key]["counts"].get(ci["emotion"], 0) + 1
            per_target[key]["confidences"].append(ci["confidence"])
    for k,v in per_target.items():
        counts = v["counts"]
        dominant = max(counts, key=lambda x: counts[x]) if counts else "neutral"
        avg_conf = sum(v.get("confidences", [0]))/max(1, len(v.get("confidences", [])))
        v["dominant"] = dominant
        v["avg_confidence"] = round(avg_conf,2)
    global_counts = {}
    for ci in clause_infos:
        global_counts[ci["emotion"]] = global_counts.get(ci["emotion"], 0) + 1
    overall = max(global_counts, key=lambda x: global_counts[x]) if global_counts else "neutral"
    return {"clauses": clause_infos, "per_target": per_target, "overall": overall, "global_counts": global_counts}

def extract_associations_llm(user_text: str) -> Optional[Dict[str, Any]]:
    prompt = f"""
You are an assistant that extracts emotional associations from a user's text.
Return ONLY JSON, no extra commentary.

Format:
{{
 "feelings":[
   {{"target":"<topic>", "emotion":"positive|negative|mixed", "strength":"low|moderate|strong"}},
   ...
 ]
}}

Text:
\"\"\"{user_text}\"\"\"
"""
    out = call_ollama_cli(prompt)
    if not out:
        return None
    m = re.search(r'(\{.*\})', out, flags=re.DOTALL)
    if not m:
        return None
    js = m.group(1)
    try:
        return json.loads(js)
    except Exception:
        return None

def _facts_for_topic(topic: str) -> Optional[str]:
    t = topic.lower()
    if "bat" in t:
        return ("Bats are mammals capable of sustained flight; many species eat insects and help control pests. "
                "They use echolocation and many are important pollinators or pest controllers.")
    if "wolf" in t or "wolves" in t:
        return ("Wolves (Canis lupus) are social carnivores that often live in packs and hunt cooperatively. "
                "They play important roles as apex predators.")
    if "mosquito" in t or "mosquitos" in t:
        return ("Mosquitoes are small flying insects and can be disease vectors; common control measures include reducing standing water and using repellents.")
    if "job" in t or "resume" in t:
        return ("Tailor your resume to the role, prepare STAR stories for interviews, and keep a concise portfolio.")
    return None

def fallback_reply_multi(user_text: str, info: Dict[str, Any], memory: Dict[str,str]) -> str:
    per_t = info["per_target"]
    lines = []
    overall = info.get("overall", "neutral")
    if overall != "neutral":
        lines.append(f"(Overall detected: {overall})")
    for target, data in per_t.items():
        if target == "_general":
            for ci in data["clauses"]:
                lines.append(f"> {ci}")
            lines.append("I can help with that — tell me what you want (facts, steps, practice).")
            lines.append("")
            continue
        dom = data["dominant"]; conf = data.get("avg_confidence", 0.0)
        mem_val = memory.get(target)
        if mem_val == "negative":
            lines.append(f"I see you've expressed negative feelings about **{target}** before; I will avoid suggesting activities with it.")
            facts = _facts_for_topic(target)
            if facts: lines.append(facts)
            lines.append("If you'd like alternatives or coping tips, tell me which direction you prefer.")
            lines.append("")
            continue
        if dom == "happy":
            lines.append(f"Nice — you feel positive about **{target}** (confidence {conf}).")
            facts = _facts_for_topic(target) or f"Ask me a focused question about {target} (behavior, habitat, tips)."
            lines.append(facts)
            lines.append("Next step: pick one aspect to dive deeper into.")
            lines.append("")
            continue
        if dom == "angry":
            lines.append(f"You dislike **{target}** (confidence {conf}). If it's bothersome, I can suggest ways to reduce exposure or cope.")
            if "mosquito" in target:
                lines.append("- Reduce standing water; use screens/repellents; traps or professional control if needed.")
            else:
                lines.append(f"- Tell me what specifically troubles you about {target} and I will propose short steps.")
            lines.append("")
            continue
        if dom == "worried":
            lines.append(f"You seem worried about **{target}** (confidence {conf}). Let's reduce uncertainty:")
            lines.append("- Step 1: define the specific worry. Step 2: one small action to test or reduce risk.")
            lines.append("")
            continue
        facts = _facts_for_topic(target)
        lines.append(f"About **{target}**:")
        if facts: lines.append(facts)
        else: lines.append("I don't have a curated fact for this topic—ask a specific question.")
        lines.append("")
    return "\n".join([p for p in lines if p is not None])

def update_memory_from_associations(memory: Dict[str,str], associations: Dict[str,Any]) -> Tuple[Dict[str,str], List[Tuple[str,str]]]:
    new = []
    for feeling in associations.get("feelings", []):
        t = feeling.get("target","").strip().lower()
        emo = feeling.get("emotion","").strip().lower()
        if not t or not emo:
            continue
        if emo in ("positive","pos","happy","like","love","adore","enjoy"):
            mapped = "positive"
        elif emo in ("negative","neg","hate","dislike","angry"):
            mapped = "negative"
        else:
            mapped = None
        if mapped:
            memory[t] = mapped
            new.append((t, mapped))
    return memory, new

def extract_associations(user_text: str, last_topic: Optional[str], use_llm: bool = True) -> Dict[str,Any]:
    if use_llm:
        data = extract_associations_llm(user_text)
        if data and isinstance(data, dict) and "feelings" in data:
            feelings = data["feelings"]
            for f in feelings:
                t = (f.get("target") or "").strip().lower()
                if t in PRONOUNS and last_topic:
                    f["target"] = last_topic
            return {"feelings": feelings}
    info = detect_emotion_multi_local(user_text)
    feelings = []
    for t, v in info["per_target"].items():
        if t == "_general":
            continue
        dom = v.get("dominant","neutral")
        strength = "moderate"
        if v.get("avg_confidence",0) >= 0.8: strength = "strong"
        elif v.get("avg_confidence",0) < 0.35: strength = "low"
        emotion = "mixed"
        if dom == "happy": emotion = "positive"
        elif dom in ("angry","worried","sad"): emotion = "negative"
        else: emotion = "mixed"
        if t in PRONOUNS and last_topic:
            t = last_topic
        feelings.append({"target": t, "emotion": emotion, "strength": strength})
    return {"feelings": feelings}
def generate_reply(user_text: str, memory: Dict[str,str], associations: Dict[str,Any], use_llm: bool = True) -> str:
    info = detect_emotion_multi_local(user_text)
    if use_llm:
        avoid = [k for k,v in memory.items() if v == "negative"]
        prefer = [k for k,v in memory.items() if v == "positive"]
        prompt = f"""
You are an empathetic assistant.
User message:
\"\"\"{user_text}\"\"\"

User memory avoid_suggesting = {avoid}
User memory prefer_for_comfort = {prefer}
Detected associations = {json.dumps(associations)}

RULES: 1) Do NOT recommend topics in avoid_suggesting. 2) Be validating for negative topics. 3) Reinforce positive topics. 4) If conflict exists, treat each target separately.
Produce a reply that acknowledges feelings, addresses each target with short blocks, gives safe suggestions, and ends with a follow-up question.
Return only the reply text.
"""
        out = call_ollama_cli(prompt)
        if out:
            return out
    return fallback_reply_multi(user_text, info, memory)

def chat():
    print(" Empathy Chatbot (fixed) — /quit /show /reset /forget <topic> /persist on|off /confirm on|off")
    memory = load_memory()
    persist = True
    confirm_save = False
    use_llm = True
    last_topic: Optional[str] = None
    if call_ollama_cli("say hello") is None:
        print("[llm] Ollama CLI not found — running in local fallback mode.")
        use_llm = False
    else:
        print("[llm] Ollama CLI available — will try to use it.")
    try:
        while True:
            try:
                user = input("\nYou: ").strip()
            except EOFError:
                print("\nExit")
                break
            if not user:
                continue
            cmd = user.lower().strip()
            if cmd in ("/quit","/exit"):
                if persist:
                    save_memory_atomic(memory)
                print("Goodbye.")
                break
            if cmd.startswith("/persist"):
                parts = cmd.split()
                if len(parts)>=2 and parts[1] in ("on","off"):
                    persist = (parts[1]=="on")
                print(f"[setting] persist={persist}")
                continue
            if cmd.startswith("/confirm"):
                parts = cmd.split()
                if len(parts)>=2 and parts[1] in ("on","off"):
                    confirm_save = (parts[1]=="on")
                print(f"[setting] confirm_save={confirm_save}")
                continue
            if cmd == "/show":
                print("Memory:", json.dumps(memory, indent=2, ensure_ascii=False))
                continue
            if cmd.startswith("/forget"):
                parts = user.split(maxsplit=1)
                if len(parts)==2:
                    t = parts[1].strip().lower()
                    if t in memory:
                        del memory[t]
                        if persist: save_memory_atomic(memory)
                        print(f"[memory] forgot {t}")
                    else:
                        print(f"[memory] not found: {t}")
                else:
                    print("Usage: /forget <topic>")
                continue
            if cmd == "/reset":
                yn = input("Erase memory? (yes/no): ").strip().lower()
                if yn in ("y","yes"):
                    memory = {}
                    save_memory_atomic(memory)
                    print("[memory] cleared.")
                continue

            associations = extract_associations(user, last_topic, use_llm=use_llm)
            for f in associations.get("feelings", []):
                t = (f.get("target") or "").strip().lower()
                if t and t not in PRONOUNS and len(t)>1:
                    last_topic = t
            memory, newly_added = update_memory_from_associations(memory, associations)
            if newly_added and confirm_save:
                for (t,mapped) in list(newly_added):
                    ans = input(f"[memory] Detected you feel {mapped} about '{t}'. Save? (yes/no): ").strip().lower()
                    if ans not in ("y","yes"):
                        if t in memory: del memory[t]
                        print(f"[memory] skipped saving '{t}'")
                    else:
                        print(f"[memory] saved '{t}' -> {mapped}")
                if persist:
                    save_memory_atomic(memory)
            else:
                if newly_added and persist:
                    save_memory_atomic(memory)
                    print(f"[memory] updated: {newly_added}")

            reply = generate_reply(user, memory, associations, use_llm=use_llm)
            print("\nBot:", reply)

    except KeyboardInterrupt:
        print("\nInterrupted.")
        if persist: save_memory_atomic(memory)

if __name__ == "__main__":
    chat()
