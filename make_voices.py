import asyncio
import os
import time
import edge_tts
import pygame

os.makedirs("audio", exist_ok=True)

VOICE = "hi-IN-SwaraNeural"
LINES = {
    "no-helmet": "सावधान! कृपया हेलमेट पहनें।",
    "no-vest": "सावधान! कृपया सेफ्टी वेस्ट पहनें।",
}

async def main():
    for name, text in LINES.items():
        await edge_tts.Communicate(text, VOICE).save(f"audio/{name}.mp3")
        print("bana:", name)

asyncio.run(main())

# test: helmet wali awaaz bajao
pygame.mixer.init()
pygame.mixer.music.load("audio/no-helmet.mp3")
pygame.mixer.music.play()
while pygame.mixer.music.get_busy():
    time.sleep(0.1)
print("Bajna khatam")