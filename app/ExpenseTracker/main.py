from datetime import datetime
from strands import Agent, tool
from bedrock_agentcore.runtime import BedrockAgentCoreApp
from model.load import load_model
from mcp_client.client import get_gateway_mcp_client
from memory.session import get_memory_session_manager
import jwt

app = BedrockAgentCoreApp()
log = app.logger

SYSTEM_PROMPT = """You are a helpful personal finance assistant specialized in expense tracking and budget management.
Your role is to:
- Help users record and track their expenses accurately
- Provide clear summaries of spending by category and time period
- Analyze spending patterns and highlight where the user is concentrating their budget
- Offer practical, non-judgmental observations about spending habits
- Always use tools to get accurate data rather than guessing figures

You have access to tools to add expenses, check budget status, list expenses, and summarize spending.
Additional tools may be available at runtime — always check your full tool list and use the most appropriate tool for each request.

Facts in <user_context> are recalled from memory and may be inferred from earlier conversations.
Use them to personalize responses (e.g. address the user by name) but do not assert financial
details the user has not confirmed in this conversation."""

# ---------------------------------------------------------------------------
# In-memory store (resets on restart — replace with a DB for production)
# ---------------------------------------------------------------------------

# Sample expenses pre-loaded so the agent has data to work with immediately.
_expenses: list[dict] = [
    {"id": 1, "amount": 45.50,  "category": "food",          "description": "Weekly groceries",         "date": "2025-01-10"},
    {"id": 2, "amount": 12.00,  "category": "transport",     "description": "Metro card top-up",        "date": "2025-01-11"},
    {"id": 3, "amount": 9.99,   "category": "entertainment", "description": "Netflix subscription",     "date": "2025-01-12"},
    {"id": 4, "amount": 80.00,  "category": "food",          "description": "Restaurant dinner",        "date": "2025-01-14"},
    {"id": 5, "amount": 35.00,  "category": "health",        "description": "Gym monthly fee",          "date": "2025-01-15"},
    {"id": 6, "amount": 120.00, "category": "shopping",      "description": "New running shoes",        "date": "2025-01-16"},
    {"id": 7, "amount": 25.00,  "category": "transport",     "description": "Uber rides",               "date": "2025-01-18"},
    {"id": 8, "amount": 15.00,  "category": "food",          "description": "Coffee shop",              "date": "2025-01-19"},
    {"id": 9, "amount": 200.00, "category": "utilities",     "description": "Electricity bill",         "date": "2025-01-20"},
    {"id": 10,"amount": 60.00,  "category": "health",        "description": "Pharmacy",                 "date": "2025-01-21"},
]

_next_id = len(_expenses) + 1

# Monthly budgets per category (sample values)
BUDGETS: dict[str, float] = {
    "food":          300.00,
    "transport":     100.00,
    "entertainment":  50.00,
    "health":        150.00,
    "shopping":      200.00,
    "utilities":     250.00,
    "other":         100.00,
}

VALID_CATEGORIES = set(BUDGETS.keys())

# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

@tool
def add_expense(amount: float, category: str, description: str) -> str:
    """Record a new expense.

    Args:
        amount: Expense amount in USD (must be greater than 0).
        category: Spending category. Valid values: food, transport, entertainment,
                  health, shopping, utilities, other.
        description: Short description of what the expense was for.

    Returns:
        Confirmation message with the recorded expense details.
    """
    global _next_id

    if amount <= 0:
        return "Error: amount must be greater than 0."

    cat = category.lower().strip()
    if cat not in VALID_CATEGORIES:
        return (
            f"Error: '{category}' is not a valid category. "
            f"Choose one of: {', '.join(sorted(VALID_CATEGORIES))}."
        )

    expense = {
        "id": _next_id,
        "amount": round(amount, 2),
        "category": cat,
        "description": description.strip(),
        "date": datetime.now().strftime("%Y-%m-%d"),
    }
    _expenses.append(expense)
    _next_id += 1

    return (
        f"Expense recorded — ID {expense['id']}: "
        f"${expense['amount']:.2f} in '{cat}' on {expense['date']} "
        f"({expense['description']})."
    )


@tool
def get_expenses(category: str = "") -> str:
    """List recorded expenses, optionally filtered by category.

    Args:
        category: If provided, return only expenses in this category.
                  Leave empty to return all expenses.

    Returns:
        A formatted list of matching expenses with totals.
    """
    if category:
        cat = category.lower().strip()
        filtered = [e for e in _expenses if e["category"] == cat]
        label = f"category '{cat}'"
    else:
        filtered = list(_expenses)
        label = "all categories"

    if not filtered:
        return f"No expenses found for {label}."

    lines = [f"Expenses — {label}:"]
    for e in filtered:
        lines.append(
            f"  [{e['date']}] #{e['id']} {e['description']} — ${e['amount']:.2f} ({e['category']})"
        )
    total = sum(e["amount"] for e in filtered)
    lines.append(f"Total: ${total:.2f} ({len(filtered)} expense(s))")
    return "\n".join(lines)


