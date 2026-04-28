import asyncio
import os
import sys

# Add current directory to path
sys.path.append(os.getcwd())

from agents.orchestrator import run_agent

async def test():
    query = "test"
    print(f"Running agent with query: {query}")
    try:
        # Set a timeout for the entire run
        result = await asyncio.wait_for(run_agent(query), timeout=180.0)
        print("Success!")
        print(f"Answer: {result['answer']}")
    except asyncio.TimeoutError:
        print("Error: Orchestrator timed out after 180s")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(test())
