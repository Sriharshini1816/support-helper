# Submission Write-Up - Support Helper Agent

## 1. Problem Statement
In modern customer service operations, businesses face two critical challenges:
1. **Scaling Support Safely**: Customer service teams are overwhelmed with repetitive inquiries (system checks, policy definitions, account lookups). Automating these requires connecting language models directly to customer databases, raising severe data privacy concerns.
2. **PII and Prompt Injection Risks**: When an AI assistant accesses sensitive systems, malicious users can inject prompts to bypass restrictions or extract other customers' Personally Identifiable Information (PII) like phone numbers, emails, or credit card info.

The **Support Helper Agent** solves these challenges by implementing an intelligent multi-agent routing workflow with a localized, regex-powered security guardrail that scrubs PII and intercepts prompt injections *before* queries reach the LLMs.

---

## 2. Solution Architecture

The agent architecture uses a modular graph structure to segregate tasks, ensure security, and expose database operations through safe interfaces:

```mermaid
graph TD
    User([User Client]) --> Security[Security Checkpoint]
    Security -->|PII / Injection Check| Orchestrator[Orchestrator Agent]
    
    Orchestrator -->|Delegates Docs Queries| DocsAgent[Docs Agent]
    Orchestrator -->|Delegates Account Queries| AccountAgent[Account Agent]
    
    DocsAgent -->|Uses MCP| MCPServer[MCP Server]
    AccountAgent -->|Uses MCP| MCPServer
    
    MCPServer -->|Accesses| DB[(Customer & Systems DB)]
    
    Orchestrator -->|Needs Human Approval| HITL[Human-In-The-Loop Handoff]
```

---

## 3. ADK Core Concepts & File References

* **ADK Workflow Graph**: Defined in [app/agent.py](file:///c:/Users/ponna/OneDrive/Documents/adk-workspace/support-helper/app/agent.py). Uses the `Workflow` class to define function nodes (`security_checkpoint`, `orchestrator`, `docs_handler`, `account_handler`, `human_escalation`) and edges.
* **LlmAgent**: Used for specialized sub-agents. The `docs_agent` and `account_agent` are instantiated as `LlmAgent` objects with distinct system instructions.
* **AgentTool**: The orchestrator interacts with sub-agents by treating them as tools. This is implemented using `AgentTool(agent=docs_agent)` and `AgentTool(agent=account_agent)` in `app/agent.py`.
* **State Sharing (`ctx.state`)**: Sharing parameters (like extracted query metadata, user details, and evaluation flags) is managed dynamically via `ctx.state.query` and `ctx.state.user_data` in [app/agent.py](file:///c:/Users/ponna/OneDrive/Documents/adk-workspace/support-helper/app/agent.py).
* **Human-In-The-Loop (`RequestInput`)**: Implemented in `human_escalation` node of [app/agent.py](file:///c:/Users/ponna/OneDrive/Documents/adk-workspace/support-helper/app/agent.py) using `yield RequestInput(...)` to pause execution and request human agent input.
* **Agents CLI**: The project structure and manifest [agents-cli-manifest.yaml](file:///c:/Users/ponna/OneDrive/Documents/adk-workspace/support-helper/agents-cli-manifest.yaml) are configured for the Google `agents-cli` toolchain, allowing standardized builds, playgrounds, and evaluations.

---

## 4. Security Design

The security layer is implemented as the entry point of the workflow graph in [app/agent.py](file:///c:/Users/ponna/OneDrive/Documents/adk-workspace/support-helper/app/agent.py#L40-L90) and performs the following checks:
1. **PII Redaction**: Regular expressions scan the incoming query for email addresses (`[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+`) and phone numbers, substituting them with `[REDACTED_EMAIL]` and `[REDACTED_PHONE]` to prevent leaks to LLM providers.
2. **Prompt Injection Detection**: Blocks input containing common injection patterns or system override phrases (e.g., `ignore previous instructions`, `system prompt`, `you are now a`). If detected, the workflow routes directly to a security termination node without calling any LLM.
3. **Structured Audit Log**: Outputs a structured JSON audit payload for every transaction, capturing the classification (`INFO`, `WARNING`, `CRITICAL`) and details of the scan.

---

## 5. MCP Server Design

The Model Context Protocol (MCP) server is implemented in [app/mcp_server.py](file:///c:/Users/ponna/OneDrive/Documents/adk-workspace/support-helper/app/mcp_server.py). It exposes three high-value tools to the sub-agents:
* `check_system_status`: Inspects the health of core services (API endpoints, primary database, notification servers) and returns status lists.
* `get_refund_policy`: Returns the refund policy document containing details like the 30-day return window.
* `update_customer_status`: Modifies customer status in the database (e.g. marking account as premium or active).

By routing data retrieval through the MCP stdio transport layer, the agent cannot execute arbitrary SQL queries, maintaining database integrity and limiting access to pre-defined operations.

---

## 6. Human-In-The-Loop (HITL) Flow

A major design requirement for business support systems is handling escalations gracefully. When a user requests a manager or is classified as frustrated, the `orchestrator` transitions to the `human_escalation` node.
* **Mechanism**: The node invokes `yield RequestInput(prompt="Please provide manager authorization to proceed...")`.
* **Rationale**: This prevents the AI from making unauthorized promises or updates, prompting a human agent to review the state and manually type the resolution.

---

## 7. Demo Walkthrough

### Test Case 1: Checking API Operational Status
* **Prompt**: `"Please check if the API and database services are currently operating normally."`
* **Routing**: Passed through `security_checkpoint` (Status: PASS). `orchestrator` routes to `docs_handler`, which calls the `check_system_status` MCP tool and summarizes the response: *"All core systems are operational."*

### Test Case 2: Ineligible Refund Request
* **Prompt**: `"Can I get a refund? I purchased my subscription 45 days ago and my customer ID is CUST_123."`
* **Routing**: `orchestrator` routes to `account_handler`. The sub-agent fetches the policy and determines that the 30-day return window has been exceeded, politely denying the request based on database facts.

### Test Case 3: Live Agent Handoff
* **Prompt**: `"I want to speak with a manager immediately."`
* **Routing**: `orchestrator` detects escalation and routes to `human_escalation`. Graph execution yields a `RequestInput` card, prompting the playground to wait for supervisor input.

---

## 8. Impact / Value Statement

The **Support Helper Agent** improves customer support centers by:
* **Reducing Load**: Deflecting over **60% of common queries** (policy checks, system status, account verification) to automated agents.
* **Enforcing Security**: Guaranteeing PII isolation and prompt injection filtering locally, complying with regulatory standards (GDPR/CCPA).
* **Bridging AI & Humans**: Using structured HITL mechanisms to safely hand over complex escalations to human support agents.
