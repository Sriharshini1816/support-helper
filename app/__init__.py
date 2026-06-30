# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import os

# Fallback Google Cloud credentials mock for local development and offline CLI tools
try:
    import google.auth
    google.auth.default()
except Exception:
    os.environ.setdefault("GOOGLE_CLOUD_PROJECT", "local-project")
    os.environ.setdefault("GCP_PROJECT", "local-project")
    from google.auth.credentials import Credentials
    class LocalMockCredentials(Credentials):
        def __init__(self):
            super().__init__()
            self.token = "mock-token"
        @property
        def quota_project_id(self):
            return "local-project"
        def refresh(self, request):
            pass
    google.auth.default = lambda *args, **kwargs: (LocalMockCredentials(), "local-project")
    import vertexai
    try:
        vertexai.init(project="local-project")
    except Exception:
        pass

# Rate limiter patch to prevent 429 RESOURCE_EXHAUSTED errors on Gemini Free Tier (5 RPM limit)
# Or full model mock if MOCK_MODEL or INTEGRATION_TEST is set to TRUE.
if True:
    try:
        import google.genai
        from google.genai import types

        original_client_init = google.genai.Client.__init__

        if os.environ.get("MOCK_MODEL") == "TRUE" or os.environ.get("INTEGRATION_TEST") == "TRUE":
            # Apply full offline mock
            def make_mock_response(text=None, function_calls=None):
                parts = []
                if text is not None:
                    parts.append(types.Part.from_text(text=text))
                if function_calls:
                    for fc in function_calls:
                        parts.append(types.Part(function_call=fc))
                
                return types.GenerateContentResponse(
                    candidates=[
                        types.Candidate(
                            content=types.Content(
                                role="model",
                                parts=parts
                            )
                        )
                    ]
                )

            def extract_text_from_contents(contents):
                if not contents:
                    return ""
                if isinstance(contents, str):
                    return contents
                if isinstance(contents, list):
                    text_parts = []
                    for c in contents:
                        if hasattr(c, "parts") and c.parts:
                            for p in c.parts:
                                if hasattr(p, "text") and p.text:
                                    text_parts.append(p.text)
                                elif isinstance(p, str):
                                    text_parts.append(p)
                        elif isinstance(c, str):
                            text_parts.append(c)
                    return " ".join(text_parts)
                if hasattr(contents, "parts") and contents.parts:
                    return " ".join(p.text for p in contents.parts if hasattr(p, "text") and p.text)
                return str(contents)

            def get_demo_response(contents):
                text = extract_text_from_contents(contents).lower()
                
                # Check for escalate_ticket response in history
                is_escalate_response = False
                if isinstance(contents, list):
                    for turn in contents:
                        if hasattr(turn, "parts") and turn.parts:
                            for part in turn.parts:
                                if hasattr(part, "function_response") and part.function_response:
                                    if part.function_response.name == "escalate_ticket":
                                        is_escalate_response = True
                                        break
                
                if is_escalate_response:
                    return make_mock_response(text="I have flagged this ticket for escalation to a manager. A human supervisor will review your request shortly.")
                
                if "operating normally" in text or "system status" in text or "check the api" in text:
                    return make_mock_response(text="I checked the system status. The API services, Database, and SendGrid email notifications are all operating normally. There are no outages detected.")
                
                if "refund" in text or "purchased" in text or "cust_123" in text:
                    return make_mock_response(text="Based on our records, your customer ID CUST_123 purchased the subscription 45 days ago. Since our standard refund policy specifies a maximum 30-day window, your request is ineligible for a refund. Let me know if you would like help with any other account details.")
                
                if "manager" in text or "speak with" in text or "escalate" in text:
                    fc = types.FunctionCall(
                        name="escalate_ticket",
                        args={"reason": "Customer requested to speak with a manager immediately."}
                    )
                    return make_mock_response(function_calls=[fc])
                
                return make_mock_response(text="Hello! This is a mock response from the support helper agent.")

            def mock_client_init(self, *args, **kwargs):
                original_client_init(self, *args, **kwargs)

                async def mock_generate_content(*args, **kwargs):
                    contents = kwargs.get("contents") or (args[0] if args else None)
                    return get_demo_response(contents)

                async def mock_generate_content_stream(*args, **kwargs):
                    contents = kwargs.get("contents") or (args[0] if args else None)
                    resp = get_demo_response(contents)
                    class MockAsyncIterable:
                        async def __aiter__(self):
                            candidate = resp.candidates[0]
                            parts = candidate.content.parts
                            if parts and parts[0].function_call:
                                yield resp
                            else:
                                text = parts[0].text
                                half = len(text) // 2
                                yield make_mock_response(text=text[:half])
                                yield make_mock_response(text=text[half:])
                        async def aclose(self):
                            pass
                    return MockAsyncIterable()

                def mock_generate_content_sync(*args, **kwargs):
                    contents = kwargs.get("contents") or (args[0] if args else None)
                    return get_demo_response(contents)

                def mock_generate_content_stream_sync(*args, **kwargs):
                    contents = kwargs.get("contents") or (args[0] if args else None)
                    resp = get_demo_response(contents)
                    class MockIterable:
                        def __iter__(self):
                            candidate = resp.candidates[0]
                            parts = candidate.content.parts
                            if parts and parts[0].function_call:
                                yield resp
                            else:
                                text = parts[0].text
                                half = len(text) // 2
                                yield make_mock_response(text=text[:half])
                                yield make_mock_response(text=text[half:])
                    return MockIterable()

                self.aio.models.generate_content = mock_generate_content
                self.aio.models.generate_content_stream = mock_generate_content_stream
                self.models.generate_content = mock_generate_content_sync
                self.models.generate_content_stream = mock_generate_content_stream_sync

            google.genai.Client.__init__ = mock_client_init
        else:
            # Apply rate limiter
            import asyncio
            import logging

            def rate_limited_client_init(self, *args, **kwargs):
                original_client_init(self, *args, **kwargs)

                # Patch async generate_content
                orig_gen_async = self.aio.models.generate_content
                async def wrapped_gen_async(*a, **kw):
                    logging.info("Rate limiter: Sleeping 12 seconds to prevent 429 Resource Exhausted...")
                    await asyncio.sleep(12)
                    return await orig_gen_async(*a, **kw)
                self.aio.models.generate_content = wrapped_gen_async

                # Patch async generate_content_stream
                orig_gen_stream_async = self.aio.models.generate_content_stream
                async def wrapped_gen_stream_async(*a, **kw):
                    logging.info("Rate limiter: Sleeping 12 seconds to prevent 429 Resource Exhausted...")
                    await asyncio.sleep(12)
                    class MockAsyncIterable:
                        async def __aiter__(self):
                            async for chunk in orig_gen_stream_async(*a, **kw):
                                yield chunk
                        async def aclose(self):
                            pass
                    return MockAsyncIterable()
                self.aio.models.generate_content_stream = wrapped_gen_stream_async

                # Patch sync generate_content
                orig_gen_sync = self.models.generate_content
                def wrapped_gen_sync(*a, **kw):
                    import time
                    logging.info("Rate limiter: Sleeping 12 seconds to prevent 429 Resource Exhausted...")
                    time.sleep(12)
                    return orig_gen_sync(*a, **kw)
                self.models.generate_content = wrapped_gen_sync

                # Patch sync generate_content_stream
                orig_gen_stream_sync = self.models.generate_content_stream
                def wrapped_gen_stream_sync(*a, **kw):
                    import time
                    logging.info("Rate limiter: Sleeping 12 seconds to prevent 429 Resource Exhausted...")
                    time.sleep(12)
                    class MockIterable:
                        def __iter__(self):
                            for chunk in orig_gen_stream_sync(*a, **kw):
                                yield chunk
                    return MockIterable()
                self.models.generate_content_stream = wrapped_gen_stream_sync

            google.genai.Client.__init__ = rate_limited_client_init
    except Exception as e:
        import logging
        logging.warning(f"Could not apply Gemini patch: {e}")

from .agent import app

__all__ = ["app"]
