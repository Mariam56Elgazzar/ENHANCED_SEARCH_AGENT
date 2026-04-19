import os
import sys

content = """
import json
import re
import sys
from app.core.config import settings

# -- Existing Maps (adapted) --
ACRONYM_MAP = {
    "rag": {
        "expanded_queries": ["Retrieval-Augmented Generation", "retrieval augmented language model"],
        "semantic_keywords": ["retrieval augmented generation", "dense retrieval"],
        "landmarks": ["Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks"]
    },
    "transformers": {
        "expanded_queries": ["attention is all you need", "self-attention mechanism"],
        "semantic_keywords": ["transformer", "attention mechanism"],
        "landmarks": ["Attention Is All You Need"]
    },
    "llm": {
        "expanded_queries": ["large language model", "foundation model NLP"],
        "semantic_keywords": ["LLM", "GPT", "foundation model"],
        "landmarks": ["Language Models are Few-Shot Learners"]
    },
    "gnn": {
        "expanded_queries": ["graph neural network", "Graph Convolutional Networks"],
        "semantic_keywords": ["GNN", "GCN", "node classification"],
        "landmarks": ["Semi-Supervised Classification with Graph Convolutional Networks"]
    },
    "rl": {
        "expanded_queries": ["reinforcement learning", "policy gradient methods"],
        "semantic_keywords": ["reward", "policy", "q-learning", "dqn"],
        "landmarks": ["Playing Atari with Deep Reinforcement Learning"]
    }
}

_TOPIC_ALIASES = {
    "large language models": "llm",
    "large language model": "llm",
    "language models": "llm",
    "attention": "transformers",
    "reinforcement learning": "rl",
}

_ACRONYM_EXPANSIONS = {
    "nas": "neural architecture search",
    "moe": "mixture of experts",
    "rag": "retrieval augmented generation",
    "gnn": "graph neural network",
    "gan": "generative adversarial network",
    "cnn": "convolutional neural network",
    "llm": "large language model",
    "rlhf": "reinforcement learning from human feedback",
    "cv": "computer vision",
    "nlp": "natural language processing",
    "kg": "knowledge graph"
}

_TOPIC_PROFILES = {}

def _is_likely_acronym(token: str) -> bool:
    if not token: return False
    if token.lower() in _ACRONYM_EXPANSIONS: return True
    if len(token) >= 2 and len(token) <= 6 and token.isupper(): return True
    return False

def _infer_long_form(token: str) -> str:
    lf = _ACRONYM_EXPANSIONS.get(token.lower())
    if lf: return lf
    # Try acronym map
    if token.lower() in ACRONYM_MAP:
        return ACRONYM_MAP[token.lower()]["expanded_queries"][0]
    return ""

def _infer_parent_topic(query: str) -> str:
    q = query.lower()
    if "neural" in q or "learning" in q or "machine" in q or "network" in q:
        return "deep learning"
    if "language" in q or "text" in q:
        return "natural language processing"
    if "quantum" in q:
        return "quantum computing"
    if "topology" in q or "homology" in q:
        return "algebraic topology"
    return "computer science"

def _normalise(text: str) -> str:
    return re.sub(r'[^a-zA-Z0-9\s-]', '', text).lower().strip()

class QueryExpander:
    def __init__(self):
        try:
            from langchain_groq import ChatGroq
            self.llm = ChatGroq(
                model=settings.FAST_MODEL,
                api_key=settings.GROQ_API_KEY,
                temperature=0.1,
                max_tokens=1000,
            )
            self._available = True
        except Exception:
            self._available = False
        self._llm_cooldown_until = 0.0

    def expand(self, query: str) -> dict:
        q = query.strip()
        original = q
        
        # 1. Generic expand
        out = self._generic_expand(q)
        
        # 2. Curated boost
        out = self._apply_dict_boost(q, out)
        
        # 3. LLM
        llm_profile = None
        if getattr(self, "_available", False):
            try:
                llm_out, llm_profile = self._llm_expand(q)
                out = self._merge_all(out, llm_out)
            except Exception:
                pass
                
        # Dedupe queries
        out = self._dedupe(out)
        
        # 4. Profile creation
        profile = self._build_generic_topic_profile(q, out, llm_profile)
        
        # 5. Bundles
        rel_bundles = self._build_retrieval_bundles(profile, q, out["expanded_queries"])
        
        out["topic_profile"] = profile
        out["retrieval_bundles"] = rel_bundles
        out["original"] = original
        
        return out

    def _generic_expand(self, query: str) -> dict:
        is_acro = _is_likely_acronym(query)
        lf = _infer_long_form(query)
        
        eqs = [query]
        if len(query.split()) > 1:
            eqs.append(f'"{query}"')
            
        if is_acro and lf:
            eqs.append(lf)
            eqs.append(f"{lf} {query}")
        else:
            if len(query.split()) <= 2:
                eqs.append(f"{query} research")
                eqs.append(f"{query} deep learning")
                if len(query.split()) == 1:
                    eqs.append(f"deep {query}")
            eqs.append(query.title())

        # Sub-word keywords
        kws = [w for w in query.split() if len(w) > 3]
        if lf:
            kws.extend(lf.split())
        kws = list(set(kws))
        if not kws:
            kws = [query]
            
        return {"expanded_queries": eqs, "semantic_keywords": kws}

    def _apply_dict_boost(self, query: str, out: dict) -> dict:
        k = query.lower()
        if k in _TOPIC_ALIASES:
            k = _TOPIC_ALIASES[k]
            
        if k in ACRONYM_MAP:
            data = ACRONYM_MAP[k]
            # Prepend
            out["expanded_queries"] = [query] + data.get("landmarks", []) + data.get("expanded_queries", []) + out["expanded_queries"]
            out["semantic_keywords"] = data.get("semantic_keywords", []) + out["semantic_keywords"]
        return out

    def _llm_expand(self, query: str) -> tuple:
        prompt = f'''{{
          "expanded_queries": ["variant 1", "variant 2"],
          "semantic_keywords": ["kw1", "kw2"],
          "topic_profile": {{"topic": "{query}", "aliases": [], "subtopics": [], "methods": [], "model_families": [], "datasets": [], "parent_topic": "..."}}
        }}'''
        msgs = self.llm.invoke(prompt)
        raw = msgs.content.strip()
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
        data = json.loads(raw)
        
        llm_out = {
            "expanded_queries": data.get("expanded_queries", []),
            "semantic_keywords": data.get("semantic_keywords", [])
        }
        return llm_out, data.get("topic_profile")

    def _merge_all(self, generic: dict, llm: dict) -> dict:
        eqs = generic["expanded_queries"] + llm["expanded_queries"]
        kws = generic["semantic_keywords"] + llm["semantic_keywords"]
        return {"expanded_queries": eqs, "semantic_keywords": kws}

    def _dedupe(self, out: dict) -> dict:
        # Avoid removing quotes by preserving unnormalized
        seen = set()
        new_eqs = []
        for eq in out["expanded_queries"]:
            key = eq.lower() if not eq.startswith('"') else eq
            if key not in seen:
                seen.add(key)
                new_eqs.append(eq)
                if len(new_eqs) >= 8:
                    break
        
        seen_kws = set()
        new_kws = []
        for kw in out["semantic_keywords"]:
            k = kw.lower()
            if k not in seen_kws:
                seen_kws.add(k)
                new_kws.append(kw)
                if len(new_kws) >= 14:
                    break
                    
        # Ensure original is first if it was there
        
        return {"expanded_queries": new_eqs, "semantic_keywords": new_kws}

    def _build_generic_topic_profile(self, query: str, out: dict, llm_profile: dict) -> dict:
        p = {
            "topic": query, "aliases": [], "acronym": "", "landmarks": [],
            "subtopics": [], "exclusions": [], "parent_topic": "",
            "child_topics": [], "datasets": [], "benchmarks": [],
            "methods": [], "model_families": []
        }
        
        k = query.lower()
        if k in _TOPIC_ALIASES:
            k = _TOPIC_ALIASES[k]
        if k in ACRONYM_MAP:
            p["landmarks"] = ACRONYM_MAP[k].get("landmarks", [])
            
        p["parent_topic"] = _infer_parent_topic(query)
        if _is_likely_acronym(query):
            p["acronym"] = query
            
        p["aliases"] = [eq for eq in out["expanded_queries"] if eq != query]
        p["subtopics"] = out["semantic_keywords"].copy()
        
        if llm_profile:
            for key in p:
                if key in llm_profile and llm_profile[key]:
                    if isinstance(p[key], list) and isinstance(llm_profile[key], list):
                        p[key].extend(llm_profile[key])
                    else:
                        p[key] = llm_profile[key]
                        
        return p

    def _build_retrieval_bundles(self, profile: dict, original: str, eqs: list) -> dict:
        b_broad = [profile["topic"]] + profile["aliases"]
        
        # landmark_titles
        long_eqs = [eq for eq in eqs if len(eq.split()) >= 4]
        b_lms = profile.get("landmarks", []) + long_eqs
        
        b_acro = []
        if profile["acronym"]:
            b_acro.append(profile["acronym"])
            b_acro.extend([eq for eq in eqs if eq.isupper() and len(eq)<10])
            
        b_subs = profile.get("subtopics", []) + profile.get("methods", [])
        
        return {
            "broad": b_broad,
            "landmark_titles": b_lms,
            "acronym": b_acro,
            "subtopics": b_subs
        }
"""

with open("app/services/query_expander.py", "w", encoding="utf-8") as f:
    f.write(content)

print("query_expander.py rewritten!")
