"""Write the agent's compiled graph into docs/architecture.md (`make agent-graph`)."""

from __future__ import annotations

from oluso.config import project_root
from oluso.services.agent import mermaid

DOC = project_root() / "docs" / "architecture.md"
BEGIN = "<!-- BEGIN GENERATED: agent graph (make agent-graph) -->"
END = "<!-- END GENERATED: agent graph -->"


def block() -> str:
    return f"{BEGIN}\n\n```mermaid\n{mermaid().strip()}\n```\n\n{END}"


def main() -> None:
    text = DOC.read_text(encoding="utf-8")
    start, end = text.index(BEGIN), text.index(END) + len(END)
    DOC.write_text(text[:start] + block() + text[end:], encoding="utf-8")
    print(f"Wrote the agent graph to {DOC.relative_to(project_root())}")


if __name__ == "__main__":
    main()
