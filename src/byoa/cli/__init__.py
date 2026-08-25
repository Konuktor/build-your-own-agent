"""Command-line entry points."""

from .chat import main as chat_main
from .coding_agent import main as coding_agent_main

__all__ = ["chat_main", "coding_agent_main"]
