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

import contextlib
import os
from collections.abc import AsyncIterator

import google.auth
from a2a.server.tasks import InMemoryTaskStore
from dotenv import load_dotenv
from fastapi import FastAPI
from google.adk.cli.fast_api import get_fast_api_app
from google.adk.runners import Runner
from google.cloud import logging as google_cloud_logging

from app.app_utils import services
from app.app_utils.a2a import attach_a2a_routes
from app.app_utils.reasoning_engine_adapter import (
    attach_reasoning_engine_routes,
)
from app.app_utils.telemetry import (
    setup_agent_engine_telemetry,
    setup_telemetry,
)
from app.app_utils.typing import Feedback

load_dotenv()
setup_telemetry()

# In local integration tests or environments without GCP auth, bypass Vertex AI telemetry
is_integration_test = os.getenv("INTEGRATION_TEST") == "TRUE"
if is_integration_test:
    os.environ["GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY"] = "false"
    os.environ.setdefault("GOOGLE_CLOUD_PROJECT", "local-project")
    os.environ.setdefault("GCP_PROJECT", "local-project")
    import google.auth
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

    # Mock google.genai.Client to run integration tests offline without credentials
    import google.genai
    from google.genai import types

    def make_mock_response(text="Hello! This is a mock response from the support helper agent."):
        return types.GenerateContentResponse(
            candidates=[
                types.Candidate(
                    content=types.Content(
                        role="model",
                        parts=[types.Part.from_text(text=text)]
                    )
                )
            ]
        )

    original_client_init = google.genai.Client.__init__
    def mock_client_init(self, *args, **kwargs):
        original_client_init(self, *args, **kwargs)

        async def mock_generate_content(*args, **kwargs):
            return make_mock_response()

        async def mock_generate_content_stream(*args, **kwargs):
            class MockAsyncIterable:
                async def __aiter__(self):
                    yield make_mock_response("Hello! This is a mock ")
                    yield make_mock_response("response stream from the support helper agent.")
                async def aclose(self):
                    pass
            return MockAsyncIterable()

        def mock_generate_content_sync(*args, **kwargs):
            return make_mock_response()

        def mock_generate_content_stream_sync(*args, **kwargs):
            class MockIterable:
                def __iter__(self):
                    yield make_mock_response("Hello! This is a mock ")
                    yield make_mock_response("response stream from the support helper agent.")
            return MockIterable()

        self.aio.models.generate_content = mock_generate_content
        self.aio.models.generate_content_stream = mock_generate_content_stream
        self.models.generate_content = mock_generate_content_sync
        self.models.generate_content_stream = mock_generate_content_stream_sync

    google.genai.Client.__init__ = mock_client_init

# Must run before get_fast_api_app to set the tracer provider resource.
if os.getenv("GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY", "").lower() in ("true", "1"):
    try:
        setup_agent_engine_telemetry()
    except Exception as e:
        import logging
        logging.warning(f"Failed to setup agent engine telemetry: {e}")

try:
    if is_integration_test:
        raise ValueError("Forcing mock logger fallback for integration tests.")
    _, project_id = google.auth.default()
    logging_client = google_cloud_logging.Client()
    logger = logging_client.logger(__name__)
except Exception as e:
    import logging
    # Set up a mock logger or fallback standard logger for local development
    project_id = "local-project"
    import vertexai
    vertexai.init(project=project_id)
    class LocalMockLogger:
        def log_struct(self, data, severity="INFO"):
            logging.info(f"LocalMockLogger [{severity}]: {data}")
    logger = LocalMockLogger()
    logging.warning(f"Google Cloud credentials not found. Falling back to local logging. Details: {e}")

allow_origins = (
    os.getenv("ALLOW_ORIGINS", "").split(",") if os.getenv("ALLOW_ORIGINS") else None
)

AGENT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Runner for the A2A path, sharing the same session/artifact services as the
    # adk_api and reasoning_engine paths (see services.py). Imported here so the
    # agent is built after env/telemetry setup.
    from app.agent import app as adk_app
    from app.agent import root_agent

    runner = Runner(
        app=adk_app,
        session_service=services.get_session_service(),
        artifact_service=services.get_artifact_service(),
        auto_create_session=True,
    )
    # Shared by the A2A path and the reasoning_engine adapter routes.
    app.state.runner = runner
    app.state.agent_app_name = adk_app.name
    await attach_a2a_routes(
        app,
        agent=root_agent,
        runner=runner,
        task_store=InMemoryTaskStore(),
        rpc_path=f"/a2a/{adk_app.name}",
    )
    yield


app: FastAPI = get_fast_api_app(
    agents_dir=AGENT_DIR,
    web=True,
    artifact_service_uri=services.ARTIFACT_SERVICE_URI,
    allow_origins=allow_origins,
    session_service_uri=services.SESSION_SERVICE_URI,
    otel_to_cloud=False,
    lifespan=lifespan,
)
app.title = "support-helper"
app.description = "API for interacting with the Agent support-helper"


# Proxy routes so the Vertex AI Console Playground (reasoning_engine SDK) can
# talk to this agent alongside the native adk_api routes.
attach_reasoning_engine_routes(app)


@app.post("/feedback")
def collect_feedback(feedback: Feedback) -> dict[str, str]:
    """Collect and log feedback.

    Args:
        feedback: The feedback data to log

    Returns:
        Success message
    """
    logger.log_struct(feedback.model_dump(), severity="INFO")
    return {"status": "success"}


# Main execution
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
