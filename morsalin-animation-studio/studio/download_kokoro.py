"""Download the free Kokoro offline voice model (about 340 MB) into models/kokoro."""
import sys, urllib.request
from . import ROOT

FILES = {
    "kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}


def main():
    d = ROOT / "models" / "kokoro"
    d.mkdir(parents=True, exist_ok=True)
    for name, url in FILES.items():
        out = d / name
        if out.exists() and out.stat().st_size > 1_000_000:
            print(f"{name}: already downloaded")
            continue
        print(f"Downloading {name} ...")
        tmp = out.with_suffix(".part")

        def hook(b, bs, total):
            if total > 0 and b % 200 == 0:
                print(f"  {min(100, b * bs * 100 // total)}%", flush=True)
        urllib.request.urlretrieve(url, tmp, hook)
        tmp.replace(out)
    print("Kokoro voice ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
