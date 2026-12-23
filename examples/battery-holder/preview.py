"""Generate replay data without changing the existing STEP/STL deliverables."""

from dataclasses import asdict
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1]))

from cad_preview import Recorder
from model import Parameters, build_model


def main():
    start = time.perf_counter()
    parameters = Parameters()
    recorder = Recorder("AAA 電池盒", parameters=asdict(parameters))
    build_model(parameters, recorder=recorder)
    path = recorder.write(ROOT / ".cad-preview" / "replay.json")
    print(f"Saved replay to {path} ({path.stat().st_size:,} bytes, {time.perf_counter() - start:.1f}s)")


if __name__ == "__main__":
    main()
