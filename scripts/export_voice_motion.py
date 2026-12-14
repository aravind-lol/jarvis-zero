"""Export 500 three-beat examples per voice state from the overlay renderer."""
from io import BytesIO
from itertools import product
from pathlib import Path
from zipfile import ZipFile
from bot_overlay import PetFrames, voice_frame


def export():
    pet = PetFrames(0.75)
    with ZipFile(Path(__file__).parents[1] / "assets/pet/voice-motion.zip", "w") as archive:
        for name in ("talk", "listen"):
            frames = [voice_frame(pet.frames(name), name == "listen", n) for n in range(10)]
            for a, b, c in product(range(10), range(10), range(1, 10, 2)):
                clip = [frames[n] for n in (0, a, b, c, 0)]
                out = BytesIO()
                clip[0].save(out, "WEBP", save_all=True, append_images=clip[1:],
                             duration=[100, 130, 130, 150, 190], lossless=True, method=0, loop=0)
                archive.writestr(f"{name}/{a}{b}{c}.webp", out.getvalue())


if __name__ == "__main__":
    export()
