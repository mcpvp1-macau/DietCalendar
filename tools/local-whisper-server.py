"""Local faster-whisper service shared by the application and direct clients.

模型即用即卸：启动时不加载任何模型，转写完就释放内存。
代价是每次首次转写多 2-3 秒加载时间（用户明确接受）。
"""
import gc
import os
import subprocess
import tempfile
import threading
import time

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from faster_whisper import WhisperModel

LIMIT = 200 * 1024 * 1024
MODELS = ('small', 'large-v3')
started = time.monotonic()
lock = threading.Lock()

app = FastAPI()


@app.get('/health')
def health():
    return {'ok': True, 'models': list(MODELS), 'model': 'small',
            'mode': 'load-on-demand', 'uptime': round(time.monotonic() - started, 2)}


@app.post('/transcribe')
def transcribe(file: UploadFile | None = File(None), audio: UploadFile | None = File(None),
               model: str = Form('small'), language: str = Form('zh')):
    upload = file or audio
    if upload is None:
        raise HTTPException(422, 'file or audio is required')
    if model not in MODELS:
        raise HTTPException(400, 'unsupported model')
    with tempfile.TemporaryDirectory(prefix='local-whisper-') as directory:
        source = os.path.join(directory, 'input')
        size = 0
        with open(source, 'wb') as output:
            while chunk := upload.file.read(1024 * 1024):
                size += len(chunk)
                if size > LIMIT:
                    raise HTTPException(413, 'file exceeds 200 MB')
                output.write(chunk)
        if not size:
            raise HTTPException(400, 'empty file')
        wav = os.path.join(directory, 'audio.wav')
        with lock:
            try:
                subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', source, '-vn',
                                '-ac', '1', '-ar', '16000', '-y', wav],
                               check=True, capture_output=True)
            except (subprocess.CalledProcessError, FileNotFoundError) as exc:
                raise HTTPException(400, 'cannot decode audio') from exc
            # 用完即卸：模型只在一次请求期间存活，避免常驻 485 MB。
            # 必须在子进程里跑，因为 CTranslate2 的内存不会随 del 归还给系统。
            text, duration = _transcribe_in_subprocess(model, wav, language)
            return {'text': text, 'duration': duration, 'model': model}


def _transcribe_in_subprocess(model, wav, language):
    """Run one transcription in a child process; all model memory dies with it."""
    import json
    import sys
    code = (
        "import json,sys\n"
        "from faster_whisper import WhisperModel\n"
        "model, wav, lang = sys.argv[1], sys.argv[2], sys.argv[3]\n"
        "engine = WhisperModel(model, device='cpu', compute_type='int8', local_files_only=True)\n"
        "segments, info = engine.transcribe(wav, language=lang, beam_size=5)\n"
        "print(json.dumps({'text': ''.join(s.text for s in segments).strip(), 'duration': info.duration}))\n"
    )
    result = subprocess.run([sys.executable, '-c', code, model, wav, language],
                            capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        raise HTTPException(500, 'transcription failed: ' + (result.stderr or '')[-200:])
    payload = json.loads(result.stdout.strip().splitlines()[-1])
    return payload['text'], payload['duration']
