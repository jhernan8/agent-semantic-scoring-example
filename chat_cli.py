#!/usr/bin/env python3
"""Interactive terminal chat with a Foundry agent + per-response scoring.

Usage:
    python chat_cli.py
    python chat_cli.py --no-scoring          # skip evaluation
    python chat_cli.py --agent MyOtherAgent  # override agent name

Type your messages and press Enter.  Type 'quit' or 'exit' to end.
After each assistant response the configured evaluators run and print scores.
"""

from __future__ import annotations

import argparse
import sys

from agent.config import AgentConfig
from agent.conversation import AgentConversation
from agent.scoring import ResponseScorer


# ── ANSI helpers ───────────────────────────────────────────────────────

BLUE = "\033[94m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
DIM = "\033[2m"
RESET = "\033[0m"
BOLD = "\033[1m"


def _print_banner() -> None:
    print(f"\n{BOLD}{'='*60}{RESET}")
    print(f"{BOLD}  Agent Chat with Scoring{RESET}")
    print(f"{DIM}  Type your message and press Enter.{RESET}")
    print(f"{DIM}  Commands: 'quit'/'exit' to end, 'history' to show turns.{RESET}")
    print(f"{BOLD}{'='*60}{RESET}\n")


def _print_scores(scored) -> None:
    """Pretty-print evaluation scores for one turn."""
    print(f"\n  {CYAN}--- Scores ---{RESET}")
    for name, detail in scored.details.items():
        if "error" in detail:
            print(f"  {YELLOW}{name}: ERROR - {detail['error']}{RESET}")
        else:
            score = detail.get("score", "?")
            result = detail.get("result", "")
            reason = detail.get("reason", "")
            badge = (
                f"{GREEN}PASS{RESET}"
                if result == "pass"
                else f"{YELLOW}{result}{RESET}"
            )
            if isinstance(score, float):
                print(f"  {name}: {BOLD}{score:.1f}{RESET}  [{badge}]")
            else:
                print(f"  {name}: {BOLD}{score}{RESET}  [{badge}]")
            if reason:
                # Truncate long reasons for readability
                short = reason[:120] + "..." if len(reason) > 120 else reason
                print(f"    {DIM}{short}{RESET}")
    print()


def _print_history(conversation: AgentConversation) -> None:
    """Dump the full conversation history."""
    print(f"\n{BOLD}Conversation history ({len(conversation.turns)} turns):{RESET}")
    for i, turn in enumerate(conversation.turns, 1):
        print(f"\n  {BLUE}[{i}] You:{RESET} {turn.user_message}")
        print(f"  {GREEN}[{i}] Agent:{RESET} {turn.assistant_response}")
        if turn.tools_used:
            print(f"  {DIM}Tools: {', '.join(turn.tools_used)}{RESET}")
        if turn.scores:
            scores_str = " | ".join(
                f"{k}={v:.1f}" if isinstance(v, float) else f"{k}={v}"
                for k, v in turn.scores.items()
            )
            print(f"  {DIM}Scores: {scores_str}{RESET}")
    print()


# ── Main loop ──────────────────────────────────────────────────────────


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Chat with a Foundry agent in the terminal"
    )
    parser.add_argument("--agent", type=str, default=None, help="Override agent name")
    parser.add_argument(
        "--model", type=str, default=None, help="Override model deployment name"
    )
    parser.add_argument(
        "--endpoint", type=str, default=None, help="Override project endpoint"
    )
    parser.add_argument(
        "--no-scoring", action="store_true", help="Disable per-response evaluation"
    )
    parser.add_argument(
        "--evaluators",
        type=str,
        default=None,
        help="Comma-separated evaluator names (e.g. relevance,coherence)",
    )
    args = parser.parse_args()

    # Build config from args + env
    kwargs: dict = {}
    if args.agent:
        kwargs["agent_name"] = args.agent
    if args.model:
        kwargs["model_deployment"] = args.model
    if args.endpoint:
        kwargs["project_endpoint"] = args.endpoint
    if args.evaluators:
        kwargs["evaluators"] = args.evaluators.split(",")

    config = AgentConfig(**kwargs)

    _print_banner()
    print(f"{DIM}Agent: {config.agent_name} | Model: {config.model_deployment}{RESET}")
    if not args.no_scoring:
        print(f"{DIM}Evaluators: {', '.join(config.evaluators)}{RESET}")
    print()

    # Initialise conversation & scorer
    scorer = None if args.no_scoring else ResponseScorer(config)

    with AgentConversation(config) as conversation:
        print(
            f"{DIM}Conversation started (id: {conversation.conversation_id}){RESET}\n"
        )

        while True:
            try:
                user_input = input(f"{BLUE}{BOLD}You: {RESET}").strip()
            except (KeyboardInterrupt, EOFError):
                print("\n\nGoodbye!")
                break

            if not user_input:
                continue
            if user_input.lower() in ("quit", "exit"):
                print("\nGoodbye!")
                break
            if user_input.lower() == "history":
                _print_history(conversation)
                continue

            # Send to agent
            print(f"{DIM}Thinking...{RESET}", end="", flush=True)
            try:
                response_text = conversation.send(user_input)
            except Exception as exc:
                print(f"\r{YELLOW}Error: {exc}{RESET}")
                continue
            print(f"\r{GREEN}{BOLD}Agent:{RESET} {response_text}")

            # Show if grounding context was extracted from tool/search
            turn = conversation.get_last_turn()
            if turn and turn.tools_used:
                print(f"  {DIM}[Tools used: {', '.join(turn.tools_used)}]{RESET}")
            if turn and turn.context:
                ctx_preview = turn.context[:150].replace("\n", " ")
                print(
                    f"  {DIM}[Grounding context: {len(turn.context)} chars] {ctx_preview}...{RESET}"
                )

            # Score the response
            if scorer:
                try:
                    # Pass prior turns so evaluators see multi-turn context
                    history = (
                        conversation.turns[:-1] if len(conversation.turns) > 1 else None
                    )
                    scored = scorer.score_turn(turn, conversation_history=history)
                    _print_scores(scored)
                except Exception as exc:
                    print(f"  {YELLOW}Scoring error: {exc}{RESET}\n")

    print(f"\n{DIM}Session complete — {len(conversation.turns)} turns.{RESET}")


if __name__ == "__main__":
    main()
