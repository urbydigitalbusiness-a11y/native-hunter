from __future__ import annotations

import argparse
import json
import os
import sys

from .client import NativeHunterAPI
from .contracts import AgentResult, AgentState, AgentTask, Role
from .queue import CentralQueue
from .roles import analyst_summarize, orchestrator_plan


def _queue(args: argparse.Namespace) -> CentralQueue:
    return CentralQueue(args.queue or os.getenv("MUSE_AGENT_QUEUE_PATH", "native-hunter-agent-queue.sqlite3"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="muse-agents")
    parser.add_argument("--queue")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    sub.add_parser("recover")
    enqueue = sub.add_parser("enqueue")
    enqueue.add_argument("role", choices=[r.value for r in Role])
    enqueue.add_argument("task_type")
    enqueue.add_argument("--payload", default="{}")
    enqueue.add_argument("--idempotency-key", required=True)
    enqueue.add_argument("--priority", type=int, default=2)
    claim = sub.add_parser("claim")
    claim.add_argument("role", choices=[r.value for r in Role])
    claim.add_argument("agent_id")
    claim.add_argument("--max-running", type=int, default=1)
    heartbeat = sub.add_parser("heartbeat")
    heartbeat.add_argument("task_id"); heartbeat.add_argument("agent_id")
    complete = sub.add_parser("complete")
    complete.add_argument("task_id"); complete.add_argument("role", choices=[r.value for r in Role])
    complete.add_argument("agent_id"); complete.add_argument("--summary", default="completed")
    complete.add_argument("--result", default="{}")
    fail = sub.add_parser("fail")
    fail.add_argument("task_id"); fail.add_argument("agent_id"); fail.add_argument("error")
    fail.add_argument("--non-retryable", action="store_true")
    agent = sub.add_parser("agent-status")
    agent.add_argument("role", choices=[r.value for r in Role])
    agent.add_argument("state", choices=[s.value for s in AgentState])
    agent.add_argument("--chat-id")
    sub.add_parser("plan-argentina")
    sub.add_parser("analyst-report")
    sub.add_parser("preflight")
    bootstrap = sub.add_parser("bootstrap-networks")
    bootstrap.add_argument("--activate", action="store_true",
                           help="create missing networks as active (default: paused)")
    args = parser.parse_args(argv)
    queue = _queue(args)
    output: object
    if args.command == "status":
        output = queue.status()
    elif args.command == "recover":
        output = {"recovered": queue.recover_expired()}
    elif args.command == "enqueue":
        output = queue.enqueue(AgentTask(Role(args.role), args.task_type, json.loads(args.payload),
                                         args.idempotency_key, priority=args.priority))
    elif args.command == "claim":
        output = queue.claim(Role(args.role), args.agent_id, max_running=args.max_running)
        queue.set_agent_status(Role(args.role), AgentState.RUNNING if output else AgentState.WAITING,
                               chat_id=args.agent_id, current_task_id=(output or {}).get("task_id"))
    elif args.command == "heartbeat":
        output = queue.heartbeat(args.task_id, args.agent_id)
    elif args.command == "complete":
        extra = json.loads(args.result)
        output = queue.complete(AgentResult(args.task_id, Role(args.role), "succeeded", args.summary,
                                            artifacts=extra.get("artifacts", []),
                                            native_hunter_refs=extra.get("native_hunter_refs", []),
                                            next_tasks=extra.get("next_tasks", [])), args.agent_id)
        queue.set_agent_status(Role(args.role), AgentState.COMPLETED, chat_id=args.agent_id)
    elif args.command == "fail":
        output = queue.fail(args.task_id, args.agent_id, args.error, retryable=not args.non_retryable)
    elif args.command == "agent-status":
        queue.set_agent_status(Role(args.role), AgentState(args.state), chat_id=args.chat_id)
        output = queue.status()
    elif args.command == "plan-argentina":
        api = NativeHunterAPI()
        try:
            publishers = api.publishers("AR")
            pages = {str(p["id"]): api.publisher_pages(str(p["id"])) for p in publishers}
            tasks = orchestrator_plan(publishers, pages)
            output = {"publishers": len(publishers), "tasks": [queue.enqueue(task) for task in tasks]}
            api.agent_log("muse-orchestrator", "argentina_plan_created", "Argentina agent tasks planned.",
                          {"publishers": len(publishers), "tasks": len(tasks)})
        finally:
            api.close()
    elif args.command == "preflight":
        # Read-only readiness check: no scheduling, capture or writes.
        api = NativeHunterAPI()
        try:
            networks = api.all_networks()
            publishers = api.publishers("AR")
            pages = {str(p["id"]): api.publisher_pages(str(p["id"])) for p in publishers}
            active_publishers = [p for p in publishers if p.get("monitoring_status") == "active"]
            active_pages = [pg for lst in pages.values() for pg in lst if pg.get("status") == "active"]
            output = {
                "api_health": api.health(),
                "networks": {n.get("name"): n.get("status") for n in networks},
                "networks_active": sorted(n["name"] for n in networks if n.get("status") == "active"),
                "publishers_ar": len(publishers),
                "publishers_ar_active": len(active_publishers),
                "pages_active": len(active_pages),
                "dashboard_summary": api.dashboard_summary(),
                "ready_for_first_collection": bool(
                    {"Taboola", "Outbrain", "MGID"} <= {n["name"] for n in networks if n.get("status") == "active"}
                    and active_publishers and active_pages
                ),
            }
        finally:
            api.close()
    elif args.command == "bootstrap-networks":
        # Idempotent: creates only missing canonical networks, paused unless
        # --activate is explicit. Run against a test API first.
        api = NativeHunterAPI()
        try:
            existing = {str(n.get("name", "")).strip().lower(): n for n in api.all_networks()}
            created, present = [], []
            for name in ("Taboola", "Outbrain", "MGID"):
                if name.lower() in existing:
                    present.append({"name": name, "status": existing[name.lower()].get("status")})
                else:
                    created.append(api.create_network(name, "active" if args.activate else "paused"))
            output = {"created": created, "already_present": present}
        finally:
            api.close()
    elif args.command == "analyst-report":
        api = NativeHunterAPI()
        try:
            library = api.dashboard_library(limit=100)
            output = analyst_summarize(library.get("items", []))
        finally:
            api.close()
    else:
        raise AssertionError(args.command)
    json.dump(output, sys.stdout, ensure_ascii=False, indent=2, default=str)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
