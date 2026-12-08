#!/usr/bin/env bash
# One-time setup of the real speaker service (NVIDIA NeMo TitaNet-Large) inside WSL2 Ubuntu.
# Run in Ubuntu:   bash /mnt/c/BOSES/ai-service/speaker_service/setup_wsl.sh
# It takes 10-30 minutes (big downloads). Safe to run again.
set -e
echo "== 1/5 system packages (asks for your Ubuntu password) =="
sudo apt update
sudo apt install -y python3-venv python3-pip ffmpeg libsndfile1 sox build-essential
echo "== 2/5 GPU check (OK if it lists your RTX card; CPU still works but is slower) =="
nvidia-smi || echo "nvidia-smi not found: will use CPU"
echo "== 3/5 python environment =="
python3 -m venv ~/boses-spk
source ~/boses-spk/bin/activate
pip install -U pip wheel Cython packaging
echo "== 4/5 libraries (torch, NeMo) =="
pip install torch
pip install -r /mnt/c/BOSES/ai-service/speaker_service/requirements.txt
pip install "nemo_toolkit[asr]"
echo "== 5/5 download and test the TitaNet model =="
python -c "from nemo.collections.asr.models import EncDecSpeakerLabelModel as M; M.from_pretrained('titanet_large'); print('TITANET OK')"
echo
echo "DONE. Start the service any time with:  bash /mnt/c/BOSES/ai-service/speaker_service/run_wsl.sh"
