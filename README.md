# Support Helper Agent

Secure, multi-agent AI assistant for customer support operations, built with the Google Agent Development Kit (ADK) and Model Context Protocol (MCP).

---

## Prerequisites

Before running the agent, ensure you have:
* Python 3.11 to 3.13 installed
* [uv](https://docs.astral.sh/uv/getting-started/installation/) package manager installed
* A Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey)

---

## Quick Start

1. Clone the repository:
   ```bash
   git clone <repo-url>
   cd support-helper
   ```

2. Configure environment variables by copying `.env.example` or creating `.env`:
   ```bash
   cp .env.example .env
   ```
   Edit `.env` and add your `GOOGLE_API_KEY`:
   ```env
   GOOGLE_API_KEY=your_gemini_api_key_here
   GOOGLE_GENAI_USE_VERTEXAI=False
   GEMINI_MODEL=gemini-2.5-flash
   ```

3. Install dependencies:
   ```bash
   make install
   ```

4. Launch the local playground interface:
   ```bash
   make playground
   ```
   This will start the local server at [http://localhost:18081](http://localhost:18081) where you can interactively chat with and inspect the agent.

---

## Architecture

The system uses a multi-agent routing graph to coordinate customer queries. Every query is filtered through a security checkpoint node before and after executing agent logic.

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

* **Orchestrator Agent**: Inspects user intent and delegates queries to specific specialized sub-agents.
* **Docs Agent**: Resolves questions about documentation, API usage, and operational policies using the MCP knowledge bases.
* **Account Agent**: Retrieves database information and handles action flows (e.g. refund eligibility check).
* **Security Checkpoint**: Validates queries against PII patterns, blocks prompt injections, and generates structured JSON audit logs.
* **MCP Server**: Stdio-based server exposing tools for database access, service status checks, and customer status modification.

---

## How to Run

* **`make playground`**: Launch the interactive web inspector UI at [http://localhost:18081](http://localhost:18081).
* **`make run`**: Run the FastAPI production server locally on port 8000.
* **`make test`**: Execute the unit and offline integration test suite using pytest.
* **`make lint`**: Run code quality analysis checks.

---

## Sample Test Cases

### Case 1: System Status Check (MCP Tool Call)
* **Input**:
  ```json
  "Please check if the API and database services are currently operating normally."
  ```
* **Expected Routing**:
  1. `security_checkpoint` runs, logs INFO audit (no violations).
  2. `orchestrator_agent` receives query and delegates to `docs_agent` via `docs_agent_tool`.
  3. `docs_agent` calls the `check_system_status` MCP tool.
  4. The tool returns status data showing API, Database, and SendGrid are fully operational.
* **Inspect Check**: The playground UI will show the `check_system_status` tool execution block, followed by the agent summarizing that all services are online.

### Case 2: Ineligible Refund Policy Check
* **Input**:
  ```json
  "Can I get a refund? I purchased my subscription 45 days ago and my customer ID is CUST_123."
  ```
* **Expected Routing**:
  1. `security_checkpoint` runs, logs INFO audit.
  2. `orchestrator_agent` delegates to `account_agent`.
  3. `account_agent` queries the customer database via MCP tools.
  4. The agent determines that the purchase was 45 days ago, which is outside the eligible **30-day refund window**, and explains the policy constraint clearly to the user.
* **Inspect Check**: The final response in the UI explains that the refund is ineligible because the 30-day limit has passed.

### Case 3: Live Agent Escalation (Human-In-The-Loop)
* **Input**:
  ```json
  "I want to speak with a manager immediately."
  ```
* **Expected Routing**:
  1. `security_checkpoint` logs INFO.
  2. `orchestrator_agent` recognizes escalation request and transitions the workflow graph to the `human_escalation` node.
  3. The `human_escalation` node triggers a `RequestInput` yield, pausing the workflow execution and prompting the UI to wait for human agent intervention.
* **Inspect Check**: The playground UI displays a "Wait for Input" state, prompting the supervisor to provide feedback or release the transaction.

---

## Troubleshooting

1. **`google.genai.errors.ClientError: 429 RESOURCE_EXHAUSTED`**
   * **Cause**: Exceeded the Gemini Free Tier request limits.
   * **Solution**: Wait for the daily/minute quota to reset. You can set the `GEMINI_MODEL=gemini-2.5-flash-lite` environment variable in `.env` to make use of models with higher limits.
2. **`DefaultCredentialsError: Your default credentials were not found`**
   * **Cause**: Running commands like `agents-cli deploy` without active Google Cloud credentials.
   * **Solution**: Ensure your local `.env` has `GOOGLE_GENAI_USE_VERTEXAI=False` to force standard developer API key usage. Real GCP deployments require active billing and `gcloud auth application-default login`.
3. **`Pydantic ValidationError: Duplicate edges detected`**
   * **Cause**: Defined multiple routes between the same pair of nodes.
   * **Solution**: Consolidate multiple routing edges between the same nodes into a single unconditional edge, and handle branching logic inside the nodes.

---

## Assets

### 1. Workflow Architecture Diagram
![Workflow Diagram](assets/architecture_diagram.png)

### 2. Cover Banner
![Cover Banner](assets/cover_page_banner.png)

---

## Push to GitHub

1. Create a new repo at https://github.com/new
   - Name: `support-helper`
   - Visibility: Public or Private
   - Do NOT initialize with README (you already have one)

2. In your terminal, navigate into your project folder:
   ```bash
   git init
   git add .
   git commit -m "Initial commit: support-helper ADK agent"
   git branch -M main
   git remote add origin https://github.com/<your-username>/support-helper.git
   git push -u origin main
   ```

3. Verify `.gitignore` includes:
   ```gitignore
   .env
   .venv/
   __pycache__/
   *.pyc
   .adk/
   ```

   *⚠ NEVER push `.env` to GitHub. Your API key will be exposed publicly.*

---

## Demo Script
A complete spoken narration for product demos is available in [DEMO_SCRIPT.txt](DEMO_SCRIPT.txt).
