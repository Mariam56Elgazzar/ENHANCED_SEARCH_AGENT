"""
Query Expander Service
Expands a user query into related terms, synonyms, and known canonical paper titles
using an LLM (Groq). Falls back to a built-in acronym dictionary when the LLM is
unavailable. This is the foundation of the hybrid search agent.
"""
import json
import re
import sys
from app.core.config import settings

# ── Built-in acronym / concept expansion dictionary ────────────────────────────
# Used as fallback when the LLM is unavailable AND to seed the LLM response.
ACRONYM_MAP: dict[str, dict] = {
    # ── Retrieval & RAG ──────────────────────────────────────────────────────
    "rag": {
        "expanded_queries": [
            "RAG",
            "Retrieval-Augmented Generation",
            "retrieval augmented language model",
            "knowledge-grounded generation",
        ],
        "semantic_keywords": [
            "retrieval augmented generation", "RAG", "dense retrieval",
            "knowledge grounding", "open-domain QA", "document retrieval",
            "FAISS", "vector database", "in-context learning",
        ],
    },
    # ── Transformers / Attention ──────────────────────────────────────────────
    "transformers": {
        "expanded_queries": [
            "transformers",
            "attention is all you need",
            "self-attention mechanism",
            "transformer architecture NLP",
        ],
        "semantic_keywords": [
            "transformer", "attention mechanism", "self-attention",
            "BERT", "GPT", "encoder decoder", "sequence to sequence",
            "positional encoding", "multi-head attention",
        ],
    },
    "attention": {
        "expanded_queries": [
            "attention mechanism",
            "self-attention transformer",
            "attention is all you need",
            "neural attention NLP",
        ],
        "semantic_keywords": [
            "attention mechanism", "transformer", "self-attention",
            "query key value", "multi-head attention", "cross-attention",
        ],
    },
    # ── Large Language Models ─────────────────────────────────────────────────
    "llm": {
        "expanded_queries": [
            "LLM",
            "large language model",
            "pretrained language model",
            "foundation model NLP",
        ],
        "semantic_keywords": [
            "large language model", "LLM", "GPT", "BERT", "pretraining",
            "fine-tuning", "instruction tuning", "RLHF", "foundation model",
        ],
    },
    "gpt": {
        "expanded_queries": [
            "GPT",
            "generative pre-trained transformer",
            "autoregressive language model",
            "large language model generation",
        ],
        "semantic_keywords": [
            "GPT", "autoregressive", "generative model", "language model",
            "text generation", "few-shot learning", "prompt engineering",
        ],
    },
    # ── Diffusion Models ──────────────────────────────────────────────────────
    "diffusion": {
        "expanded_queries": [
            "diffusion models",
            "denoising diffusion probabilistic models",
            "score-based generative models",
            "DDPM image generation",
        ],
        "semantic_keywords": [
            "diffusion model", "DDPM", "score matching", "denoising",
            "image generation", "stable diffusion", "latent diffusion",
            "noise schedule", "reverse process",
        ],
    },
    # ── GAN ───────────────────────────────────────────────────────────────────
    "gan": {
        "expanded_queries": [
            "GAN",
            "generative adversarial network",
            "image synthesis GAN",
            "adversarial training generative model",
        ],
        "semantic_keywords": [
            "GAN", "generative adversarial network", "discriminator",
            "generator", "adversarial training", "image synthesis",
            "conditional GAN", "StyleGAN",
        ],
    },
    # ── BERT ──────────────────────────────────────────────────────────────────
    "bert": {
        "expanded_queries": [
            "BERT",
            "bidirectional encoder representations from transformers",
            "masked language model pre-training",
            "contextualized word embeddings",
        ],
        "semantic_keywords": [
            "BERT", "masked language model", "bidirectional encoder",
            "contextualized embeddings", "fine-tuning NLP", "RoBERTa",
        ],
    },
    # ── Reinforcement Learning ────────────────────────────────────────────────
    "rl": {
        "expanded_queries": [
            "reinforcement learning",
            "deep reinforcement learning",
            "policy gradient methods",
            "reward optimization agent",
        ],
        "semantic_keywords": [
            "reinforcement learning", "reward", "policy", "value function",
            "Q-learning", "actor-critic", "PPO", "model-free RL",
        ],
    },
    "rlhf": {
        "expanded_queries": [
            "RLHF",
            "reinforcement learning from human feedback",
            "alignment language model human preference",
            "reward model fine-tuning",
        ],
        "semantic_keywords": [
            "RLHF", "human feedback", "reward model", "alignment",
            "InstructGPT", "constitutional AI", "preference learning",
        ],
    },
    # ── CNNs ──────────────────────────────────────────────────────────────────
    "cnn": {
        "expanded_queries": [
            "CNN",
            "convolutional neural network",
            "deep convolutional network image classification",
            "ResNet VGG feature extraction",
        ],
        "semantic_keywords": [
            "CNN", "convolutional neural network", "image classification",
            "ResNet", "feature maps", "pooling", "object detection",
        ],
    },
    # ── Knowledge Graphs ─────────────────────────────────────────────────────
    "kg": {
        "expanded_queries": [
            "knowledge graph",
            "knowledge base embedding",
            "entity relation extraction",
            "graph neural network knowledge",
        ],
        "semantic_keywords": [
            "knowledge graph", "entity", "relation", "embedding",
            "graph neural network", "TransE", "link prediction",
        ],
    },
    # ── Vector Search / Embeddings ────────────────────────────────────────────
    "embeddings": {
        "expanded_queries": [
            "word embeddings",
            "sentence embeddings",
            "dense vector representations NLP",
            "Word2Vec BERT embeddings",
        ],
        "semantic_keywords": [
            "embeddings", "word vectors", "Word2Vec", "GloVe",
            "sentence-BERT", "semantic similarity", "dense retrieval",
        ],
    },
    # ── NLP General ───────────────────────────────────────────────────────────
    "nlp": {
        "expanded_queries": [
            "natural language processing",
            "NLP deep learning",
            "text classification language understanding",
            "language model NLP tasks",
        ],
        "semantic_keywords": [
            "NLP", "natural language processing", "text classification",
            "named entity recognition", "sentiment analysis", "machine translation",
        ],
    },
    # ── Computer Vision ───────────────────────────────────────────────────────
    "cv": {
        "expanded_queries": [
            "computer vision",
            "deep learning image recognition",
            "object detection segmentation",
            "visual representation learning",
        ],
        "semantic_keywords": [
            "computer vision", "image recognition", "object detection",
            "semantic segmentation", "vision transformer", "ViT",
        ],
    },
    # ── Graph Neural Networks ─────────────────────────────────────────────────
    "gnn": {
        "expanded_queries": [
            "GNN",
            "graph neural network",
            "graph convolutional network",
            "message passing neural network",
        ],
        "semantic_keywords": [
            "graph neural network", "GNN", "GCN", "node classification",
            "graph classification", "message passing", "spectral graph",
        ],
    },
    # ── Federated Learning ────────────────────────────────────────────────────
    "federated": {
        "expanded_queries": [
            "federated learning",
            "distributed machine learning privacy",
            "FedAvg communication efficient learning",
            "privacy-preserving model training",
        ],
        "semantic_keywords": [
            "federated learning", "distributed training", "FedAvg",
            "differential privacy", "communication efficiency", "data heterogeneity",
        ],
    },
}


