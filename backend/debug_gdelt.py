import asyncio
from app.services.signals.news import fetch_news

async def main():
    result = await fetch_news("INNSA", "Nhava Sheva")
    print(result)

asyncio.run(main())