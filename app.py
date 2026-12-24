"""CLI and local HTTP interface."""
import argparse
import json
import logging
import time

from rag import ROOT, answer, connect, search, sync


def refresh():
    with connect() as db:
        print(json.dumps(sync(db, ROOT / "docs")), flush=True)


def ask(q):
    with connect() as db:
        results = search(db, q)
    return dict(answer=answer(q, results), sources=results)


def evaluate():
    cases = [
        ("failed quiz", "assessment.md"),
        ("course certificate", "certificates.md"),
        ("video lessons", "offline.md"),
        ("When can I retake a test?", "assessment.md"),
        ("How do I get proof of completion?", "certificates.md"),
        ("Can I watch without internet?", "offline.md"),
    ]
    ranks = []
    with connect() as db:
        for query, target in cases:
            hits = search(db, query, 3)
            rank = next((i for i, h in enumerate(hits, 1) if h["source"] == target), 0)
            print(query, target, rank or "miss")
            ranks.append(rank)
    print({"hit@1": ranks.count(1) / len(ranks),
           "MRR@3": sum(1 / r for r in ranks if r) / len(ranks)})
    if ranks[:3] != [1, 1, 1]:
        raise SystemExit("Exact keyword regression")


def serve():
    import uvicorn
    from fastapi import FastAPI, HTTPException, Query
    from fastapi.responses import FileResponse

    api = FastAPI(title="RAG Search · PostgreSQL")

    @api.get("/")
    def home():
        return FileResponse(ROOT / "index.html")

    @api.get("/search")
    def retrieve(q: str = Query(min_length=1, max_length=500)):
        if not q.strip() or "\x00" in q:
            raise HTTPException(422, "Invalid question")
        return ask(q)

    uvicorn.run(api, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["sync", "watch", "serve", "eval", "ask"])
    parser.add_argument("question", nargs="?")
    args = parser.parse_args()
    if args.command == "watch":
        while True:
            try:
                refresh()
            except Exception:
                logging.exception("Sync failed. Keeping previous index.")
            time.sleep(30)
    elif args.command == "ask":
        if not args.question:
            parser.error("Supply a quoted question")
        print(json.dumps(ask(args.question), indent=2))
    elif args.command == "eval":
        evaluate()
    else:
        refresh()
        if args.command == "serve":
            serve()