class QueryExpander:
    """
    Uses an LLM to expand a query into multiple search variants:
      - Canonical / full technical name
      - Acronym expansions (forced)
      - Alternative phrasings / sub-topics
    Falls back to a built-in acronym map when LLM is unavailable.
    """

    def __init__(self):
        try:
            from langchain_groq import ChatGroq
            self.llm = ChatGroq(
                model=settings.FAST_MODEL,
                api_key=settings.GROQ_API_KEY,
                temperature=0.1,
                max_tokens=600,
            )
            self._available = True
        except Exception as e:
            print(f"[QueryExpander] LLM unavailable: {e}", file=sys.stderr)
            self._available = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def expand(self, query: str) -> dict:
        """
        Returns a dict:
          {
            "original": str,
            "expanded_queries": [str, ...],     # all variants to search
            "semantic_keywords": [str, ...],    # keywords for re-ranking
          }
        """
        # Check the built-in map first for known acronyms
        key = query.strip().lower()
        if key in ACRONYM_MAP:
            preset = ACRONYM_MAP[key]
            return {
                "original": query,
                "expanded_queries": preset["expanded_queries"][:5],
                "semantic_keywords": preset["semantic_keywords"][:10],
            }

        if not self._available:
            return self._fallback(query)

        try:
            return self._llm_expand(query)
        except Exception as e:
            print(f"[QueryExpander] LLM expansion failed: {e}", file=sys.stderr)
            return self._fallback(query)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _llm_expand(self, query: str) -> dict:
        prompt = f"""You are an expert academic search assistant specialised in helping users find research papers.

User query: "{query}"

Your task: Generate precise search variants that maximise HIGH-QUALITY recall across ArXiv and OpenAlex. DO NOT drift from the core topic.

Instructions:
- If the query is an acronym (e.g. RAG, GAN, CNN, BERT, RLHF), you MUST include the full spelled-out name as a separate entry.
- Include the original query term.
- Include 1-2 closely related technical phrasings (not vague synonyms).
- Do NOT include broad generic terms like "deep learning" unless the query IS about deep learning.
- semantic_keywords should be specific technical concepts, method names, or author-famous terms.

Return ONLY valid JSON (no markdown, no explanation) with exactly these keys:
- "expanded_queries": list of 3-5 precise search strings
- "semantic_keywords": list of 8-12 specific technical keywords/concepts for relevance scoring

Example for "RAG":
{{
  "expanded_queries": [
    "RAG",
    "Retrieval-Augmented Generation",
    "retrieval augmented language model",
    "knowledge-grounded text generation"
  ],
  "semantic_keywords": [
    "retrieval augmented generation", "RAG", "dense retrieval",
    "knowledge grounding", "open-domain QA", "FAISS",
    "vector database", "in-context learning", "document retrieval"
  ]
}}

Example for "transformers":
{{
  "expanded_queries": [
    "transformers",
    "attention is all you need",
    "self-attention mechanism NLP",
    "transformer architecture sequence model"
  ],
  "semantic_keywords": [
    "transformer", "attention mechanism", "self-attention", "BERT", "GPT",
    "encoder decoder", "multi-head attention", "positional encoding"
  ]
}}
"""
        response = self.llm.invoke(prompt)
        raw = response.content.strip()

        # Strip markdown code fences if present
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)

        data = json.loads(raw)

        expanded = data.get("expanded_queries", [query])
        keywords = data.get("semantic_keywords", [query])

        # Always ensure original is present
        if query not in expanded:
            expanded.insert(0, query)

        return {
            "original": query,
            "expanded_queries": expanded[:5],       # cap at 5 variants
            "semantic_keywords": keywords[:12],     # up to 12 keywords
        }

    def _fallback(self, query: str) -> dict:
        """Rule-based fallback when LLM is unavailable and query not in ACRONYM_MAP."""
        words = query.lower().split()
        # Generate simple variants
        variants = [query]
        if len(words) == 1:
            # Try to look up partial matches in acronym map
            for key, val in ACRONYM_MAP.items():
                if query.lower() in key or key in query.lower():
                    return {
                        "original": query,
                        "expanded_queries": val["expanded_queries"][:5],
                        "semantic_keywords": val["semantic_keywords"][:12],
                    }
        return {
            "original": query,
            "expanded_queries": variants,
            "semantic_keywords": words,
        }
