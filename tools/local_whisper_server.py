"""Local faster-whisper service shared by the application and direct clients."""
import os
import subprocess
import tempfile
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from faster_whisper import WhisperModel

LIMIT = 200 * 1024 * 1024
MODELS = ('small', 'large-v3')
started = time.monotonic()
lock = threading.Lock()
models = {}

@asynccontextmanager
async def lifespan(app):
    models['small'] = WhisperModel('small', device='cpu', compute_type='int8', local_files_only=True)
    yield
    models.clear()

app = FastAPI(lifespan=lifespan)

@app.get('/health')
def health():
    return {'ok': True, 'models': list(MODELS), 'model': 'small', 'uptime': round(time.monotonic() - started, 2)}

@app.post('/transcribe')
def transcribe(file: UploadFile | None = File(None), audio: UploadFile | None = File(None), model: str = Form('small'), language: str = Form('zh')):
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
                subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', source, '-vn', '-ac', '1', '-ar', '16000', '-y', wav], check=True, capture_output=True)
            except (subprocess.CalledProcessError, FileNotFoundError) as exc:
                raise HTTPException(400, 'cannot decode audio') from exc
            if model not in models:
                models[model] = WhisperModel(model, device='cpu', compute_type='int8')
            segments, info = models[model].transcribe(wav, language=language, beam_size=5)
            return {'text': ''.join(segment.text for segment in segments).strip(), 'duration': info.duration, 'model': model}
