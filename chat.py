#!/usr/bin/env python3
"""
Simple chat client for the ExpenseTracker agent.
Run while `agentcore dev` is running in another terminal.

Usage:
    python3 chat.py
    python3 chat.py --session my-session  # resume a specific session
"""
import argparse
import json
import sys
import uuid
import urllib.request
import urllib.error

BASE_URL = "http://localhost:8082/invocations"

# Local test JWT: {"sub": "user-test-123"}, unsigned (alg=none)
TEST_TOKEN = (
    "eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0"
    ".eyJzdWIiOiJ1c2VyLXRlc3QtMTIzIn0."
)


def invoke(prompt: str, session_id: str) -> str:
    body = json.dumps({"prompt": prompt}).encode()
    req = urllib.request.Request(
        BASE_URL,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {TEST_TOKEN}",
            "X-Amzn-Bedrock-AgentCore-Runtime-Session-Id": session_id,
        },
        method="POST",
    )
    chunks = []
    try:
        with urllib.request.urlopen(req) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8").rstrip("\n\r")
                if not line or not line.startswith("data: "):
                    continue
                try:
                    chunk = json.loads(line[len("data: "):])
                    if isinstance(chunk, str):
                        chunks.append(chunk)
                    elif isinstance(chunk, dict) and "error" in chunk:
                        return f"[error] {chunk.get('error', chunk)}"
                except json.JSONDecodeError:
                    pass
    except urllib.error.URLError as e:
        return f"[connection error] {e.reason} — is `agentcore dev` running?"
    return "".join(chunks)


def main():
    parser = argparse.ArgumentParser(description="Chat with ExpenseTracker agent")
    parser.add_argument(
        "--session", default=None,
        help="Session ID (default: random new session)"
    )
    args = parser.parse_args()

    session_id = args.session or f"chat-{uuid.uuid4().hex[:8]}"

    print(f"ExpenseTracker chat  |  session: {session_id}")
    print("Type your message and press Enter. Use 'exit' or Ctrl+C to quit.\n")

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            sys.exit(0)

        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit", "bye"}:
            print("Bye!")
            sys.exit(0)

        response = invoke(user_input, session_id)
        print(f"\nAgent: {response}\n")


if __name__ == "__main__":
    main()
