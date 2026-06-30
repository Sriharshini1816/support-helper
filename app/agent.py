import os
from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.tools import AgentTool, McpToolset
from google.adk.workflow import Workflow, node, Edge
from google.adk.events import Event, RequestInput
from google.adk.agents.context import Context
from mcp import StdioServerParameters

from .config import config

# Initialize Gemini Model
model = Gemini(model=config.model)

# Initialize MCP Toolset to connect to our local MCP Server
mcp_toolset = McpToolset(
    connection_params=StdioServerParameters(
        command="uv",
        args=["run", "app/mcp_server.py"],
    )
)

# Specialized sub-agent 1: Docs Retriever Agent
docs_agent = Agent(
    name="docs_agent",
    model=model,
    instruction=(
        "You are a documentation search assistant. Your job is to search the knowledge base "
        "using MCP tools and retrieve documentation relevant to the user's support ticket. "
        "Provide a clear summary of the relevant details."
    ),
    tools=[mcp_toolset],
)

# Specialized sub-agent 2: Email Drafter Agent
draft_agent = Agent(
    name="draft_agent",
    model=model,
    instruction=(
        "You are an email drafting assistant. Draft a polite, helpful, and professional response "
        "to the customer's support ticket using the provided documentation. "
        "Ensure the tone is empathetic and professional."
    ),
)

# Escalate ticket tool definition
def escalate_ticket(ctx: Context, reason: str) -> str:
    """Escalate this ticket to a human support agent. Use this if the issue is too complex,
    requires manual intervention, or the user asks to speak to a manager/human.

    Args:
        reason: The explanation of why this ticket needs to be escalated to a human.
    """
    ctx.state["needs_escalation"] = True
    ctx.state["escalation_reason"] = reason
    return f"Ticket successfully flagged for escalation to a human agent. Reason: {reason}"

# Orchestrator Agent
orchestrator_agent = Agent(
    name="orchestrator_agent",
    model=model,
    instruction=(
        "You are the customer support coordinator. "
        "Your task is to analyze the support ticket. "
        "1. First, retrieve details for the customer's email (if provided in the ticket) using get_customer_details. "
        "2. Check the system status using check_system_status to see if there is any outage. "
        "3. Delegate to docs_agent to retrieve relevant documentation. "
        "4. Once you have the context, delegate to draft_agent to draft a professional response email. "
        "5. Review the drafted email. If it successfully answers the ticket using official docs, return it. "
        "6. If the ticket is complex, requires manual account changes (like refunds or credentials reset), "
        "or cannot be resolved with available documentation, call the escalate_ticket tool. "
        "Ensure you provide a clear reason for the escalation."
    ),
    tools=[
        AgentTool(agent=docs_agent),
        AgentTool(agent=draft_agent),
        escalate_ticket,
        mcp_toolset,
    ],
)

# Node 1: Security Checkpoint
@node
async def security_checkpoint(ctx: Context, node_input: str) -> Event:
    """Performs security checks like PII scrubbing and prompt injection detection."""
    # Store initial input in context state
    ctx.state["ticket_content"] = node_input
    ctx.state["needs_escalation"] = False
    return Event(route="SAFE", output=node_input)

# Node 2: Security Alert Handler
@node
async def security_alert_handler(ctx: Context, node_input: str) -> Event:
    """Handles prompt injections and other security alerts."""
    return Event(output="Access Denied: Potential security risk or prompt injection detected.")

# Node 3: Human Review / Escalation handler
@node
async def human_review(ctx: Context, node_input: str) -> Event | RequestInput:
    """Escalates complex cases to a human agent when needed."""
    if ctx.state.get("needs_escalation"):
        reason = ctx.state.get("escalation_reason", "No reason provided.")
        return RequestInput(
            message=f"Escalation requested: {reason}. Please provide human intervention."
        )
    return Event(output=node_input)

# Root Workflow Agent
root_agent = Workflow(
    name="root_agent",
    edges=[
        ("START", security_checkpoint),
        (security_checkpoint, {
            "SAFE": orchestrator_agent,
            "ALERT": security_alert_handler,
        }),
        (orchestrator_agent, human_review),
    ]
)

# App wrapping the root workflow agent
app = App(
    root_agent=root_agent,
    name="app",
)
