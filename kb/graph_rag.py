"""Part 6 — GraphRAG: answer by walking the knowledge graph, not by ranking chunks.

    seeds     entities/symbols named in the question  +  pages BM25 likes best
    expand    breadth-first walk up to `hops`, skipping structural edges and hub nodes
    textualize  typed facts  "head -[REL]-> tail  (source; evidence)"  + best chunk per reached page

Global/community summaries (Edge et al., 2024) are a stretch goal; this is the *local* variant.

    python -m kb.graph_rag "Can I use the 3D view together with map mode?"
    python -m kb.graph_rag --related "map mode"
"""
from __future__ import annotations

import argparse
import re
from collections import deque
from functools import lru_cache

from . import llm
from .flat_rag import generate
from .graph_build import canon, load
from .retriever import get_retriever, tokenize

SKIP_RELATIONS = {"IN_SECTION", "NEXT", "MEMBER_OF"}   # structural: they connect everything to everything
HUB_DEGREE = 40                                        # do not expand *through* nodes busier than this
MAX_FACTS = 40
MAX_PAGES = 6


@lru_cache(maxsize=1)
def graph():
    return load()


def _label(g, n: str) -> str:
    return g.nodes[n].get("label", n)


# --------------------------------------------------------------------------- seeds
def seeds(question: str, g=None, k_pages: int = 3) -> list[str]:
    """Return seed node ids for the question, most specific first, no duplicates:
      1. every Symbol / Entity node whose canonical label occurs in the question
         (match whole words; for single-word labels require length >= 4 to avoid noise),
      2. the pages of the top-`k_pages` BM25 chunks for the question ("page:<slug>").
    """
    g = g or graph()
    q_canon = canon(question)

    candidates: list[tuple[int, str]] = []
    for n, d in g.nodes(data=True):
        if d.get("type") in ("Page", "Section", "Object"):
            continue
        lbl = canon(d.get("label", ""))
        if not lbl:
            continue
        words = lbl.split()
        if len(words) == 1 and len(lbl) < 4:
            continue
        if re.search(rf"\b{re.escape(lbl)}\b", q_canon):
            candidates.append((len(lbl), n))

    candidates.sort(key=lambda item: (-item[0], item[1]))
    matched_nodes = [n for _, n in candidates]

    bm25_pages: list[str] = []
    for chunk in get_retriever().search(question, k_pages * 2):
        slug = chunk.get("slug")
        if not slug:
            continue
        page_id = f"page:{slug}"
        if page_id in g and page_id not in bm25_pages:
            bm25_pages.append(page_id)
            if len(bm25_pages) >= k_pages:
                break

    return list(dict.fromkeys(matched_nodes + bm25_pages))

# --------------------------------------------------------------------------- expand
def expand(g, start: list[str], hops: int = 2) -> tuple[set[str], list[tuple]]:
    """Breadth-first walk from the seeds over edges in BOTH directions (g.out_edges and
    g.in_edges), up to `hops` steps. Ignore edges whose relation is in SKIP_RELATIONS.
    A node with total degree > HUB_DEGREE may be reached but is not expanded further
    (seeds are always expanded). Returns (visited nodes, list of traversed edges as
    (u, v, data) tuples, each edge once)."""
    seed_set = {s for s in start if s in g}
    visited: set[str] = set(seed_set)
    seen_edges: set[tuple] = set()
    traversed: list[tuple] = []

    queue = deque((s, 0) for s in start if s in g)

    while queue:
        cur, depth = queue.popleft()
        if depth >= hops:
            continue
        if cur not in seed_set and g.degree(cur) > HUB_DEGREE:
            continue

        incident = list(g.out_edges(cur, keys=True, data=True)) + list(
            g.in_edges(cur, keys=True, data=True)
        )
        for u, v, k, d in incident:
            if d.get("relation") in SKIP_RELATIONS:
                continue
            edge_key = (u, v, k)
            if edge_key not in seen_edges:
                seen_edges.add(edge_key)
                traversed.append((u, v, d))

            nbr = v if u == cur else u
            if nbr not in visited:
                visited.add(nbr)
                queue.append((nbr, depth + 1))

    return visited, traversed


# --------------------------------------------------------------------------- textualize
def _edge_score(d: dict, question_tokens: set[str], g, u, v) -> float:
    """Prefer semantic (llm) edges and edges whose endpoints share words with the question."""
    words = set(tokenize(_label(g, u) + " " + _label(g, v)))
    return {"llm": 3.0, "derived": 1.0}.get(d.get("layer"), 0.5) + len(words & question_tokens)


