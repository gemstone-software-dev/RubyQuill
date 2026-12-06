"""CLI: python -m app.compile <slug> [--profile book]."""

from __future__ import annotations

import argparse
import sys
import time

from app.compile.jobs import get_job, start_html_compile


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compile RubyQuill project to HTML zip")
    parser.add_argument("slug", help="Project slug")
    parser.add_argument("--profile", default="book")
    args = parser.parse_args(argv)

    job = start_html_compile(args.slug, profile=args.profile)
    job_id = job["id"]
    print(f"Started job {job_id}", flush=True)
    while True:
        current = get_job(args.slug, job_id)
        status = current.get("status")
        print(
            f"[{current.get('percent', 0)}%] {status}: {current.get('message')}",
            flush=True,
        )
        if status in ("done", "error"):
            if status == "error":
                print(current.get("error") or "Compile failed", file=sys.stderr)
                return 1
            print(current.get("artifact_path") or "done")
            return 0
        time.sleep(0.25)


if __name__ == "__main__":
    raise SystemExit(main())
