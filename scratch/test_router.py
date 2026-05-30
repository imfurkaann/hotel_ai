import sys
import asyncio
sys.path.insert(0, r"c:\Users\imfurkaann\Documents\projects\hotel_ai")

from backend.agents.router_agent import RouterAgent

async def main():
    router = RouterAgent()
    result = await router.run({
        "message": "masaj yaptirmak istiorum fiyati ne kadar?",
        "has_image": False
    })
    print("Router Result:")
    print(result)

if __name__ == "__main__":
    asyncio.run(main())
