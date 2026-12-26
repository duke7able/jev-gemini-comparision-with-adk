"""Run the ADK multi-agent demo from the terminal."""
import asyncio
import sys

from google.adk.runners import InMemoryRunner
from google.genai import types

from jev_router.agent import root_agent

DEFAULT_MESSAGE = "What plans are suitable for a team of 20?"


async def main():
    message = " ".join(sys.argv[1:]) or DEFAULT_MESSAGE
    runner = InMemoryRunner(app_name="jev_router", agent=root_agent)
    session = await runner.session_service.create_session(
        app_name="jev_router", user_id="demo_user",
    )
    try:
        async for event in runner.run_async(
            user_id="demo_user",
            session_id=session.id,
            new_message=types.Content(
                role="user", parts=[types.Part.from_text(text=message)],
            ),
        ):
            if event.is_final_response() and event.content:
                final_text = "\n".join(p.text for p in event.content.parts or [] if p.text)
                if final_text:
                    print(f"\n[{event.author}]\n{final_text}")
    finally:
        await runner.close()


if __name__ == "__main__":
    asyncio.run(main())
