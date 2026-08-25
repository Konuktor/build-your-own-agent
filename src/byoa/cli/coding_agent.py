"""The coding-agent CLI (Chapter 04 flagship).

Usage:
    byoa-agent "<task>" --workspace PATH [--allow PATTERN]... [--max-turns N]

Examples:
    byoa-agent "add a divide function with tests" \\
        --workspace examples/demo_repo --allow 'pytest*' --allow 'python *'

The tool requires a configured provider (BYOA_API_KEY/BYOA_BASE_URL/BYOA_MODEL);
see chapter 04's README for an offline scripted demo.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from byoa.agent.coding import DEFAULT_SYSTEM_PROMPT, CodingAgent, CodingAgentConfig
from byoa.config import ConfigurationError, load_settings


def _no_provider_message() -> str:
    return (
        "No provider configured. Export BYOA_API_KEY / BYOA_BASE_URL / BYOA_MODEL,\n"
        "or run the offline demo: python chapters/04-coding-agent/final.py"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="byoa-agent",
        description="Terminal coding agent built from first principles.",
    )
    parser.add_argument("task", help="What should the agent do?")
    parser.add_argument(
        "--workspace", type=Path, default=Path("."), help="project root (default: cwd)"
    )
    parser.add_argument(
        "--allow",
        action="append",
        default=[],
        metavar="PATTERN",
        help="shell allow-list pattern, repeatable (e.g. --allow 'pytest*')",
    )
    parser.add_argument("--max-turns", type=int, default=30)
    parser.add_argument("--max-context-tokens", type=int, default=100_000)
    parser.add_argument("--quiet", action="store_true", help="suppress live event stream")
    return parser


def main() -> None:
    args = build_parser().parse_args()

    try:
        settings = load_settings()
        if settings.api_key == "unset":
            raise SystemExit(_no_provider_message())
    except ConfigurationError:
        raise SystemExit(_no_provider_message()) from None

    from byoa.llm import OpenAICompatLLM

    allowed = tuple(args.allow) or ("pytest*", "python *", "python3 *", "ls", "ls *")
    config = CodingAgentConfig(
        workspace_root=args.workspace,
        allowed_commands=allowed,
        max_turns=args.max_turns,
        max_context_tokens=args.max_context_tokens,
        system_prompt=DEFAULT_SYSTEM_PROMPT,
    )

    from byoa.llm import LLM

    llm: LLM = OpenAICompatLLM(settings)

    def print_event(event: object) -> None:
        if args.quiet:
            return
        render = getattr(event, "render", None)
        if callable(render):
            print(render(), flush=True)

    agent = CodingAgent(llm=llm, config=config, on_event=print_event)
    result = agent.run(args.task)

    if not args.quiet:
        print("\n" + "-" * 60)
    print(f"stop_reason={result.stop_reason} turns={result.turns}")
    print("\nfinal answer:\n" + result.output)


if __name__ == "__main__":
    main()
