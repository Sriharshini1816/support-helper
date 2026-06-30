from mcp.server.fastmcp import FastMCP

mcp = FastMCP("support-helper-mcp")

# Mock knowledge base
KB_ARTICLES = {
    "refund": "Refund Policy: Customers can request a full refund within 30 days of purchase. The license key must not have been activated or used extensively. Refunds are processed back to the original payment method within 5-10 business days.",
    "password": "Password Reset: To reset your password, go to the login page, click 'Forgot Password', and enter your email address. You will receive a link to set a new password. If you do not receive the email, check your spam folder or contact security@supporthelper.dev.",
    "api": "API Key Generation: API keys can be managed in the developer portal under Settings -> API Credentials. Each account has a limit of 5 active keys. Ensure you store your keys securely. The API documentation is available at https://docs.supporthelper.dev/api.",
    "status": "System Status: All systems operational. Payment gateway is active, and database latency is within normal parameters (< 20ms)."
}

# Mock customer database
CUSTOMERS = {
    "alice@example.com": {
        "name": "Alice Smith",
        "tier": "Premium",
        "status": "Active",
        "recent_tickets": 1,
        "notes": "Interested in upgrading subscription next month."
    },
    "bob@example.com": {
        "name": "Bob Jones",
        "tier": "Basic",
        "status": "Active",
        "recent_tickets": 0,
        "notes": "No billing issues reported."
    },
    "charlie@example.com": {
        "name": "Charlie Brown",
        "tier": "Free",
        "status": "Inactive",
        "recent_tickets": 3,
        "notes": "Subscription was cancelled due to card expiration."
    }
}

@mcp.tool()
def search_knowledge_base(query: str) -> str:
    """Search the support knowledge base for official policies, FAQs, and integration guides.

    Args:
        query: The search term (e.g. 'refund', 'password', 'api', 'status').
    """
    query_lower = query.lower()
    matches = []
    for key, content in KB_ARTICLES.items():
        if key in query_lower:
            matches.append(content)
    
    if matches:
        return "\n\n".join(matches)
    return "No exact knowledge base articles found. General advice: Please consult the administrator or check https://docs.supporthelper.dev."

@mcp.tool()
def get_customer_details(email: str) -> str:
    """Retrieve details for a customer based on their email address, including tier, status, and recent tickets.

    Args:
        email: The customer's registered email address.
    """
    email_lower = email.lower().strip()
    if email_lower in CUSTOMERS:
        info = CUSTOMERS[email_lower]
        return (
            f"Customer Profile for {email_lower}:\n"
            f"- Name: {info['name']}\n"
            f"- Tier: {info['tier']}\n"
            f"- Status: {info['status']}\n"
            f"- Recent Tickets: {info['recent_tickets']}\n"
            f"- Notes: {info['notes']}"
        )
    return f"No customer record found for email: {email}"

@mcp.tool()
def check_system_status() -> str:
    """Check the operational status of support-helper server components and external integrations."""
    return (
        "System Health Report:\n"
        "- API Gateway: OPERATIONAL\n"
        "- Database Cluster: OPERATIONAL (Latency: 12ms)\n"
        "- Payment Gateway (Stripe): OPERATIONAL\n"
        "- Email Delivery Service (SendGrid): OPERATIONAL"
    )

if __name__ == "__main__":
    mcp.run(transport="stdio")