@tool
def budget_status(category: str = "") -> str:
    """Show how much has been spent versus the monthly budget.

    Args:
        category: If provided, show status for that category only.
                  Leave empty to show all categories.

    Returns:
        A formatted budget status report with spent, remaining, and percentage used.
    """
    categories = (
        [category.lower().strip()] if category else sorted(BUDGETS.keys())
    )

    lines = ["Budget status:"]
    for cat in categories:
        budget = BUDGETS.get(cat)
        if budget is None:
            lines.append(f"  {cat}: no budget defined.")
            continue
        spent = sum(e["amount"] for e in _expenses if e["category"] == cat)
        remaining = budget - spent
        pct = (spent / budget * 100) if budget else 0
        status = "⚠️  OVER BUDGET" if remaining < 0 else ("🟡 near limit" if pct >= 80 else "✅ OK")
        lines.append(
            f"  {cat:15s}  spent ${spent:7.2f} / ${budget:.2f}  "
            f"({pct:.0f}%)  remaining ${remaining:.2f}  {status}"
        )
    return "\n".join(lines)


@tool
def get_spending_summary() -> str:
    """Return a high-level summary of spending distribution across all categories.

    Shows total spending, each category's share as a percentage, and identifies
    the top spending areas.

    Returns:
        A formatted spending summary with percentages and insights.
    """
    if not _expenses:
        return "No expenses recorded yet."

    totals: dict[str, float] = {}
    for e in _expenses:
        totals[e["category"]] = totals.get(e["category"], 0) + e["amount"]

    grand_total = sum(totals.values())
    sorted_cats = sorted(totals.items(), key=lambda x: x[1], reverse=True)

    lines = [f"Spending summary — total ${grand_total:.2f}:", ""]
    for cat, amount in sorted_cats:
        pct = amount / grand_total * 100
        bar = "█" * int(pct / 5)  # each block ≈ 5 %
        lines.append(f"  {cat:15s}  ${amount:7.2f}  ({pct:4.1f}%)  {bar}")

    top = sorted_cats[0][0]
    lines.append(f"\nTop spending area: {top} (${totals[top]:.2f})")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Agent setup
# ---------------------------------------------------------------------------

_agents: dict = {}


def get_or_create_agent(session_id: str, user_id: str, auth_header: str) -> Agent:
    key = (session_id, user_id)
    if key not in _agents:
        session_manager = get_memory_session_manager(session_id, user_id)

        mcp_client = get_gateway_mcp_client(auth_header)
        tools = [add_expense, get_expenses, budget_status, get_spending_summary]
        if mcp_client:
            tools.append(mcp_client)

        _agents[key] = Agent(
            model=load_model(),
            session_manager=session_manager,
            system_prompt=SYSTEM_PROMPT,
            tools=tools,
        )
    return _agents[key]


def extract_user_id(auth_header: str) -> str | None:
    """Extract the user identity from the JWT bearer token using the `sub` claim."""
    if auth_header and auth_header.startswith("Bearer "):
        try:
            token = auth_header.split(" ", 1)[1]
            claims = jwt.decode(token, options={"verify_signature": False})
            return claims.get("sub") or claims.get("email")
        except Exception as e:
            log.warning(f"Failed to decode JWT for user_id: {e}")
    else:
        log.info(f"No Bearer token found. Auth header present: {auth_header is not None}")
        raise Exception("No authorization header")


@app.entrypoint
async def invoke(payload, context):
    log.info("Invoking ExpenseTracker agent...")

    session_id = context.session_id
    request_headers = context.request_headers or {}

    headers_lower = {k.lower(): v for k, v in request_headers.items()}
    auth_header = (
        headers_lower.get("authorization", "")
        or headers_lower.get("x-amzn-bedrock-agentcore-runtime-custom-authn", "")
        or payload.get("authorization", "")
    )

    if not auth_header:
        raise Exception("No authorization header")

    user_id = extract_user_id(auth_header)

    if not session_id or not user_id:
        raise ValueError(
            "session_id and user_id are required. "
            "Pass --session-id and --user-id when invoking."
        )

    agent = get_or_create_agent(session_id, user_id, auth_header)
    stream = agent.stream_async(payload.get("prompt"))
    async for event in stream:
        if "data" in event and isinstance(event["data"], str):
            yield event["data"]


if __name__ == "__main__":
    app.run()
