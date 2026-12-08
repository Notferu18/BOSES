import sys, importlib
print("Python:", sys.version.split()[0])
for p in ["torch","transformers","datasets","accelerate","evaluate",
          "jiwer","librosa","soundfile","pandas","sklearn"]:
    try:
        m = importlib.import_module(p)
        print(f"{p}: {getattr(m, '__version__', 'ok')}")
    except Exception as e:
        print(f"{p}: MISSING ({e})")
import torch
print("CUDA:", torch.cuda.is_available())
if torch.cuda.is_available():
    print("GPU:", torch.cuda.get_device_name(0))