def textualize(g, question: str, nodes: set[str], edges: list[tuple]) -> tuple[str, list[str]]:
    """Turn the subgraph into LLM context. Returns (context text, page slugs used).

    * Facts: keep llm-layer and RELATED/LINKS_TO/MENTIONS edges, rank them with _edge_score,
      keep the top MAX_FACTS, one line each:
          Chart.layout -[REQUIRES]-> chart.load   [graph-nexus-api-chart-layout] "evidence..."
      (llm edges carry an evidence quote; other edges just the source slug).
    * Passages: for the reached pages (page:<slug> nodes), rank them by how many kept facts
      cite them, keep MAX_PAGES, and add the best BM25 chunk *from that page* for the question.
      Format passages as "[slug] text" so generate() can cite them.
    """
    q_tokens = set(tokenize(question))
    keep_rels = {"RELATED", "LINKS_TO", "MENTIONS"}

    eligible = [
        (u, v, d)
        for u, v, d in edges
        if d.get("layer") == "llm" or d.get("relation") in keep_rels
    ]
    eligible.sort(key=lambda e: -_edge_score(e[2], q_tokens, g, e[0], e[1]))
    top_edges = eligible[:MAX_FACTS]

    fact_lines: list[str] = []
    page_citations: dict[str, int] = {
        n[len("page:") :]: 0 for n in nodes if n.startswith("page:")
    }

    for u, v, d in top_edges:
        src = d.get("source", "")
        line = f"{_label(g, u)} -[{d['relation']}]-> {_label(g, v)}   [{src}]"
        if d.get("layer") == "llm" and d.get("evidence"):
            line += f' "{d["evidence"]}"'
        fact_lines.append(line)

        cited_slugs = set()
        if src in page_citations:
            cited_slugs.add(src)
        for endpoint in (u, v):
            if endpoint.startswith("page:"):
                slug = endpoint[len("page:") :]
                if slug in page_citations:
                    cited_slugs.add(slug)
        for slug in cited_slugs:
            page_citations[slug] += 1

    ranked_slugs = sorted(page_citations.keys(), key=lambda s: (-page_citations[s], s))
    selected_slugs = ranked_slugs[:MAX_PAGES]

    retriever = get_retriever()
    scored_chunks = sorted(
        zip(retriever.bm25.scores(tokenize(question)), retriever.chunks),
        key=lambda item: -item[0],
    )
    best_chunk_by_slug: dict[str, dict] = {}
    for _, chunk in scored_chunks:
        slug = chunk.get("slug")
        if slug in selected_slugs and slug not in best_chunk_by_slug:
            best_chunk_by_slug[slug] = chunk
            if len(best_chunk_by_slug) == len(selected_slugs):
                break
    if len(best_chunk_by_slug) < len(selected_slugs):
        for chunk in retriever.chunks:
            slug = chunk.get("slug")
            if slug in selected_slugs and slug not in best_chunk_by_slug:
                best_chunk_by_slug[slug] = chunk

    passage_blocks = [
        f"[{slug}] {best_chunk_by_slug[slug]['text']}"
        for slug in selected_slugs
        if slug in best_chunk_by_slug
    ]
    used_pages = [slug for slug in selected_slugs if slug in best_chunk_by_slug]

    sections: list[str] = []
    if fact_lines:
        sections.append("Facts:\n" + "\n".join(fact_lines))
    if passage_blocks:
        sections.append("Passages:\n" + "\n\n".join(passage_blocks))

    return "\n\n".join(sections), used_pages


# --------------------------------------------------------------------------- answer
def answer(question: str, hops: int = 2, hybrid: bool = False) -> dict:
    """GraphRAG answer. hybrid=True also appends the flat-RAG top-4 chunks (graph + text)."""
    g = graph()
    start = seeds(question, g)
    nodes, edges = expand(g, start, hops)
    context, pages = textualize(g, question, nodes, edges)
    if hybrid:
        extra = [c for c in get_retriever().search(question, 4) if c["slug"] not in pages]
        context += "\n\n" + "\n\n".join(f"[{c['slug']}] {c['text']}" for c in extra)
        pages += list(dict.fromkeys(c["slug"] for c in extra))
    return {"answer": generate(question, context), "pages": pages, "seeds": start[:10],
            "subgraph": {"nodes": len(nodes), "edges": len(edges)},
            "context_tokens": llm.approx_tokens(context)}


def related(entity: str, g=None) -> list[str]:
    """Every semantic (llm-layer) edge touching an entity, for exploration in class."""
    g = g or graph()
    key = canon(entity)
    nodes = [n for n, d in g.nodes(data=True) if canon(d.get("label", "")) == key]
    out = []
    for n in nodes:
        for u, v, d in list(g.out_edges(n, data=True)) + list(g.in_edges(n, data=True)):
            if d.get("layer") == "llm":
                out.append(f"{_label(g, u)} -[{d['relation']}]-> {_label(g, v)}  [{d['source']}]")
    return sorted(set(out))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="*")
    ap.add_argument("--related")
    ap.add_argument("--hybrid", action="store_true")
    args = ap.parse_args()
    if args.related:
        print("\n".join(related(args.related)) or "(no semantic edges: did you build with the LLM layer?)")
    else:
        q = " ".join(args.question) or "Can I use the 3D view together with map mode?"
        out = answer(q, hybrid=args.hybrid)
        print(out["answer"], "\n\npages:", ", ".join(out["pages"]))
        print("seeds:", out["seeds"], "| subgraph:", out["subgraph"])
