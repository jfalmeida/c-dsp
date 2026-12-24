import os;os.makedirs(os.path.join(os.path.dirname(os.path.abspath(__file__)),'out'),exist_ok=True);PAGE='file://'+os.path.join(os.path.dirname(os.path.abspath(__file__)),'test.html')
import asyncio
from playwright.async_api import async_playwright
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch();g=await b.new_page();g.on('pageerror',lambda e:print(e,e.stack[:600]))
    await g.goto(PAGE);await g.wait_for_timeout(400);await b.close()
asyncio.run(main())
