"""Host-only faster-whisper service; never downloads a model at runtime."""
import os
import tempfile
from fastapi import FastAPI, File, HTTPException, UploadFile
from faster_whisper import WhisperModel

app = FastAPI()
model = WhisperModel('small', device='cpu', compute_type='int8', local_files_only=True)

@app.post('/transcribe')
async def transcribe(audio: UploadFile = File(...)):
    data = await audio.read(20 * 1024 * 1024 + 1)
    if not data or len(data) > 20 * 1024 * 1024:
        raise HTTPException(400, '录音为空或过大')
    with tempfile.NamedTemporaryFile(suffix=os.path.splitext(audio.filename or '')[1] or '.webm') as f:
        f.write(data)
        f.flush()
        segments, _ = model.transcribe(f.name, language='zh', beam_size=5)
        return {'text': ''.join(s.text for s in segments).strip()}
